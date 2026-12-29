import sys

PATH = "concord/crates/proxy/src/socks5.rs"

OLD = r'''    let methods: &[u8] = if user.is_some() {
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
'''

NEW = r'''    // Send greeting and username/password in ONE write (same as V2Ray).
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
'''

with open(PATH, encoding="utf-8") as f:
    src = f.read()

if src.count(OLD) != 1:
    sys.exit("PATCH FAILED: SOCKS5 handshake code has changed, nothing patched")

with open(PATH, "w", encoding="utf-8") as f:
    f.write(src.replace(OLD, NEW))

print("PATCH OK: SOCKS5 greeting and auth are sent in one packet")
