package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"net"
	"net/http"
	"net/http/httputil"
	"os"
	"os/signal"
	"syscall"
	"time"
)

// Reserve time for a second read and for returning the result to the 3s client.
const (
	averageAttemptTimeout = 1200 * time.Millisecond
	averageRequestTimeout = 2500 * time.Millisecond
)

type response struct {
	http.ResponseWriter
	status int
}

func (w *response) WriteHeader(code int) {
	if code >= 200 && w.status == 0 {
		w.status = code
	}
	w.ResponseWriter.WriteHeader(code)
}
func (w *response) Unwrap() http.ResponseWriter { return w.ResponseWriter }

func main() {
	if len(os.Args) == 2 && os.Args[1] == "healthcheck" {
		c := http.Client{Timeout: 2 * time.Second}
		res, err := c.Get("http://127.0.0.1:5003/healthz")
		if err != nil {
			os.Exit(1)
		}
		res.Body.Close()
		if res.StatusCode != http.StatusOK {
			os.Exit(1)
		}
		return
	}
	log := slog.New(slog.NewJSONHandler(os.Stdout, nil))
	transport := &http.Transport{
		DialContext:           (&net.Dialer{Timeout: time.Second}).DialContext,
		ResponseHeaderTimeout: 3500 * time.Millisecond,
		IdleConnTimeout:       30 * time.Second,
		MaxIdleConnsPerHost:   20,
		DisableCompression:    true,
	}
	p, err := configure(log, transport)
	if err != nil {
		log.Error(err.Error())
		os.Exit(1)
	}
	server := &http.Server{Addr: ":5003", Handler: p, ReadHeaderTimeout: 3 * time.Second,
		ReadTimeout: 5 * time.Second, WriteTimeout: 7 * time.Second, IdleTimeout: 30 * time.Second, MaxHeaderBytes: 16384}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	done := make(chan struct{})
	go func() {
		<-ctx.Done()
		deadline, cancel := context.WithTimeout(context.Background(), 8*time.Second)
		defer cancel()
		if err := server.Shutdown(deadline); err != nil {
			log.Error("shutdown", "error", err)
		}
		close(done)
	}()
	go p.run(ctx)
	log.Info("listening", "selection", p.mode)
	if err := server.ListenAndServe(); !errors.Is(err, http.ErrServerClosed) {
		log.Error("listen", "error", err)
		os.Exit(1)
	}
	<-done
}

// ReverseProxy handles the HTTP forwarding rules. The transport can retry
// one bodyless read before any bytes have been committed to the caller.
type attempt struct {
	Replica
	pool     *pool
	selected choice
	count    int
	first    string
	source   string
	value    json.RawMessage
}

// Keep the attempt deadline active while the body is being read, including
// responses such as 429 that ReverseProxy forwards without buffering.
type timedBody struct {
	io.ReadCloser
	cancel context.CancelFunc
}

func (b *timedBody) Close() error {
	defer b.cancel()
	return b.ReadCloser.Close()
}

func (a *attempt) send(out *http.Request) (*http.Response, error) {
	transport := a.pool.client.Transport
	if out.URL.Path != "/average" {
		return transport.RoundTrip(out)
	}
	ctx, cancel := context.WithTimeout(out.Context(), averageAttemptTimeout)
	res, err := transport.RoundTrip(out.WithContext(ctx))
	if err != nil {
		cancel()
		return nil, err
	}
	res.Body = &timedBody{ReadCloser: res.Body, cancel: cancel}
	return res, nil
}

func (a *attempt) RoundTrip(req *http.Request) (*http.Response, error) {
	for {
		r := a.selected
		a.count++
		out := req.Clone(req.Context())
		out.URL.Scheme, out.URL.Host, out.Host = r.target.Scheme, r.target.Host, r.target.Host
		res, err := a.send(out)
		if err == nil {
			if !r.matches(res.Header) {
				res.Body.Close()
				err = errors.New("backend identity mismatch")
			} else if res.StatusCode == 200 && req.Method == "GET" {
				err = a.prepare(res, req.URL.Path)
			}
		}
		if req.Context().Err() != nil {
			if err == nil {
				res.Body.Close()
			}
			return nil, req.Context().Err()
		}
		if err == nil && res.StatusCode < 500 {
			return res, nil
		}
		reason := "transport"
		if errors.Is(err, context.DeadlineExceeded) {
			reason = "timeout"
		} else if err == nil {
			reason = fmt.Sprintf("HTTP %d", res.StatusCode)
		}
		a.pool.failed(r, reason)
		next := a.pool.current()
		if a.count >= 2 || next.route == nil || next.route == r.route {
			if err != nil {
				return nil, err
			}
			return res, nil
		}
		if err == nil {
			res.Body.Close()
		}
		a.pool.log.Warn("retry", "request_id", req.Header.Get("X-Request-ID"), "from", r.backend, "to", next.backend, "reason", reason)
		a.first = r.backend
		a.selected = next
	}
}

func (a *attempt) prepare(res *http.Response, path string) error {
	limit := int64(65536)
	if path == "/metrics" {
		limit = 2 << 20
	}
	data, err := readBounded(res.Body, limit)
	if err != nil {
		return err
	}
	if path == "/average" {
		var v reading
		if json.Unmarshal(data, &v) != nil || !v.valid() {
			return errors.New("invalid average response")
		}
		a.value = v.Value
		a.source = "storage"
		if *v.Cached {
			a.source = "cache"
		}
		if *v.Fallback {
			a.source = "fallback"
		}
	} else if path == "/metrics" {
		data = append(data, []byte("\n"+a.pool.metrics())...)
		res.Header.Del("ETag")
	}
	res.Body = io.NopCloser(bytes.NewReader(data))
	res.ContentLength = int64(len(data))
	res.Header.Set("Content-Length", fmt.Sprint(len(data)))
	return nil
}

