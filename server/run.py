"""Start the backend, print LAN address + pairing QR (terminal) and open the PC dashboard link.

  python -m server.run                    # HTTPS with a generated self-signed cert (default)
  python -m server.run --http             # plain HTTP (LAN only; PWA install/service worker limited)
  python -m server.run --certfile c.pem --keyfile k.pem   # mkcert / Tailscale / real cert
  python -m server.run --host 127.0.0.1   # loopback only (use with `tailscale serve`)
"""
from __future__ import annotations
import argparse, datetime, ipaddress, json, shutil, socket, subprocess, sys
import qrcode, uvicorn
from .config import Settings
from .main import create_app


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1)); return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def _ts_bin() -> str | None:
    return shutil.which("tailscale") or next((p for p in (r"C:\Program Files\Tailscale\tailscale.exe",
                                                          "/Applications/Tailscale.app/Contents/MacOS/Tailscale") if shutil.os.path.exists(p)), None)


def tailscale_info() -> dict | None:
    """Return {'ip','dns'} of this PC on the tailnet, or None if Tailscale isn't installed/connected."""
    b = _ts_bin()
    if not b:
        return None
    try:
        st = json.loads(subprocess.run([b, "status", "--json"], capture_output=True, text=True, timeout=10).stdout)
        ips = [i for i in st["Self"]["TailscaleIPs"] if "." in i]
        return {"ip": ips[0], "dns": st["Self"]["DNSName"].rstrip(".")} if ips and st.get("BackendState") == "Running" else None
    except Exception:
        return None


def tailscale_cert(cfg: Settings, dns: str):
    """Real Let's Encrypt cert for <pc>.<tailnet>.ts.net (needs HTTPS enabled in the Tailscale admin console)."""
    c, k = cfg.data_dir / "ts-cert.pem", cfg.data_dir / "ts-key.pem"
    r = subprocess.run([_ts_bin(), "cert", "--cert-file", str(c), "--key-file", str(k), dns], capture_output=True, text=True, timeout=90)
    return (str(c), str(k)) if r.returncode == 0 and c.exists() else None


def self_signed(cfg: Settings, ip: str):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    cert, key = cfg.data_dir / f"cert-{ip}.pem", cfg.data_dir / f"key-{ip}.pem"
    if cert.exists() and key.exists():
        return str(cert), str(key)
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "shorts-remote")])
    san = x509.SubjectAlternativeName([x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address(ip)),
                                       x509.IPAddress(ipaddress.ip_address("127.0.0.1"))])
    now = datetime.datetime.now(datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(now)
         .not_valid_after(now + datetime.timedelta(days=825)).add_extension(san, False)
         .sign(k, hashes.SHA256()))
    cert.write_bytes(c.public_bytes(serialization.Encoding.PEM))
    key.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                    serialization.NoEncryption()))
    return str(cert), str(key)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host"); ap.add_argument("--port", type=int)
    ap.add_argument("--tailscale", action="store_true", help="bind only to the Tailscale interface; works on any Wi-Fi")
    ap.add_argument("--local", action="store_true", help="browser-only on this PC: http://localhost, no pairing")
    ap.add_argument("--http", action="store_true"); ap.add_argument("--certfile"); ap.add_argument("--keyfile")
    a = ap.parse_args()
    cfg = Settings()
    if a.host: cfg.host = a.host
    if a.port: cfg.port = a.port
    if a.local:
        app = create_app(cfg)
        print(f"\n  Shorts Remote (browser-only) -> http://localhost:{cfg.port}\n  Open that link in your browser. No pairing needed.")
        print(f"  Pipeline: {cfg.pipeline}   (videos are saved in {cfg.data_dir / 'outputs'})\n")
        return uvicorn.run(app, host="127.0.0.1", port=cfg.port, proxy_headers=False, server_header=False)
    ip, name, ssl = None, None, {}
    if a.tailscale:
        ts = tailscale_info()
        if not ts:
            if not _ts_bin():
                sys.exit("Tailscale is not installed on this PC. Install it from tailscale.com/download, sign in, then retry.")
            sys.exit("Tailscale is installed but this PC isn't connected (logged out or stopped).\n"
                     "Open the Tailscale tray icon -> Log in (same account as your phone), or run:  tailscale up\n"
                     "Check with:  tailscale status   then retry.")
        ip, name, cfg.host = ts["ip"], ts["dns"], ts["ip"]
        from . import auth as _auth; _auth.LOCAL_ADDRS.add(ip)    # unreachable from the company LAN
        got = tailscale_cert(cfg, name)
        if got:
            ssl = {"ssl_certfile": got[0], "ssl_keyfile": got[1]}
        else:
            print("  Note: 'tailscale cert' unavailable (enable HTTPS in the Tailscale admin DNS page for a trusted cert). Using self-signed.")
    ip = ip or (lan_ip() if cfg.host in ("0.0.0.0", "::") else cfg.host)
    if a.certfile and a.keyfile:
        ssl = {"ssl_certfile": a.certfile, "ssl_keyfile": a.keyfile}
    elif not ssl and not a.http:
        c, k = self_signed(cfg, ip); ssl = {"ssl_certfile": c, "ssl_keyfile": k}
    scheme = "https" if ssl else "http"
    app = create_app(cfg)
    trusted = a.tailscale and "ts-cert" in ssl.get("ssl_certfile", "")
    app.state.public_url = f"{scheme}://{name if trusted else ip}:{cfg.port}"
    code = app.state.auth.new_pairing_code()
    link = f"{app.state.public_url}/#pair={code['code']}"
    print(f"\n  Shorts Remote running on {app.state.public_url}")
    print(f"  PC dashboard (this PC only): {scheme}://{ip if a.tailscale else 'localhost'}:{cfg.port}/dashboard")
    print(f"  One-time pairing code: {code['code']}  (valid {code['expires_in']//60} min)\n")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        q = qrcode.QRCode(border=1); q.add_data(link); q.print_ascii(invert=True)
    except Exception:
        print(f"  (QR unavailable in this terminal) Open: {link}")
    print(f"\n  Or open the PC dashboard to show a larger QR.")
    if not ssl:
        print("\n  WARNING: plain HTTP. Use only on a trusted Wi-Fi; see README for HTTPS.")
    uvicorn.run(app, host=cfg.host, port=cfg.port, proxy_headers=False, server_header=False, **ssl)


if __name__ == "__main__":
    main()
