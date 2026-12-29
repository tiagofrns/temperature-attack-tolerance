mod cache;

use cache::Cache;
use serde_json::{json, Value};
use std::collections::{HashMap, VecDeque};
use std::env;
use std::net::IpAddr;
use std::sync::Mutex;
use std::time::{Duration, Instant};
use tiny_http::{Header, Method, Request, Response, Server};
use ureq::Agent;

fn env_or(key: &str, default: &str) -> String {
    env::var(key).unwrap_or_else(|_| default.into())
}

// Outer None means invalid statistics. A valid empty dataset yields JSON null.
fn average(raw: &[u8]) -> Option<Option<f64>> {
    let data: Value = serde_json::from_slice(raw).ok()?;
    let count = data["measurements"].as_u64()?;
    let total = data["sum_temperature"].as_f64()?;
    if count == 0 {
        return Some(None);
    }
    let quotient = total / count as f64;
    Some(Some(format!("{quotient:.2}").parse().ok()?))
}

#[derive(Default)]
struct Metrics {
    statuses: HashMap<u16, u64>,
    storage: u64,
    fresh: u64,
    fallback: u64,
}

struct Analytics {
    pod: String,
    pod_uid: String,
    storage: String,
    lease: String,
    http: Agent,
    cache: Cache,
    metrics: Mutex<Metrics>,
    limit: usize,
    calls: Mutex<HashMap<IpAddr, VecDeque<Instant>>>,
}

impl Analytics {
    fn fetch(&self, id: Option<&str>, storage_pod: &mut Option<String>) -> Option<Option<f64>> {
        let mut request = self.http.get(&self.storage);
        if let Some(id) = id {
            request = request
                .header("X-Request-ID", id)
                .header("X-Analytics-Pod", &self.pod);
        }
        self.metrics.lock().unwrap().storage += 1;
        let mut response = request.call().ok()?;
        if response.status() != 200 {
            return None;
        }
        let bytes = response
            .body_mut()
            .with_config()
            .limit(65536)
            .read_to_vec()
            .ok()?;
        let value = average(&bytes)?;
        let headers = response.headers();
        if id.is_some()
            && headers
                .get("X-Storage-Request-ID")
                .and_then(|v| v.to_str().ok())
                == id
        {
            *storage_pod = headers
                .get("X-Storage-Pod")
                .and_then(|v| v.to_str().ok())
                .map(str::to_owned);
        }
        Some(value)
    }

    fn admit(&self, ip: IpAddr) -> (bool, usize) {
        if self.limit == 0 {
            return (true, 0);
        }
        let mut calls = self.calls.lock().unwrap();
        let now = Instant::now();
        calls.retain(|_, q| {
            q.back()
                .is_some_and(|t| now.duration_since(*t) < Duration::from_secs(1))
        });
        let q = calls.entry(ip).or_default();
        while q
            .front()
            .is_some_and(|t| now.duration_since(*t) >= Duration::from_secs(1))
        {
            q.pop_front();
        }
        let ok = q.len() < self.limit;
        if ok {
            q.push_back(now);
        }
        (ok, self.limit - q.len())
    }

    fn metrics(&self) -> String {
        let active = u8::from(self.cache.active(&self.lease));
        let m = self.metrics.lock().unwrap();
        let mut text=format!("analytics_rate_limit_per_second {}\nanalytics_protection_active {}\nanalytics_storage_requests_total {}\n",self.limit,active,m.storage);
        for code in [200, 429, 502, 500] {
            text += &format!(
                "analytics_requests_total{{status=\"{code}\"}} {}\n",
                m.statuses.get(&code).unwrap_or(&0)
            );
        }
        text+&format!("analytics_cache_responses_total{{reason=\"fresh\"}} {}\nanalytics_cache_responses_total{{reason=\"fallback\"}} {}\n",m.fresh,m.fallback)
    }

