---
title: Agent and automation operator guide
description: Non-negotiable architecture invariants, known dead ends, and verification commands for automated assistants deploying or adapting this repository.
---

# Agent and automation operator guide

Read this file first before modifying Compose files, troubleshooting a host, or planning an enterprise deployment. It lists the verified dead ends and security invariants so you do not waste turns rediscovering them.

## Start here (canonical files)

1. Run `./scripts/doctor` on the target Linux host before changing Compose files.
2. Run `./scripts/quickstart --check` after any repo edit (validates Python syntax, scripts, Compose invariants, frontmatter, SVGs, and documentation links without containers).
3. Use [docs/it-handoff.md](/docs/it-handoff.md) for VM sizing, DNS, firewall, WAF, IAM, and Day-0 starter templates (`stack/bootstrap/cloud-init.yaml`, `stack/systemd/grc-analytics.service`, `stack/compose.ingress.yaml`, `stack/compose.enterprise.example.yaml`).
4. Validate Compose merges without starting services:

```sh
STACK_ENGINE_SOCKET=/tmp/check.sock docker compose --env-file stack/.env.example \
  -f stack/compose.yaml -f stack/compose.ingress.yaml config --quiet
```

## Known dead ends (do not spin on these)

- **Do not try to make rootless Docker run notebooks by weakening networks.** `marimohub 0.7.3` requires a host-published port for every kernel container; rootless Docker refuses to publish ports on `internal: true` networks. Dropping `internal: true` from `kernels` breaks isolation and is not an acceptable fix. Use rootless **Podman 5.8+** with `pasta` instead.
- **Do not target OS releases below Podman 5.8.** RHEL/AlmaLinux/Rocky 10.1 (Podman 5.6), Debian 13 (5.4), and Ubuntu 26.04 (5.7) fail the floor. Require **RHEL/AlmaLinux/Rocky 10.2** or **Fedora 44**.
- **Do not override Podman's `--root` or `--runroot` on production hosts.** Custom store paths stall Podman systemd healthcheck timers. Keep the default `~/.local/share/containers/storage` on a guest-local Linux filesystem (never NFS/SMB).
- **Do not strip the WebSocket `Origin` fix from `stack/hub.Dockerfile` or switch base `marimohub` to `network_mode: host`.** `marimohub 0.7.3` rewrites proxied WebSocket `Origin` to `http://<MARIMOHUB_COMPUTE_DOCKER_HOST>:<port>`, which `marimo 0.26.1` rejects (`403`) on `169.254.1.3`. The fail-fast line in `stack/hub.Dockerfile` fixes WebSockets while keeping `marimohub` isolated inside its private `pasta` namespace behind Caddy.
- **Do not treat OpenLDAP `1.5.0` or Keycloak `start-dev` (H2) in `stack/identity/` as production targets.** Their CVE counts and dev storage do not apply to production; point Metabase directly at the enterprise LDAPS directory (port 636, read-only bind) and `marimohub`/Windmill directly at the enterprise OIDC IdP. If brokering OIDC through Keycloak, set `syncMode: FORCE` on both the IdP and group mappers (`IMPORT` leaves stale privileges after removal).
- **Do not expect `HTTP_PROXY`/`HTTPS_PROXY` env vars to cover DuckDB extensions or Windmill Python jobs' custom CAs.** DuckDB `INSTALL httpfs` requires explicit `SET http_proxy='...'` (or offline pre-staging). Windmill strips `SSL_CERT_FILE` from Python job subprocesses (and `uv` Python ignores `/etc/ssl/certs/ca-certificates.crt` without an explicit CA path). Avoid bare `localhost` in `NO_PROXY` if testing `*.localhost` targets in Python `urllib`.
- **Do not expect `loginctl enable-linger` alone to restart containers on reboot.** Install `stack/systemd/grc-analytics.service` (or `podman-restart.service`) and verify after an unattended reboot.
- **Do not expect local `marimohub` suspension or IdP disable to sever an already-open notebook WebSocket.** Suspension cuts REST (`403`) immediately, but active kernel WebSockets stay open until session expiry or explicit kernel force-stop (`DELETE /api/v1/projects/{project}/notebooks/{notebook}/sessions/{id}?force=true&wait=true`). Never unsuspend a departed `marimohub` user (can revive unexpired tokens).
- **Do not rely on live hypervisor snapshots for database backups, and never run `compose down --volumes` during upgrades or debugging.** PostgreSQL 17 SQL dumps must be restored as the original bootstrap superuser (`GRANTED BY` role checks fail under a different superuser).
- **Do not skip WAF exclusions on authenticated authoring paths.** Managed WAF SQLi/code rules false-positive block `POST /api/dataset` (Metabase), `POST /api/v1/projects/*/notebooks*` (`marimohub`), and `POST /api/w/*/scripts/*` (Windmill). Also keep edge WebSocket timeouts `>= 5m`, header limits `>= 32 KiB`, and strip `X-Forwarded-Email`/`X-Forwarded-User`/`Remote-User`/`Remote-Groups`.

## Repository editing rules

- Keep all images pinned by immutable `@sha256:` digest; do not add mutable `:latest` tags, auto-updaters, or extra daemons.
- Keep `docs/architecture.html` and `docs/assets/*.svg` generated from `docs/build_architecture.py` and `docs/assets/export_svg.py` rather than hand-editing generated outputs.
- Every `.md` file requires YAML frontmatter (`title:` and `description:`), repo-root `/...` internal links (never parent-relative links), blank lines around Markdown inside `<details>` blocks, and no middle-dot (`U+00B7`) separators.
- Keep enterprise examples framed by broad infrastructure category with mainstream examples; never commit real organization domains, internal IPs, secrets, or live logs.