func unavailable(w http.ResponseWriter) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusServiceUnavailable)
	fmt.Fprintln(w, `{"error":"No healthy Analytics backend"}`)
}

func (p *pool) ServeHTTP(w http.ResponseWriter, req *http.Request) {
	if req.Method != "GET" && req.Method != "HEAD" {
		w.Header().Set("Allow", "GET, HEAD")
		http.Error(w, "method not allowed", 405)
		return
	}
	if req.ContentLength != 0 || req.Header.Get("Upgrade") != "" || req.URL.RawPath != "" {
		http.Error(w, "invalid request", 400)
		return
	}
	switch req.URL.Path {
	case "/mtd":
		p.dashboard(w, req)
		return
	case "/livez":
		w.WriteHeader(200)
		return
	case "/average", "/metrics", "/healthz":
	default:
		http.NotFound(w, req)
		return
	}
	start := time.Now()
	var b [16]byte
	if _, err := rand.Read(b[:]); err != nil {
		http.Error(w, "request ID unavailable", 500)
		return
	}
	id := hex.EncodeToString(b[:])
	w.Header().Set("X-Request-ID", id)
	w.Header().Set("X-MTD-Mode", p.mode)
	w.Header().Set("Cache-Control", "no-store")
	a := &attempt{pool: p, selected: p.current()}
	if a.selected.route == nil {
		if req.URL.Path == "/metrics" {
			w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
			io.WriteString(w, p.metrics())
			return
		}
		unavailable(w)
		if req.Method == "GET" && req.URL.Path == "/average" {
			p.record(event{ID: id, Backend: "none", Status: 503, Duration: float64(time.Since(start).Microseconds()) / 1000})
		}
		p.log.Warn("request", "request_id", id, "path", req.URL.Path, "status", 503, "selection", p.mode, "backend", "none")
		return
	}
	if req.URL.Path == "/healthz" {
		w.Header().Set("X-MTD-Backend", a.selected.backend)
		w.Header().Set("Content-Type", "application/json")
		io.WriteString(w, `{"status":"ok"}`)
		return
	}
	internal := []string{"X-Analytics-Pod", "X-Analytics-Pod-UID", "X-Storage-Request-ID", "X-Storage-Pod"}
	proxy := &httputil.ReverseProxy{
		Transport: a,
		Rewrite: func(pr *httputil.ProxyRequest) {
			pr.Out.Header.Del("Accept-Encoding")
			pr.Out.Header.Del("X-MTD-Backend")
			for _, key := range internal {
				pr.Out.Header.Del(key)
			}
			pr.Out.Header.Set("X-Request-ID", id)
			pr.SetXForwarded()
		},
		ModifyResponse: func(res *http.Response) error {
			a.Pod = res.Header.Get("X-Analytics-Pod")
			a.UID = res.Header.Get("X-Analytics-Pod-UID")
			if a.source == "storage" && res.Header.Get("X-Storage-Request-ID") == id {
				a.Storage = res.Header.Get("X-Storage-Pod")
			}
			for _, key := range internal {
				res.Header.Del(key)
			}
			if req.URL.Path == "/average" && res.StatusCode == http.StatusTooManyRequests {
				a.selected.rejections.Add(1)
			}
			for _, key := range []string{"X-Request-ID", "X-MTD-Backend", "X-MTD-Mode", "Cache-Control"} {
				res.Header.Del(key)
			}
			res.Header.Set("X-MTD-Backend", a.selected.backend)
			return nil
		},
		ErrorHandler: func(w http.ResponseWriter, req *http.Request, err error) {
			if p.current().route == nil {
				unavailable(w)
				return
			}
			code := http.StatusBadGateway
			var netErr net.Error
			if errors.Is(err, context.DeadlineExceeded) || (errors.As(err, &netErr) && netErr.Timeout()) {
				code = http.StatusGatewayTimeout
			}
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(code)
			fmt.Fprintln(w, `{"error":"Analytics unavailable"}`)
		},
	}
	out := &response{ResponseWriter: w}
	timeout := 5 * time.Second
	if req.URL.Path == "/average" {
		timeout = averageRequestTimeout
	}
	ctx, cancel := context.WithTimeout(req.Context(), timeout)
	defer cancel()
	proxy.ServeHTTP(out, req.WithContext(ctx))
	if req.URL.Path == "/average" || out.status >= 500 {
		r := a.selected
		responded := out.Header().Get("X-MTD-Backend") == r.backend
		duration := float64(time.Since(start).Microseconds()) / 1000
		if req.Method == "GET" && req.URL.Path == "/average" {
			p.record(event{Replica: a.Replica, ID: id, Backend: r.backend, First: a.first, Responded: responded, Status: out.status, Duration: duration, Value: a.value, Source: a.source})
		}
		p.log.Info("request", "request_id", id, "method", req.Method, "path", req.URL.Path,
			"backend", r.backend, "selection", p.mode, "target", r.target.Host, "attempts", a.count,
			"backend_image", r.image, "backend_image_id", r.imageID,
			"analytics_pod", a.Pod, "analytics_pod_uid", a.UID, "storage_pod", a.Storage,
			"upstream_responded", responded, "source", a.source,
			"status", out.status, "duration_ms", duration)
	}
}