    fn serve(&self, req: Request) {
        let id = req
            .headers()
            .iter()
            .find(|h| h.field.equiv("X-Request-ID"))
            .map(|h| h.value.as_str())
            .filter(|s| !s.is_empty());
        let mut storage_pod = None;
        let path = req.url().split('?').next().unwrap_or("");
        let mut remaining = None;
        let mut content = "application/json";
        let (code, body) = if !matches!(req.method(), Method::Get | Method::Head) {
            (405, json!({"error":"Method not allowed"}).to_string())
        } else {
            match path {
                "/healthz" => (200, json!({"status":"ok"}).to_string()),
                "/metrics" => {
                    content = "text/plain; version=0.0.4; charset=utf-8";
                    (200, self.metrics())
                }
                "/average" => {
                    let Some(addr) = req.remote_addr() else {
                        return;
                    };
                    let (ok, left) = self.admit(addr.ip());
                    remaining = Some(left);
                    let (status, result) = if !ok {
                        (429, json!({"error":"Too many requests"}))
                    } else if let Some(val) =
                        self.cache.query(self.cache.active(&self.lease), || {
                            self.fetch(id, &mut storage_pod)
                        })
                    {
                        (200, val)
                    } else {
                        (
                            502,
                            json!({"error":"Storage unavailable or invalid response"}),
                        )
                    };
                    if result["cached"] != false {
                        storage_pod = None;
                    }
                    let mut m = self.metrics.lock().unwrap();
                    *m.statuses.entry(status).or_default() += 1;
                    if result["cache_fallback"] == true {
                        m.fallback += 1;
                    } else if result["cached"] == true {
                        m.fresh += 1;
                    }
                    (status, result.to_string())
                }
                _ => (404, json!({"error":"Not found"}).to_string()),
            }
        };
        let mut response = Response::from_string(body).with_status_code(code);
        let mut header = |k: &str, v: &str| response.add_header(Header::from_bytes(k, v).unwrap());
        header("Content-Type", content);
        header("X-Analytics-Implementation", "rust");
        if let Some(left) = remaining {
            header("X-Analytics-Pod", &self.pod);
            if !self.pod_uid.is_empty() {
                header("X-Analytics-Pod-UID", &self.pod_uid);
            }
            if let (Some(id), Some(pod)) = (id, storage_pod) {
                header("X-Storage-Request-ID", id);
                header("X-Storage-Pod", &pod);
            }
            header("Cache-Control", "no-store");
            if self.limit != 0 {
                header("X-RateLimit-Limit", &self.limit.to_string());
                header("X-RateLimit-Remaining", &left.to_string());
                header("Retry-After", "1");
            }
        }
        let _ = req.respond(response);
    }
}

fn main() {
    let enabled: bool = env_or("ANALYTICS_RATE_LIMIT_ENABLED", "true")
        .to_lowercase()
        .parse()
        .expect("invalid rate limit flag");
    let limit: usize = env_or("ANALYTICS_RATE_LIMIT_PER_SECOND", "5")
        .parse()
        .expect("invalid limit");
    assert!(limit > 0);
    let config = Agent::config_builder()
        .proxy(None)
        .max_redirects(0)
        .timeout_global(Some(Duration::from_secs(3)))
        .timeout_connect(Some(Duration::from_secs(1)))
        .timeout_recv_response(Some(Duration::from_secs(2)))
        .build();
    let service = Analytics {
        pod: env::var("POD_NAME").unwrap_or_else(|_| env_or("HOSTNAME", "")),
        pod_uid: env_or("POD_UID", ""),
        storage: format!(
            "{}/stats",
            env_or("STORAGE_URL", "http://127.0.0.1:5002").trim_end_matches('/')
        ),
        http: config.into(),
        lease: env_or(
            "ANALYTICS_PROTECTION_FILE",
            "/run/analytics-protection/cache.json",
        ),
        limit: if enabled { limit } else { 0 },
        cache: Cache::default(),
        calls: Mutex::default(),
        metrics: Mutex::default(),
    };
    let server = Server::http("0.0.0.0:5003").expect("listen");
    std::thread::scope(|scope| {
        for _ in 0..20 {
            scope.spawn(|| {
                for req in server.incoming_requests() {
                    service.serve(req);
                }
            });
        }
    });
}
