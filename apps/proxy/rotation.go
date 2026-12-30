package main

import (
	"context"
	"crypto/rand"
	"errors"
	"fmt"
	"log/slog"
	"math/big"
	"net/http"
	"net/url"
	"os"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

// The destination is immutable. Requests in flight keep the same route
// and count responses against it even if the scheduler rotates meanwhile.
type route struct {
	backend        string
	target         *url.URL
	image, imageID string
	rejections     atomic.Uint64
}

func origin(address string) (*url.URL, error) {
	u, err := url.Parse(address)
	if err != nil || u.Scheme != "http" || u.Hostname() == "" || u.User != nil || u.Port() == "" ||
		u.Path != "" || u.RawQuery != "" || u.ForceQuery || u.Fragment != "" {
		return nil, errors.New("expected an HTTP origin with an explicit port")
	}
	return u, nil
}

func (r *route) matches(header http.Header) bool {
	name := header.Get("X-Analytics-Implementation")
	return name == r.backend || (name == "" && r.backend == "flask")
}

type state struct {
	route          *route
	healthy        bool
	wasDown        bool
	passes         int
	version        uint64
	lastValidation time.Time
}

// A version prevents late failures/probes from overwriting a newer recovery.
type choice struct {
	*route
	version uint64
}

type pool struct {
	validationURL string
	requestCounts [6]uint64
	token         string
	events        history[event]
	changes       history[change]
	mode          string
	storage       string
	log           *slog.Logger
	client        *http.Client

	mu       sync.Mutex
	entries  []state
	active   int
	next     time.Time
	switches map[string]int
}

func configure(log *slog.Logger, transport http.RoundTripper) (*pool, error) {
	p := &pool{
		validationURL: os.Getenv("CLIENT_VALIDATION_URL"),
		token:         os.Getenv("MTD_DASHBOARD_TOKEN"),
		mode:          os.Getenv("MTD_MODE"), active: -1, log: log,
		storage: os.Getenv("STORAGE_URL"), switches: make(map[string]int),
		client: &http.Client{
			Transport:     transport,
			CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
		},
	}
	if p.mode == "" {
		p.mode = "static"
	}
	if p.validationURL != "" {
		if _, err := origin(p.validationURL); err != nil {
			return nil, fmt.Errorf("CLIENT_VALIDATION_URL: %w", err)
		}
	}
	if p.storage != "" {
		if _, err := origin(p.storage); err != nil {
			return nil, fmt.Errorf("STORAGE_URL: %w", err)
		}
	}
	names := []string{"flask", "go", "rust"}
	switch p.mode {
	case "static":
		name := os.Getenv("ANALYTICS_BACKEND")
		if name == "" {
			name = "flask"
		}
		if name != "flask" && name != "go" && name != "rust" {
			return nil, errors.New("invalid ANALYTICS_BACKEND")
		}
		names = []string{name}
	case "round-robin", "random":
		if p.storage == "" {
			return nil, errors.New("rotation requires STORAGE_URL for functional checks")
		}
	default:
		return nil, errors.New("MTD_MODE must be static, round-robin or random")
	}
	used := map[string]bool{}
	for _, name := range names {
		prefix := strings.ToUpper(name) + "_"
		if p.mode == "static" && os.Getenv(prefix+"URL") == "" {
			prefix = "BACKEND_"
		}
		u, err := origin(os.Getenv(prefix + "URL"))
		if err != nil {
			return nil, fmt.Errorf("%sURL: %w", prefix, err)
		}
		if used[u.Host] {
			return nil, errors.New("duplicate Analytics destination")
		}
		used[u.Host] = true
		p.entries = append(p.entries, state{route: &route{
			backend: name, target: u,
			image: os.Getenv(prefix + "IMAGE"), imageID: os.Getenv(prefix + "IMAGE_ID"),
		}})
	}
	return p, nil
}

func (p *pool) current() choice {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.active < 0 {
		return choice{}
	}
	s := p.entries[p.active]
	return choice{s.route, s.version}
}

func randomIndex(n int) int {
	if n == 1 {
		return 0
	}
	v, err := rand.Int(rand.Reader, big.NewInt(int64(n)))
	if err != nil {
		panic(err)
	}
	return int(v.Int64())
}

// Called under mu. Timed rotations skip the current backend. If it is the
// only healthy one, keep it and schedule a new decision.
func (p *pool) selectLocked(reason string) {
	old := p.active
	candidates := []int{}
	for offset := 1; offset <= len(p.entries); offset++ {
		i := (old + offset) % len(p.entries)
		if i != old && p.entries[i].healthy {
			candidates = append(candidates, i)
		}
	}
	switch {
	case len(candidates) > 0:
		i := 0
		if p.mode == "random" {
			i = randomIndex(len(candidates))
		}
		p.active = candidates[i]
	case old < 0 || !p.entries[old].healthy:
		p.active = -1
	}
	p.next = time.Time{}
	if p.active >= 0 && p.mode != "static" {
		seconds := 30
		if p.mode == "random" {
			seconds = 20 + randomIndex(21)
		}
		p.next = time.Now().Add(time.Duration(seconds) * time.Second)
	}
	if old == p.active {
		return
	}
	from, to := "none", "none"
	if old >= 0 {
		from = p.entries[old].route.backend
	}
	if p.active >= 0 {
		to = p.entries[p.active].route.backend
	}
	p.switches[reason]++
	if p.token != "" {
		p.changes.add(change{time.Now().UnixMilli(), from, to, reason}, 24)
	}
	p.log.Info("route_change", "selection", p.mode, "from", from, "to", to, "reason", reason)
	// Emit one security event per transition. Initial readiness is not a recovery.
	switch {
	case to == "none":
		p.audit("unavailable", from, to)
	case reason == "timer":
		p.audit("rotation", from, to)
	case reason == "failover":
		p.audit("failover", from, to)
	}
}

func (p *pool) audit(action, from, to string) {
	p.log.Info("routing", "integration", "mtd_routing", "action", action,
		"selection", p.mode, "source_backend", from, "target_backend", to)
}

func (p *pool) downLocked(i int, reason string) {
	s := &p.entries[i]
	s.passes = 0
	if !s.healthy {
		return
	}
	s.healthy = false
	s.wasDown = true
	if i != p.active {
		p.audit("degraded", s.route.backend, "none")
	}
	s.version++
	p.log.Warn("backend_down", "backend", s.route.backend, "reason", reason)
}

func (p *pool) failed(c choice, reason string) {
	p.mu.Lock()
	defer p.mu.Unlock()
	for i, s := range p.entries {
		if s.route == c.route && s.version == c.version {
			p.downLocked(i, reason)
			if p.active == i {
				p.selectLocked("failover")
			}
			return
		}
	}
}

func (p *pool) run(ctx context.Context) {
	go func() {
		ticker := time.NewTicker(2 * time.Second)
		defer ticker.Stop()
		for {
			p.checkAll(ctx)
			select {
			case <-ctx.Done():
				return
			case <-ticker.C:
			}
		}
	}()
	ticker := time.NewTicker(200 * time.Millisecond)
	defer ticker.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case now := <-ticker.C:
			p.mu.Lock()
			if !p.next.IsZero() && !now.Before(p.next) {
				p.selectLocked("timer")
			}
			p.mu.Unlock()
		}
	}
}

