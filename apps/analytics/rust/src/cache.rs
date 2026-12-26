use serde_json::{json, Value};
use std::fs::OpenOptions;
use std::io::Read;
use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
use std::sync::Mutex;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const TTL: Duration = Duration::from_secs(5);
const MAX_AGE: Duration = Duration::from_secs(10);

#[derive(Default)]
pub struct Cache {
    lease: Mutex<Option<(String, f64, f64, Instant)>>,
    state: Mutex<State>,
}

#[derive(Default)]
struct State {
    last: Option<(Instant, Option<f64>)>,
    refreshing: bool,
    next: Option<Instant>,
}

fn read_lease(path: &str) -> Option<(String, f64, f64)> {
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(path)
        .ok()?;
    let st = file.metadata().ok()?;
    if !st.is_file() || st.uid() != 0 || st.mode() & 0o022 != 0 {
        return None;
    }
    let mut raw = Vec::new();
    file.take(4097).read_to_end(&mut raw).ok()?;
    if raw.len() > 4096 {
        return None;
    }
    let obj: Value = serde_json::from_slice(&raw).ok()?;
    let id = obj["event_id"].as_str()?;
    let (a, b) = id.split_once('.')?;
    if obj["version"] != 1
        || obj["mode"] != "cache"
        || a.is_empty()
        || b.is_empty()
        || !a.bytes().chain(b.bytes()).all(|x| x.is_ascii_digit())
    {
        return None;
    }
    Some((
        id.into(),
        obj["issued_at"].as_f64()?,
        obj["expires_at"].as_f64()?,
    ))
}

fn reading(
    value: Option<f64>,
    start: Instant,
    protected: bool,
    cached: bool,
    fallback: bool,
) -> Value {
    json!({"average_temperature":value,"protection_mode":if protected {"cache"} else {"normal"},
        "stats_age_seconds":(start.elapsed().as_secs_f64()*1000.).round()/1000.,
        "cached":cached,"cache_fallback":fallback})
}

impl State {
    fn fallback(&self) -> Option<Value> {
        let (at, v) = self.last?;
        (at.elapsed() <= MAX_AGE).then(|| reading(v, at, true, true, true))
    }
}

impl Cache {
    pub fn active(&self, path: &str) -> bool {
        let Some((id, issued, expires)) = read_lease(path) else {
            return false;
        };
        let mut lease = self.lease.lock().unwrap();
        let now = Instant::now();
        let Ok(wall) = SystemTime::now().duration_since(UNIX_EPOCH) else {
            return false;
        };
        let wall = wall.as_secs_f64();
        if expires <= issued || expires - issued > 60. || wall < issued - 1. || wall >= expires {
            return false;
        }
        let mut end = now + Duration::from_secs_f64((expires - wall).min(60.));
        if let Some((prev, i, e, old)) = lease.as_ref() {
            if prev == &id && *i == issued && *e == expires {
                end = end.min(*old);
            }
        }
        *lease = Some((id, issued, expires, end));
        now < end
    }

    pub fn query(
        &self,
        protected: bool,
        fetch: impl FnOnce() -> Option<Option<f64>>,
    ) -> Option<Value> {
        let start = Instant::now();
        if protected {
            let mut s = self.state.lock().unwrap();
            if let Some((at, v)) = s.last {
                if at.elapsed() < TTL {
                    return Some(reading(v, at, true, true, false));
                }
            }
            if s.refreshing || s.next.is_some_and(|t| start < t) {
                return s.fallback();
            }
            s.refreshing = true;
            s.next = Some(start + TTL);
        }
        // Never hold the cache lock during Storage I/O.
        let result = fetch();
        let mut s = self.state.lock().unwrap();
        if protected {
            s.refreshing = false;
            if result.is_none() || start.elapsed() > MAX_AGE {
                return s.fallback();
            }
        }
        let value = result?;
        if s.last.is_none_or(|(at, _)| start >= at) {
            s.last = Some((start, value));
        }
        Some(reading(value, start, protected, false, false))
    }
}
