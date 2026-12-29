package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strconv"
	"sync"
	"time"
)

func readBounded(body io.ReadCloser, limit int64) ([]byte, error) {
	defer body.Close()
	raw, err := io.ReadAll(io.LimitReader(body, limit+1))
	if err != nil || int64(len(raw)) > limit {
		return nil, errors.New("invalid response size")
	}
	return raw, nil
}

func (p *pool) get(ctx context.Context, address string, r *route, v any) error {
	req, err := http.NewRequestWithContext(ctx, "GET", address, nil)
	if err != nil {
		return err
	}
	req.Header.Set("User-Agent", "mtd-health/1")
	res, err := p.client.Do(req)
	if err != nil {
		return err
	}
	data, err := readBounded(res.Body, 65536)
	if err != nil {
		return err
	}
	if r != nil && !r.matches(res.Header) {
		return errors.New("wrong implementation")
	}
	if res.StatusCode == 429 {
		return errBusy
	}
	if res.StatusCode != 200 {
		return fmt.Errorf("HTTP %d", res.StatusCode)
	}
	return json.Unmarshal(data, v)
}

var errBusy = errors.New("rate limited")
var errChanged = errors.New("data changed")

type stats struct {
	Count *int64   `json:"measurements"`
	Sum   *float64 `json:"sum_temperature"`
}

func (p *pool) snapshot(ctx context.Context) (stats, error) {
	var s stats
	if err := p.get(ctx, p.storage+"/stats", nil, &s); err != nil {
		return s, err
	}
	if s.Count == nil || *s.Count < 0 || s.Sum == nil {
		return s, errors.New("invalid storage response")
	}
	return s, nil
}

type reading struct {
	Value    json.RawMessage `json:"average_temperature"`
	Cached   *bool           `json:"cached"`
	Fallback *bool           `json:"cache_fallback"`
	Age      *float64        `json:"stats_age_seconds"`
	Mode     string          `json:"protection_mode"`
}

func (v reading) valid() bool {
	if v.Cached == nil || v.Fallback == nil || v.Age == nil || *v.Age < 0 || len(v.Value) == 0 {
		return false
	}
	if v.Mode != "normal" && v.Mode != "cache" || *v.Cached && (v.Mode != "cache" || *v.Age > 10) || *v.Fallback && !*v.Cached {
		return false
	}
	var n float64
	return json.Unmarshal(v.Value, &n) == nil
}

// Refuse a wrong mean only if the two Storage snapshots agree. A changing
// dataset or a rate limit is inconclusive, not proof of a backend failure.
func (p *pool) probe(ctx context.Context, r *route, validate bool) error {
	ctx, cancel := context.WithTimeout(ctx, 1500*time.Millisecond)
	defer cancel()
	var health struct{ Status string }
	if err := p.get(ctx, r.target.String()+"/healthz", r, &health); err != nil {
		return err
	}
	if health.Status != "ok" {
		return errors.New("invalid health response")
	}
	if !validate {
		return nil
	}
	before, beforeErr := p.snapshot(ctx)
	var v reading
	if err := p.get(ctx, r.target.String()+"/average", r, &v); err != nil {
		return err
	}
	if !v.valid() {
		return errors.New("invalid average response")
	}
	// A cached result can legitimately predate the current Storage snapshot.
	// Keep an admitted route during cache fallback, but do not use stale data
	// as evidence that a previously failed service has recovered.
	if beforeErr != nil {
		if *v.Cached {
			return errChanged
		}
		return beforeErr
	}
	after, err := p.snapshot(ctx)
	if err != nil {
		if *v.Cached {
			return errChanged
		}
		return err
	}
	if *before.Count != *after.Count || *before.Sum != *after.Sum {
		return errChanged
	}
	var value *float64
	if err := json.Unmarshal(v.Value, &value); err != nil {
		return err
	}
	if *before.Count == 0 && value == nil {
		return nil
	}
	if *before.Count > 0 && value != nil {
		expected, _ := strconv.ParseFloat(strconv.FormatFloat(*before.Sum/float64(*before.Count), 'f', 2, 64), 64)
		if *value == expected {
			return nil
		}
	}
	if *v.Cached {
		return errChanged
	}
	return errors.New("wrong average")
}

func (p *pool) checkAll(ctx context.Context) {
	p.mu.Lock()
	snapshot := append([]state(nil), p.entries...)
	p.mu.Unlock()
	var wg sync.WaitGroup
	type result struct {
		validate bool
		err      error
	}
	results := make([]result, len(snapshot))
	for i, s := range snapshot {
		wg.Add(1)
		go func() {
			defer wg.Done()
			validate := p.storage != "" && (!s.healthy || time.Since(s.lastValidation) >= 10*time.Second)
			results[i] = result{validate, p.probe(ctx, s.route, validate)}
		}()
	}
	wg.Wait()
	if ctx.Err() != nil {
		return
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	// Apply the whole batch before choosing a replacement.
	old := p.active
	for i, res := range results {
		s := &p.entries[i]
		if s.version != snapshot[i].version {
			continue
		}
		if res.err != nil {
			s.passes = 0
			if res.err == errBusy || res.err == errChanged {
				if res.validate {
					s.lastValidation = time.Now()
				}
				continue
			}
			p.downLocked(i, res.err.Error())
			continue
		}
		if res.validate {
			s.lastValidation = time.Now()
		}
		if !s.healthy {
			s.passes++
			if s.passes >= 2 {
				s.healthy = true
				if s.wasDown {
					p.audit("recovery", "none", s.route.backend)
					s.wasDown = false
				}
				s.version++
				p.log.Info("backend_ready", "backend", s.route.backend, "image", s.route.image)
			}
		}
	}
	if old < 0 {
		reason := "recovery"
		if p.switches["startup"] == 0 {
			reason = "startup"
		}
		p.selectLocked(reason)
	} else if !p.entries[old].healthy {
		p.selectLocked("failover")
	}
}
