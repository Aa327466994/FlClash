import sys

# SOCKS5: greeting and auth in one packet.
# HTTP: CONNECT by IP (resolved through the proxy) instead of by name.
EDITS = []

EDITS.append(('concord/crates/proxy/src/socks5.rs', r'''    let methods: &[u8] = if user.is_some() {
        &[VERSION, 1, AUTH_PASSWORD]
    } else {
        &[VERSION, 1, AUTH_NONE]
    };
    io.write_all(methods).await?;
    io.flush().await?;
    let mut choice = [0u8; 2];
    io.read_exact(&mut choice).await?;
    if choice[0] != VERSION {
        return Err(fail("SOCKS version error"));
    }
    match (choice[1], user) {
        (AUTH_NONE, _) => {}
        (AUTH_PASSWORD, Some((name, pass))) => {
            let (name, pass) = (name.as_bytes(), pass.as_bytes());
            let name_len = u8::try_from(name.len()).map_err(|_| fail("username too long"))?;
            let pass_len = u8::try_from(pass.len()).map_err(|_| fail("password too long"))?;
            let mut auth = vec![1, name_len];
            auth.extend_from_slice(name);
            auth.push(pass_len);
            auth.extend_from_slice(pass);
            io.write_all(&auth).await?;
            io.flush().await?;
            let mut reply = [0u8; 2];
            io.read_exact(&mut reply).await?;
            if reply[1] != 0 {
                return Err(fail("SOCKS5 authentication failed"));
            }
        }
        _ => return Err(fail("SOCKS5 no acceptable authentication method")),
    }
''', r'''    // Send greeting and username/password in ONE write (same as V2Ray).
    let method = if user.is_some() { AUTH_PASSWORD } else { AUTH_NONE };
    let mut hello = vec![VERSION, 1, method];
    if let Some((name, pass)) = user {
        let (name, pass) = (name.as_bytes(), pass.as_bytes());
        let name_len = u8::try_from(name.len()).map_err(|_| fail("username too long"))?;
        let pass_len = u8::try_from(pass.len()).map_err(|_| fail("password too long"))?;
        hello.extend_from_slice(&[1, name_len]);
        hello.extend_from_slice(name);
        hello.push(pass_len);
        hello.extend_from_slice(pass);
    }
    io.write_all(&hello).await?;
    io.flush().await?;
    let mut choice = [0u8; 2];
    io.read_exact(&mut choice).await?;
    if choice[0] != VERSION {
        return Err(fail("SOCKS version error"));
    }
    match (choice[1], user) {
        (AUTH_NONE, None) => {}
        (AUTH_PASSWORD, Some(_)) => {
            let mut reply = [0u8; 2];
            io.read_exact(&mut reply).await?;
            if reply[1] != 0 {
                return Err(fail("SOCKS5 authentication failed"));
            }
        }
        _ => return Err(fail("SOCKS5 no acceptable authentication method")),
    }
'''))

EDITS.append(('concord/crates/proxy/src/http.rs', r'''use std::io;
use std::sync::Arc;
''', r'''use std::collections::HashMap;
use std::io;
use std::net::{Ipv4Addr, SocketAddr};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
'''))

