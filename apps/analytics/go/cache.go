package main

import (
	"encoding/json"
	"errors"
	"io"
	"os"
	"regexp"
	"sync"
	"syscall"
	"time"
)

type lease struct {
	Version int     `json:"version"`
	Mode    string  `json:"mode"`
	ID      string  `json:"event_id"`
	Issued  float64 `json:"issued_at"`
	Expires float64 `json:"expires_at"`
}

type reading struct {
	Value    *float64 `json:"average_temperature"`
	Mode     string   `json:"protection_mode"`
	Age      float64  `json:"stats_age_seconds"`
	Cached   bool     `json:"cached"`
	Fallback bool     `json:"cache_fallback"`
}

type cache struct {
	path           string
	mu             sync.Mutex
	key            lease
	deadline       time.Time
	value          *float64
	observed, next time.Time
	refreshing     bool
}

var eventID = regexp.MustCompile(`^[0-9]+\.[0-9]+$`)

func (c *cache) active() bool {
	f, err := os.OpenFile(c.path, os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if err != nil {
		return false
	}
	defer f.Close()
	st, err := f.Stat()
	if err != nil || !st.Mode().IsRegular() || st.Sys().(*syscall.Stat_t).Uid != 0 || st.Mode().Perm()&0022 != 0 {
		return false
	}
	raw, err := io.ReadAll(io.LimitReader(f, 4097))
	var l lease
	if err != nil || len(raw) > 4096 || json.Unmarshal(raw, &l) != nil || l.Version != 1 || l.Mode != "cache" || !eventID.MatchString(l.ID) {
		return false
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	now := time.Now()
	wall := float64(now.UnixNano()) / 1e9
	if l.Expires <= l.Issued || l.Expires-l.Issued > 60 || wall < l.Issued-1 || wall >= l.Expires {
		return false
	}
	deadline := now.Add(time.Duration(min(60, l.Expires-wall) * 1e9))
	if l != c.key || deadline.Before(c.deadline) {
		c.key, c.deadline = l, deadline
	}
	return now.Before(c.deadline)
}

func result(v *float64, start time.Time, mode string, cached, fallback bool) reading {
	return reading{v, mode, time.Since(start).Round(time.Millisecond).Seconds(), cached, fallback}
}

func (c *cache) fallback() (reading, error) {
	if !c.observed.IsZero() && time.Since(c.observed) <= 10*time.Second {
		return result(c.value, c.observed, "cache", true, true), nil
	}
	return reading{}, errors.New("no fresh aggregate")
}

func (c *cache) query(fetch func() (*float64, error)) (reading, error) {
	protected := c.active()
	start := time.Now()
	mode := "normal"
	if protected {
		mode = "cache"
		c.mu.Lock()
		if time.Since(c.observed) < 5*time.Second {
			v := result(c.value, c.observed, mode, true, false)
			c.mu.Unlock()
			return v, nil
		}
		if c.refreshing || start.Before(c.next) {
			defer c.mu.Unlock()
			return c.fallback()
		}
		c.refreshing = true
		c.next = start.Add(5 * time.Second)
		c.mu.Unlock()
	}
	val, err := fetch()
	c.mu.Lock()
	defer c.mu.Unlock()
	if protected {
		c.refreshing = false
		if err != nil || time.Since(start) > 10*time.Second {
			return c.fallback()
		}
	}
	if err != nil {
		return reading{}, err
	}
	if !start.Before(c.observed) {
		c.observed, c.value = start, val
	}
	return result(val, start, mode, false, false), nil
}
