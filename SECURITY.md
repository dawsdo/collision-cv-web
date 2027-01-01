# Security

Notes on the security posture of this project. It is currently a **local-development / demo application** — it runs on `localhost` and is not deployed to a public network. The items below reflect that context: what's addressed, and what would need to change before public hosting.

## Addressed

- **No secrets in the repo.** No API keys or credentials in tracked files or git history; `.env` is gitignored; a `gitleaks` pre-commit hook scans every commit.
- **No path traversal on upload.** Uploaded files are written via `tempfile.NamedTemporaryFile` (random names); the user-supplied filename is used only to validate its extension.
- **Upload content check.** The first bytes of a file must match JPEG, PNG, MP4, MOV or WebM, as well as its extension. This stops mislabeled files early; it doesn't prove that a file is harmless.
- **No injection surface.** No SQL/database, no shell or `subprocess`/`os.system`, no `eval`/`exec`, no untrusted `pickle`/`yaml.load`. The model path is hardcoded, not user-selected.
- **CORS restricted.** HTTP and WebSocket origins are limited to the local dev frontend — no wildcards.
- **No internals in errors.** Debug mode is off, and clients get generic error messages. Exception details go to the server log only.
- **Upload size limit.** `MAX_CONTENT_LENGTH` is set to 100 MB; oversized uploads are rejected with a 413 before being buffered to disk.
- **Live frame limits.** Each connection gets one frame processed at a time and at most 15 a second, and the server closes the connection on any Socket.IO packet over 2 MB. Model inference is serialized behind a lock.
- **Python dependencies pinned.** `requirements.txt` pins direct dependencies to exact versions, guarding against a malicious or broken upstream release (relevant for `ultralytics`, which has had supply-chain incidents).
- **Frontend dependencies locked.** `package-lock.json` is committed, so every install gets the same versions.

## Known items (to address before public deployment)

The app is safe to run locally, but the following should be addressed before exposing it on any public network — several current protections rely on the fact that only the local machine can reach the server:

- [ ] **Dependency updates.** `npm audit` was clean in July 2026, but advisories have been published since, including for Vite's dev server and for `ws`, which `package.json` overrides to a fixed version. Update these, then keep checking.
- [ ] **Authentication / access control.** No app-level auth. Acceptable for a localhost tool; required before public exposure.
- [ ] **Rate limiting across connections.** The live limits are per connection, so a client that opens many connections still gets many times the rate, and a non-browser client can bypass the CORS origin check. Uploads have no rate limit at all. Add limits per address or account.
- [ ] **Decoded image size.** Files are capped by size on disk, but a small, highly compressed image can still decode to a very large one. Check the dimensions before decoding.
- [ ] **WebSocket buffering.** The 2 MB cap is applied after a packet has been read into memory, and one message can be split across several packets. Put a proxy with its own limits in front of the server.
- [ ] **Production server.** Replace the Flask/Werkzeug dev server (`allow_unsafe_werkzeug=True`) with a production WSGI/ASGI server (gunicorn/uvicorn).
- [ ] **HTTPS / WSS.** The frontend's backend address can be set with `VITE_API_URL`, but it defaults to plain `http://localhost:5000`, and the backend's allowed origins are hardcoded. Serve both over TLS and make the origins configurable.
- [ ] **Transitive dependency pinning.** Direct dependencies are pinned; a fully reproducible build would also lock transitive dependencies (e.g. via a hash-pinned lockfile).

## Scope note

This is a personal / demo project, not production infrastructure. The checklist above is the honest set of steps required to deploy it safely — documented here rather than pretended-away. As parts of it ship (public upload demo), the corresponding items move up to "Addressed."