EDITS.append(('concord/crates/proxy/src/http.rs', r'''struct HttpProxy {
    info: OutboundInfo,
    link: Link,
    auth: Option<(String, String)>,
    headers: Vec<(String, String)>,
}
''', r'''// A plain HTTP proxy shows the CONNECT target in clear text. Look the name up
// through the proxy itself (DoH to 1.1.1.1) and send CONNECT with the IP.
const DOH_IP: &str = "1.1.1.1";
const DOH_TTL: Duration = Duration::from_secs(300);
const DOH_TIMEOUT: Duration = Duration::from_secs(5);
const DOH_MAX: usize = 64 << 10;

struct Doh {
    tls: Arc<concord_tls::ClientConfig>,
    cache: Mutex<HashMap<String, (Ipv4Addr, Instant)>>,
}

impl Doh {
    fn cached(&self, name: &str) -> Option<Ipv4Addr> {
        let cache = self.cache.lock().ok()?;
        cache
            .get(name)
            .filter(|(_, at)| at.elapsed() < DOH_TTL)
            .map(|(ip, _)| *ip)
    }

    fn remember(&self, name: &str, ip: Ipv4Addr) {
        if let Ok(mut cache) = self.cache.lock() {
            if cache.len() >= 4096 {
                cache.clear();
            }
            cache.insert(name.to_string(), (ip, Instant::now()));
        }
    }
}

fn http_body(response: &[u8]) -> Option<Vec<u8>> {
    let at = response.windows(4).position(|w| w == b"\r\n\r\n")?;
    let head = response.get(..at)?.to_ascii_lowercase();
    let mut rest = response.get(at + 4..)?;
    if !head.windows(7).any(|w| w == b"chunked") {
        return Some(rest.to_vec());
    }
    let mut body = Vec::new();
    loop {
        let line = rest.windows(2).position(|w| w == b"\r\n")?;
        let size = std::str::from_utf8(rest.get(..line)?).ok()?;
        let size = usize::from_str_radix(size.split(';').next()?.trim(), 16).ok()?;
        if size == 0 {
            return Some(body);
        }
        let end = (line + 2).checked_add(size)?;
        body.extend_from_slice(rest.get(line + 2..end)?);
        rest = rest.get(end.checked_add(2)?..)?;
    }
}

fn first_a_record(response: &[u8]) -> Option<Ipv4Addr> {
    let json: serde_json::Value = serde_json::from_slice(&http_body(response)?).ok()?;
    json.get("Answer")?
        .as_array()?
        .iter()
        .filter(|a| a.get("type").and_then(serde_json::Value::as_u64) == Some(1))
        .find_map(|a| a.get("data")?.as_str()?.parse().ok())
}

struct HttpProxy {
    info: OutboundInfo,
    link: Link,
    auth: Option<(String, String)>,
    headers: Vec<(String, String)>,
    // None for TLS proxies: nothing to hide there
    doh: Option<Doh>,
}

impl HttpProxy {
    async fn hide_name(&self, cx: &DialCx<'_>, dst: &Address) -> Address {
        let (Some(doh), Address::Domain(host, port)) = (&self.doh, dst) else {
            return dst.clone();
        };
        let name: &str = host;
        let plain = |c: char| c.is_ascii_alphanumeric() || matches!(c, '-' | '.' | '_');
        if !name.chars().all(plain) {
            return dst.clone();
        }
        if let Some(ip) = doh.cached(name) {
            return Address::Socket(SocketAddr::from((ip, *port)));
        }
        match tokio::time::timeout(DOH_TIMEOUT, self.lookup(cx, doh, name)).await {
            Ok(Ok(ip)) => {
                doh.remember(name, ip);
                Address::Socket(SocketAddr::from((ip, *port)))
            }
            // lookup failed: behave as before
            _ => dst.clone(),
        }
    }

    async fn lookup(&self, cx: &DialCx<'_>, doh: &Doh, name: &str) -> io::Result<Ipv4Addr> {
        let mut stream = self.link.open(cx).await?;
        let auth = self.auth.as_ref().map(|(u, p)| (u.as_str(), p.as_str()));
        let server = Address::new(DOH_IP, 443);
        connect_handshake(&mut stream, &server, auth, &self.headers).await?;
        let mut tls = concord_tls::connect_config(&doh.tls, DOH_IP, stream).await?;
        let request = format!(
            "GET /dns-query?name={name}&type=A HTTP/1.1\r\nHost: {DOH_IP}\r\n\
             Accept: application/dns-json\r\nConnection: close\r\n\r\n"
        );
        tls.write_all(request.as_bytes()).await?;
        tls.flush().await?;
        let mut response = Vec::new();
        let mut chunk = [0u8; 2048];
        while response.len() < DOH_MAX {
            let n = tls.read(&mut chunk).await?;
            if n == 0 {
                break;
            }
            response.extend_from_slice(chunk.get(..n).unwrap_or_default());
            if let Some(ip) = first_a_record(&response) {
                return Ok(ip);
            }
        }
        Err(fail("no A record from DoH"))
    }
}
'''))

EDITS.append(('concord/crates/proxy/src/http.rs', r'''    async fn connect(&self, cx: &DialCx<'_>, dst: &Address) -> io::Result<BoxStream> {
        let mut stream = self.link.open(cx).await?;
''', r'''    async fn connect(&self, cx: &DialCx<'_>, dst: &Address) -> io::Result<BoxStream> {
        let dst = &self.hide_name(cx, dst).await;
        let mut stream = self.link.open(cx).await?;
'''))

EDITS.append(('concord/crates/proxy/src/http.rs', r'''        .then(|| (opts.username.clone(), opts.password.clone()));
    Ok(Arc::new(HttpProxy {
''', r'''        .then(|| (opts.username.clone(), opts.password.clone()));
    let doh = if opts.tls.enabled {
        None
    } else {
        Some(Doh {
            tls: concord_tls::http_client_config(ctx.trust.clone(), false, &["http/1.1"])?,
            cache: Mutex::default(),
        })
    };
    Ok(Arc::new(HttpProxy {
        doh,
'''))

files = {}
for path, old, new in EDITS:
    if path not in files:
        with open(path, encoding="utf-8") as f:
            files[path] = f.read()
    if files[path].count(old) != 1:
        sys.exit("PATCH FAILED: code has changed in " + path + ", nothing patched")
    files[path] = files[path].replace(old, new)

for path, text in files.items():
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)

print("PATCH OK: SOCKS5 handshake and HTTP CONNECT patched")
