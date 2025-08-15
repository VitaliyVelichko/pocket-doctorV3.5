Pocket Doctor — V3.5-RC Full (merged)
Source layers (priority ↓):
  - v3.5 overlay (/ui, mobile, tools) — highest
  - v2.9 core-ui
  - v2.8 full — base
Rebuild: docker compose -f compose/docker-compose.dev.yml build --no-cache api && docker compose -f compose/docker-compose.dev.yml up -d api nginx