func (p *pool) metrics() string {
	p.mu.Lock()
	defer p.mu.Unlock()
	var b strings.Builder
	b.WriteString("# HELP mtd_requests_total Completed GET /average requests by final HTTP status class.\n")
	b.WriteString("# TYPE mtd_requests_total counter\n")
	for class := 2; class <= 5; class++ {
		fmt.Fprintf(&b, "mtd_requests_total{class=\"%dxx\"} %d\n", class, p.requestCounts[class])
	}
	fmt.Fprintf(&b, "mtd_mode{mode=%q} 1\n", p.mode)
	for i, s := range p.entries {
		healthy, active := 0, 0
		if s.healthy {
			healthy = 1
		}
		if i == p.active {
			active = 1
		}
		fmt.Fprintf(&b, "mtd_backend_healthy{backend=%q} %d\nmtd_backend_active{backend=%q} %d\n", s.route.backend, healthy, s.route.backend, active)
	}
	b.WriteString("# HELP mtd_rate_limit_rejections_total HTTP 429 responses to proxied /average requests.\n")
	b.WriteString("# TYPE mtd_rate_limit_rejections_total counter\n")
	for _, s := range p.entries {
		fmt.Fprintf(&b, "mtd_rate_limit_rejections_total{backend=%q} %d\n", s.route.backend, s.route.rejections.Load())
	}
	for _, reason := range []string{"startup", "timer", "failover", "recovery"} {
		fmt.Fprintf(&b, "mtd_route_changes_total{reason=%q} %d\n", reason, p.switches[reason])
	}
	return b.String()
}
