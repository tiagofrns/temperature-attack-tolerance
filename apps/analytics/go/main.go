package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"strconv"
	"strings"
	"sync"
	"time"
)

func env(name, fallback string) string {
	if s, ok := os.LookupEnv(name); ok {
		return s
	}
	return fallback
}

func average(data []byte) (*float64, error) {
	var fields map[string]json.RawMessage
	var count *int64
	var total *float64
	if json.Unmarshal(data, &fields) != nil ||
		json.Unmarshal(fields["measurements"], &count) != nil || count == nil || *count < 0 ||
		json.Unmarshal(fields["sum_temperature"], &total) != nil || total == nil {
		return nil, fmt.Errorf("invalid statistics")
	}
	if *count == 0 {
		return nil, nil
	}
	// Round the binary quotient directly to hundredths, as Python round(x, 2) does.
	v, err := strconv.ParseFloat(strconv.FormatFloat(*total/float64(*count), 'f', 2, 64), 64)
	return &v, err
}

type service struct {
	pod, podUID                   string
	storage                       string
	client                        http.Client
	cache                         cache
	limit                         int
	mu                            sync.Mutex
	calls                         map[string][]time.Time
	statuses                      map[int]int
	storageCalls, fresh, fallback int
}

func (s *service) fetch(ctx context.Context, id string, headers http.Header) (*float64, error) {
	req, err := http.NewRequestWithContext(ctx, "GET", s.storage+"/stats", nil)
	if err != nil {
		return nil, err
	}
	if id != "" {
		req.Header.Set("X-Request-ID", id)
		req.Header.Set("X-Analytics-Pod", s.pod)
	}
	s.mu.Lock()
	s.storageCalls++
	s.mu.Unlock()
	res, err := s.client.Do(req)
	if err != nil {
		return nil, err
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return nil, fmt.Errorf("storage status %d", res.StatusCode)
	}
	raw, err := io.ReadAll(io.LimitReader(res.Body, 65537))
	if err != nil || len(raw) > 65536 {
		return nil, fmt.Errorf("invalid response")
	}
	value, err := average(raw)
	if err == nil && id != "" && res.Header.Get("X-Storage-Request-ID") == id {
		headers.Set("X-Storage-Request-ID", id)
		headers.Set("X-Storage-Pod", res.Header.Get("X-Storage-Pod"))
	}
	return value, err
}

func (s *service) admit(peer string, h http.Header) bool {
	if s.limit == 0 {
		return true
	}
	ip, _, _ := net.SplitHostPort(peer)
	s.mu.Lock()
	defer s.mu.Unlock()
	now := time.Now()
	for k, v := range s.calls {
		if now.Sub(v[len(v)-1]) >= time.Second {
			delete(s.calls, k)
		}
	}
	times := s.calls[ip]
	for len(times) > 0 && now.Sub(times[0]) >= time.Second {
		times = times[1:]
	}
	ok := len(times) < s.limit
	if ok {
		times = append(times, now)
	}
	s.calls[ip] = times
	h.Set("X-RateLimit-Limit", strconv.Itoa(s.limit))
	h.Set("X-RateLimit-Remaining", strconv.Itoa(s.limit-len(times)))
	h.Set("Retry-After", "1")
	return ok
}

func (s *service) metrics(w http.ResponseWriter) {
	active := 0
	if s.cache.active() {
		active = 1
	}
	s.mu.Lock()
	text := fmt.Sprintf("analytics_rate_limit_per_second %d\nanalytics_protection_active %d\nanalytics_storage_requests_total %d\n", s.limit, active, s.storageCalls)
	for _, code := range []int{200, 429, 502, 500} {
		text += fmt.Sprintf("analytics_requests_total{status=\"%d\"} %d\n", code, s.statuses[code])
	}
	text += fmt.Sprintf("analytics_cache_responses_total{reason=\"fresh\"} %d\nanalytics_cache_responses_total{reason=\"fallback\"} %d\n", s.fresh, s.fallback)
	s.mu.Unlock()
	w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
	io.WriteString(w, text)
}

func (s *service) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("X-Analytics-Implementation", "go")
	if r.Method != "GET" && r.Method != "HEAD" {
		http.Error(w, "method not allowed", 405)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	switch r.URL.Path {
	case "/healthz":
		io.WriteString(w, `{"status":"ok"}`)
		return
	case "/metrics":
		s.metrics(w)
		return
	case "/average":
	default:
		http.NotFound(w, r)
		return
	}
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("X-Analytics-Pod", s.pod)
	if s.podUID != "" {
		w.Header().Set("X-Analytics-Pod-UID", s.podUID)
	}
	status := 200
	var body any
	var result reading
	if !s.admit(r.RemoteAddr, w.Header()) {
		status = 429
		body = map[string]string{"error": "Too many requests"}
	} else {
		var err error
		result, err = s.cache.query(func() (*float64, error) {
			return s.fetch(r.Context(), r.Header.Get("X-Request-ID"), w.Header())
		})
		if err != nil || result.Cached {
			w.Header().Del("X-Storage-Request-ID")
			w.Header().Del("X-Storage-Pod")
		}
		if err != nil {
			status = 502
			body = map[string]string{"error": "Storage unavailable or invalid response"}
		} else {
			body = result
		}
	}
	s.mu.Lock()
	s.statuses[status]++
	if result.Fallback {
		s.fallback++
	} else if result.Cached {
		s.fresh++
	}
	s.mu.Unlock()
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(body)
}

func main() {
	limit, err := strconv.Atoi(env("ANALYTICS_RATE_LIMIT_PER_SECOND", "5"))
	if err != nil || limit < 1 {
		log.Fatal("invalid rate limit")
	}
	switch strings.ToLower(env("ANALYTICS_RATE_LIMIT_ENABLED", "true")) {
	case "true":
	case "false":
		limit = 0
	default:
		log.Fatal("invalid rate limit flag")
	}
	hostname, _ := os.Hostname()
	s := &service{
		pod: env("POD_NAME", hostname), podUID: os.Getenv("POD_UID"),
		storage: strings.TrimRight(env("STORAGE_URL", "http://127.0.0.1:5002"), "/"),
		client:  http.Client{Timeout: 3 * time.Second, Transport: &http.Transport{DialContext: (&net.Dialer{Timeout: time.Second}).DialContext, ResponseHeaderTimeout: 2 * time.Second}, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }},
		cache:   cache{path: env("ANALYTICS_PROTECTION_FILE", "/run/analytics-protection/cache.json")},
		limit:   limit, calls: make(map[string][]time.Time), statuses: make(map[int]int),
	}
	srv := http.Server{Addr: ":5003", Handler: s, ReadTimeout: 4 * time.Second, WriteTimeout: 5 * time.Second, IdleTimeout: 30 * time.Second}
	log.Fatal(srv.ListenAndServe())
}
