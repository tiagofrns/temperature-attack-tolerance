// One fixed backend per rollout. The Analytics service owns the calculation,
// cache lease and admission policy.
package main

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"log/slog"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"os/signal"
	"syscall"
	"time"
)

type route struct {
	backend string
	target  *url.URL
	image   string
	imageID string
}

func newRoute(backend, address, image, imageID string) (route, error) {
	switch backend {
	case "flask", "go", "rust":
	default:
		return route{}, errors.New("unknown Analytics backend")
	}
	u, err := url.Parse(address)
	if err != nil || u.Scheme != "http" || u.Hostname() == "" || u.User != nil || u.Port() == "" ||
		u.Path != "" || u.RawQuery != "" || u.ForceQuery || u.Fragment != "" {
		return route{}, errors.New("backend URL must be an HTTP origin with an explicit port")
	}
	return route{backend: backend, target: u, image: image, imageID: imageID}, nil
}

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

func gateway(r route, log *slog.Logger) http.Handler {
	transport := &http.Transport{
		DialContext:           (&net.Dialer{Timeout: time.Second}).DialContext,
		ResponseHeaderTimeout: 4 * time.Second,
		IdleConnTimeout:       30 * time.Second,
		MaxIdleConnsPerHost:   20,
	}
	proxy := &httputil.ReverseProxy{
		Transport: transport,
		Rewrite: func(p *httputil.ProxyRequest) {
			p.SetURL(r.target)
			p.Out.Header.Del("X-MTD-Backend")
			p.Out.Header.Set("X-Request-ID", p.In.Header.Get("X-Request-ID"))
			p.SetXForwarded()
		},
		ModifyResponse: func(res *http.Response) error {
			// Legacy Flask does not set the implementation header.
			actual := res.Header.Get("X-Analytics-Implementation")
			if actual != r.backend && !(r.backend == "flask" && actual == "") {
				return errors.New("unexpected Analytics implementation")
			}
			res.Header.Set("X-Request-ID", res.Request.Header.Get("X-Request-ID"))
			res.Header.Set("X-MTD-Backend", r.backend)
			return nil
		},
		ErrorHandler: func(w http.ResponseWriter, req *http.Request, err error) {
			code := http.StatusBadGateway
			var netErr net.Error
			if errors.Is(err, context.DeadlineExceeded) || (errors.As(err, &netErr) && netErr.Timeout()) {
				code = http.StatusGatewayTimeout
			}
			w.Header().Set("Content-Type", "application/json")
			w.Header().Set("X-Request-ID", req.Header.Get("X-Request-ID"))
			w.WriteHeader(code)
			fmt.Fprintln(w, `{"error":"Analytics unavailable"}`)
		},
	}
	return http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		if req.Method != http.MethodGet && req.Method != http.MethodHead {
			w.Header().Set("Allow", "GET, HEAD")
			http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
			return
		}
		if req.ContentLength != 0 || req.Header.Get("Upgrade") != "" || req.URL.RawPath != "" {
			http.Error(w, "invalid request", http.StatusBadRequest)
			return
		}
		switch req.URL.Path {
		case "/livez":
			w.WriteHeader(http.StatusOK)
			return
		case "/average", "/metrics", "/healthz":
		default:
			http.NotFound(w, req)
			return
		}
		start := time.Now()
		var b [16]byte
		if _, err := rand.Read(b[:]); err != nil {
			http.Error(w, "request ID unavailable", http.StatusInternalServerError)
			return
		}
		id := hex.EncodeToString(b[:])
		req.Header.Set("X-Request-ID", id)
		out := &response{ResponseWriter: w}
		ctx, cancel := context.WithTimeout(req.Context(), 5*time.Second)
		defer cancel()
		proxy.ServeHTTP(out, req.WithContext(ctx))
		if req.URL.Path == "/average" || out.status >= 500 {
			log.Info("request", "request_id", id, "method", req.Method, "path", req.URL.Path,
				"backend", r.backend, "selection", "fixed", "target", r.target.Host,
				"backend_image", r.image, "backend_image_id", r.imageID,
				"upstream_responded", out.Header().Get("X-MTD-Backend") == r.backend,
				"status", out.status, "duration_ms", float64(time.Since(start).Microseconds())/1000)
		}
	})
}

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
	name := os.Getenv("ANALYTICS_BACKEND")
	if name == "" {
		name = "flask"
	}
	prefix := "BACKEND_"
	if name == "flask" && os.Getenv("FLASK_URL") != "" {
		prefix = "FLASK_"
	}
	r, err := newRoute(name, os.Getenv(prefix+"URL"), os.Getenv(prefix+"IMAGE"), os.Getenv(prefix+"IMAGE_ID"))
	if err != nil {
		log.Error(err.Error())
		os.Exit(1)
	}
	server := &http.Server{Addr: ":5003", Handler: gateway(r, log), ReadHeaderTimeout: 3 * time.Second,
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
	log.Info("ready", "backend", r.backend, "selection", "fixed", "target", r.target.Host)
	if err := server.ListenAndServe(); !errors.Is(err, http.ErrServerClosed) {
		log.Error("listen", "error", err)
		os.Exit(1)
	}
	<-done
}
