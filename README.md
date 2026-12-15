# Shorts Remote: phone control for the AI Shorts Creator

A lightweight phone-facing layer (FastAPI + PWA). The PC does all AI work. The phone only controls it and
uploads media. There is no cloud dependency.

```
Phone (PWA) --HTTPS/LAN or Tailscale--> server/main.py (auth, uploads, commands, SSE)
                                              |  Jobs -> Pipeline.run(ctx)   <-- the ONLY seam to the AI stack
                                              v
                         your LLM / TTS / FFmpeg code (server/pipeline.py protocol)
```

## Run

```
pip install -r requirements.txt
python -m server.run                 # HTTPS (self-signed), prints LAN URL, pairing code and QR
```

1. Open `https://localhost:8443/dashboard` on the PC (host-only). It shows the address, QR, devices and active jobs.
2. Scan the QR with the phone camera. It opens the PWA and pairs it with the one-time code.
3. Pick or upload media, type a command, watch progress, preview and download.

Options: `--host 127.0.0.1` (loopback only), `--port`, `--http`, `--certfile/--keyfile`.
Env: `SHORTS_DATA`, `SHORTS_LIBRARY_DIRS` (PC folders to index, separated by `;` on Windows),
`SHORTS_MAX_UPLOAD_MB` (default 4096), `SHORTS_CHUNK_MB`, `SHORTS_OLLAMA_URL` / `SHORTS_OLLAMA_MODEL`
(optional local LLM for command parsing), `SHORTS_PIPELINE=package.module:Class`.

## Plugging in the real pipeline

Implement `run(ctx) -> Path | None` (see `server/pipeline.py`). Call `ctx.report(stage, progress, message, ...)`
for the stages `planning`, `story`, `voiceover` and `rendering`. Pass `story=` and `timeline=` to show them on the phone.
Call `ctx.check_cancel()` in long loops so Stop works. Write the MP4 to `ctx.out_path`.
`ctx.params` holds the validated settings (`duration_s`, `voice`, `language`, `style`, `randomness`,
`avoid_blurry`, `revision`). `ctx.media` is the selected media rows.
The default `SimulatedPipeline` only fakes progress. It renders a placeholder MP4 if `ffmpeg` is on PATH.

## Security model

| Concern          | Control                                                                                                                                                                                                                   |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Who can connect  | One-time 8-digit code (5 min, 5 tries, per-IP lockout), created only from the host PC                                                                                                                                     |
| Sessions         | 256-bit random device token. Only its SHA-256 is stored. Revocable per device (PC dashboard or phone)                                                                                                                     |
| Cookie vs header | State-changing requests need the `Authorization` header. The HttpOnly SameSite=Strict cookie works for GET only (img/video/SSE), so there is no cross-site forgery                                                        |
| Admin endpoints  | `/admin/*` and `/dashboard` work only for direct loopback connections. They are refused if any proxy header is present, so tunnels and reverse proxies can't reach them                                                   |
| Exposed surface  | No `/docs` or OpenAPI. No model, DB or shell endpoints. Pre-auth surface is the static PWA and `/api/pair`                                                                                                                |
| Files            | Extension allowlist, magic-byte check, size cap, sanitized names. Media is served only from the uploads dir and configured library dirs                                                                                   |
| Commands         | The LLM or rules can only emit one of 9 typed pydantic commands. Dispatch is a fixed table with no shell, SQL or Python. Delete and YouTube publish need explicit confirmation. Every command is audited (`/admin/audit`) |
| Phone gallery    | Only files you pick in the system file picker are read. Nothing is scanned                                                                                                                                                |

### Local Wi-Fi: use HTTPS

Plain HTTP on Wi-Fi lets others on the network sniff the token. Service workers and PWA install also need a secure context.

- Default `--` self-signed cert: encrypted, but the phone warns once. Browsers may refuse install/service worker on an untrusted cert.
- Better: [`mkcert`](https://github.com/FiloSottile/mkcert). Install its root CA on the phone, then
  `mkcert <pc-lan-ip>` and run with `--certfile ... --keyfile ...`.
- Don't forward router ports to the internet.

### Company Wi-Fi / away from home: Tailscale (recommended)

Office Wi-Fi usually isolates devices, so the phone can't reach the PC directly. Tailscale builds a private
encrypted link between your own devices and works on any network, with no router changes.

1. Install Tailscale on the PC and on the phone (App Store / Play Store). Sign in to the **same account** on both.
   Check that your company policy allows it.
2. Optional: in the Tailscale admin console, open DNS, enable **HTTPS Certificates**, so the phone gets a trusted cert.
3. On the PC: `python -m server.run --tailscale`. It listens **only** on the Tailscale interface, so nobody on the office LAN can reach it.
4. Open `https://<pc-ip>:8443/dashboard` on the PC (the address is printed), click "Generate pairing QR", and scan it
   with the phone camera. The Tailscale app must be connected on the phone.

Manual alternative:

Install Tailscale on the PC and the phone, with no port forwarding. Then either:

- `python -m server.run --host 127.0.0.1 --http` and `tailscale serve --https=443 localhost:8443`, which gives a real
  `https://<pc>.<tailnet>.ts.net` certificate, reachable only by your tailnet. Because `tailscale serve` adds proxy
  headers, admin endpoints stay host-only. Or
- run with `--certfile/--keyfile` from `tailscale cert` and open `https://<pc>.<tailnet>.ts.net:8443`.

Pair from the PC dashboard as usual. The QR points to the address in `app.state.public_url`. When using Tailscale,
type the tailnet URL plus `/#pair=<code>` on the phone.

## Behaviour notes

- **Resumable uploads:** the phone sends 4 MB chunks at explicit offsets. After a network drop it asks the server
  how much it has, then continues. Re-selecting the same file after closing the browser also resumes it.
- **Jobs survive disconnects:** status, story, timeline and the event log live in SQLite. SSE replays missed
  events (`Last-Event-ID`). The UI also polls as a fallback. A job running when the PC server restarts is marked
  failed with a Retry button.
- **ETA** is shown only for voice-over and rendering, once there is enough progress to extrapolate.
- **Modifications** ("make it 45s", "regenerate the ending", "female voice") create a new job linked to the
  original with the change applied. The original stays available.
- YouTube publishing is wired to the confirmation flow, but returns "not configured" until you add an uploader.

## Tests

`python -m pytest -q` runs 11 API tests covering auth, pairing, revocation, upload resume and validation,
command safety and confirmation, stop/retry, and SSE replay.
