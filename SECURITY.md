# Security

Notes on the security posture of this project. It is currently a **local-development / demo application** — it runs on `localhost` and is not deployed to a public network. The items below reflect that context: what's addressed, and what would need to change before public hosting.

## Addressed

- **No secrets in the repo.** No API keys or credentials in tracked files or git history; `.env` is gitignored; a `gitleaks` pre-commit hook scans every commit.
- **No path traversal on upload.** Uploaded files are written via `tempfile.NamedTemporaryFile` (random names); the user-supplied filename is used only to validate its extension.
- **No injection surface.** No SQL/database, no shell or `subprocess`/`os.system`, no `eval`/`exec`, no untrusted `pickle`/`yaml.load`. The model path is hardcoded, not user-selected.
- **CORS restricted.** HTTP and WebSocket origins are limited to the local dev frontend — no wildcards.
- **Debug mode off.** The server does not expose stack traces to clients.
- **Upload size limit.** `MAX_CONTENT_LENGTH` is set to 100 MB; oversized uploads are rejected with a 413 before being buffered to disk.
- **Python dependencies pinned.** `requirements.txt` pins direct dependencies to exact versions, guarding against a malicious or broken upstream release (relevant for `ultralytics`, which has had supply-chain incidents).
- **Frontend dependencies pinned & clean.** `package-lock.json` is committed; `npm audit` reports 0 vulnerabilities (`ws` is overridden to a patched version).

## Known items (to address before public deployment)

The app is safe to run locally, but the following should be addressed before exposing it on any public network — several current protections rely on the fact that only the local machine can reach the server:

- [ ] **Authentication / access control.** No app-level auth. Acceptable for a localhost tool; required before public exposure.
- [ ] **Rate limiting on inference endpoints.** The WebSocket frame handler runs a full model inference per frame with no per-connection throttling; a non-browser client can bypass the CORS origin check. Add server-side rate limiting / backpressure and cap `max_http_buffer_size`.
- [ ] **Production server.** Replace the Flask/Werkzeug dev server (`allow_unsafe_werkzeug=True`) with a production WSGI/ASGI server (gunicorn/uvicorn).
- [ ] **HTTPS / WSS + configurable URLs.** The frontend hardcodes `http://localhost:5000` and uses `ws://`. Move to `https://`/`wss://` and make the backend URL environment-configurable.
- [ ] **Stricter upload validation.** File type is validated by extension against an allowlist; add content/magic-byte validation as defense-in-depth (current risk is low because the only consumer is OpenCV/ultralytics decoding).
- [ ] **Transitive dependency pinning.** Direct dependencies are pinned; a fully reproducible build would also lock transitive dependencies (e.g. via a hash-pinned lockfile).

## Scope note

This is a personal / demo project, not production infrastructure. The checklist above is the honest set of steps required to deploy it safely — documented here rather than pretended-away. As parts of it ship (public upload demo), the corresponding items move up to "Addressed."
