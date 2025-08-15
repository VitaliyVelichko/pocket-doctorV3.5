
# Pocket Doctor — V3.5-RC (UI Integrated Overlay)

This archive is an **overlay** for your existing `pocket-doctor v3.5-rc` repository.
It adds a production-ready **/ui** (same-origin static app) and drops fully wired **mobile/iOS** and **mobile/Android** demo clients.

## How to apply
1) Unzip this archive at the **root** of your V3.5 repository (it will create/replace only the files below).
2) Run the patch script to auto-wire FastAPI and Dockerfile:
   ```bash
   python3 tools/patch_repo.py
   ```
   The script will:
   - add `app.mount("/ui", ...)` into `api/app.py` (idempotent),
   - ensure your `api/Dockerfile` copies `static/` into the image.
3) Rebuild & run:
   ```bash
   docker compose -f compose/docker-compose.dev.yml build --no-cache api
   docker compose -f compose/docker-compose.dev.yml up -d api nginx
   ```
4) Make port **8080** Public (Codespaces → Ports).
5) Open:
   - UI: `https://<your-codespace>-8080.app.github.dev/ui/`
   - Swagger: `https://<your-codespace>-8080.app.github.dev/docs`
   - Health: `https://<your-codespace>-8080.app.github.dev/healthz`

## Where things live
- `api/static/ui/` — same-origin SPA (Login → Consent → Upload → Interpret).
- `mobile/ios/PocketDoctor/` — SwiftUI app (set API in `Config.swift`).
- `mobile/android/` — Android Compose app (set API in `Api.kt`).

## If you prefer Nginx to serve /ui
Instead of mounting via FastAPI, you can serve SPA directly from Nginx.
See `docs/nginx-ui-snippet.conf` and mount `./web/app:/usr/share/nginx/html/ui:ro` in `compose` (optional).
