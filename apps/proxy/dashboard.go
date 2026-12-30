package main

import (
	"context"
	"crypto/subtle"
	"encoding/json"
	"net/http"
	"time"
)

// Both histories are process-local and protected by pool.mu. Only completed
// GET /average calls go into the request history, never scrapes or probes.
type history[T any] struct {
	slots []T
	next  int
}

func (h *history[T]) add(item T, capacity int) {
	if h.slots == nil {
		h.slots = make([]T, 0, capacity)
	}
	if len(h.slots) < cap(h.slots) {
		h.slots = append(h.slots, item)
	} else {
		h.slots[h.next] = item
	}
	h.next = (h.next + 1) % cap(h.slots)
}

func (h *history[T]) newestFirst() []T {
	n := len(h.slots)
	out := make([]T, n)
	for i := range out {
		out[i] = h.slots[(h.next+n-1-i)%n]
	}
	return out
}

type event struct {
	Replica
	Validation *validation     `json:"validation,omitempty"`
	At         int64           `json:"at"`
	ID         string          `json:"id"`
	Backend    string          `json:"backend"`
	First      string          `json:"first,omitempty"`
	Responded  bool            `json:"responded"`
	Status     int             `json:"status"`
	Duration   float64         `json:"ms"`
	Value      json.RawMessage `json:"value,omitempty"`
	Source     string          `json:"source,omitempty"`
}

type validation struct {
	Outcome  string   `json:"outcome"`
	Expected *float64 `json:"expected"`
	Observed *float64 `json:"observed"`
}

// Only the final response can identify the replica. Never derive it from a Service IP.
type Replica struct {
	Pod     string `json:"pod,omitempty"`
	UID     string `json:"podUID,omitempty"`
	Storage string `json:"storagePod,omitempty"`
}

type change struct {
	At     int64  `json:"at"`
	From   string `json:"from"`
	To     string `json:"to"`
	Reason string `json:"reason"`
}

type variant struct {
	Healthy bool   `json:"healthy"`
	Target  string `json:"target"`
	Image   string `json:"image"`
	ImageID string `json:"imageID"`
}

func (p *pool) record(e event) {
	p.mu.Lock()
	defer p.mu.Unlock()
	if class := e.Status / 100; class >= 2 && class <= 5 {
		p.requestCounts[class]++
	}
	if p.token == "" {
		return
	}
	e.At = time.Now().UnixMilli()
	p.events.add(e, 180)
}

// Join the two snapshots by the full proxy-generated ID. This is only done
// for authenticated dashboard reads, never on the /average request path.
func (p *pool) attachChecks(ctx context.Context, events []event) bool {
	if p.validationURL == "" {
		return false
	}
	ctx, cancel := context.WithTimeout(ctx, 500*time.Millisecond)
	defer cancel()
	var checks map[string]*validation
	if err := p.get(ctx, p.validationURL+"/validations", nil, &checks); err != nil || checks == nil {
		return false
	}
	for i := range events {
		events[i].Validation = checks[events[i].ID]
	}
	return true
}

// The deployment fixes the backend-to-image mapping for this process. A
// replacement pod always starts with an empty history and its own mapping.
func (p *pool) dashboard(w http.ResponseWriter, req *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	if p.token == "" || subtle.ConstantTimeCompare([]byte(req.Header.Get("Authorization")), []byte("Bearer "+p.token)) != 1 {
		http.NotFound(w, req)
		return
	}
	p.mu.Lock()
	active := "none"
	if p.active >= 0 {
		active = p.entries[p.active].route.backend
	}
	variants := make(map[string]variant)
	for _, s := range p.entries {
		r := s.route
		variants[r.backend] = variant{s.healthy, r.target.Host, r.image, r.imageID}
	}
	events := p.events.newestFirst()
	data := map[string]any{
		"at": time.Now().UnixMilli(), "mode": p.mode, "active": active, "variants": variants,
		"requests": events, "changes": p.changes.newestFirst(),
	}
	p.mu.Unlock()
	data["validationAvailable"] = p.attachChecks(req.Context(), events)
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(data)
}
