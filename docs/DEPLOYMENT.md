# Deployment

Talent Match runs as one Docker container on the `yesterbox-prod-01` droplet,
next to Yesterbox and the RAG chatbot. The droplet's existing Caddy server
terminates HTTPS and proxies `talent.moosecodes.net` to the container.

```
Internet ──443──> Caddy (droplet) ──127.0.0.1:8100──> talent-match container (uvicorn :8000)
                                                       ├─ /api/*   FastAPI
                                                       └─ /*       React build
```

| What | Where |
|---|---|
| Releases | `/opt/talent-match/releases/<version>-<sha>` (last 5 kept) |
| Current release | `/opt/talent-match/current` (symlink) |
| Secrets | `/opt/talent-match/shared/talent.env` (mode 600, never in git) |
| Compose file | `deploy/compose.production.yaml` |
| Caddy site block | `deploy/Caddyfile.talent` |
| Host port | `127.0.0.1:8100` (not reachable from outside) |

## One-time setup

1. **DNS**: add an `A` record `talent` → `107.170.64.16` for `moosecodes.net`.
2. **Server folders and secrets file**:
   ```bash
   ssh yesterbox 'bash -s' < deploy/setup-server.sh
   ssh yesterbox 'nano /opt/talent-match/shared/talent.env'   # add OPENAI_API_KEY, ACCESS_CODES
   ```
   See `deploy/talent.env.example` for every setting.
3. **Caddy**: add the block from `deploy/Caddyfile.talent` to the droplet's
   Caddyfile and reload Caddy. If Caddy runs in a container instead of on the
   host, use `reverse_proxy host.docker.internal:8100` (with
   `extra_hosts: ["host.docker.internal:host-gateway"]` on the Caddy service),
   or attach both containers to a shared Docker network.
4. **OpenAI spending limit**: set a monthly budget in the OpenAI dashboard.
   The app's own limits (`SCREENINGS_PER_DAY` and friends) are a second line of
   defense.

## Deploying

From your laptop:

```bash
deploy/deploy.sh v1.0.0      # or HEAD
```

It ships `git archive` of the ref over SSH, builds the image on the droplet,
starts it, waits for `/api/health`, and only then switches `current`. If the
health check fails it prints the logs and restarts the previous release.

From GitHub Actions: push a tag like `v1.0.1`. `.github/workflows/deploy.yml`
runs the tests and then the same script. It needs three repository secrets:
`DEPLOY_SSH_KEY`, `DEPLOY_HOST` (`deploy@107.170.64.16`) and
`DEPLOY_KNOWN_HOSTS` (`ssh-keyscan 107.170.64.16`).

## Operating it

```bash
ssh yesterbox
cd /opt/talent-match/current
docker compose -f deploy/compose.production.yaml ps
docker compose -f deploy/compose.production.yaml logs -f --tail 100
curl -s 127.0.0.1:8100/api/health
```

- **Rotate access codes**: edit `ACCESS_CODES` in `talent.env`, then
  `docker compose -f deploy/compose.production.yaml up -d` (recreates the container).
- **Turn live screening off**: set `ACCESS_CODES=` (empty). The demo keeps working.
- **Resources**: the container is capped at 768 MB RAM and 1 CPU. It idles at
  roughly 150 MB.
- **State**: screenings, results and rate-limit counters are held in memory and
  reset on restart. Nothing is written to disk; uploaded files are deleted
  as soon as their text is extracted.

## Refreshing the demo

```bash
python scripts/build_demo.py           # needs OPENAI_API_KEY and the sample data unpacked
git add talent_match/web/demo_data && git commit -m "Refresh demo data"
```
