# Deployment

Talent Match runs as one Docker container on the `yesterbox-prod-01` droplet,
next to Yesterbox and the RAG chatbot. HTTPS is handled by the standalone edge
Caddy (the `droplet-edge` repo, installed in `/opt/edge`, container
`edge-caddy-1`). It owns ports 80/443 for every site on the droplet and
doesn't belong to any app.

```
Internet ──443──> Caddy (edge-caddy-1, host network)
                     │  reverse_proxy 127.0.0.1:8100
                     ▼
              talent-match container (uvicorn :8000)
               ├─ /api/*   FastAPI
               └─ /*       React build
```

The container's port is published only on `127.0.0.1`. The edge Caddy uses
host networking, so it can reach it; the internet can't. Talent Match shares
no Docker network with any other app.

Releases up to v1.3.0 listened on `172.30.77.1`, the gateway of Yesterbox's
Docker network, where the old Caddy lived. v1.3.1 and later refuse to deploy
until `edge-caddy-1` is running (see the cutover steps in the droplet-edge
README).

| What | Where |
|---|---|
| Releases | `/opt/talent-match/releases/<version>-<sha>` (last 5 kept) |
| Current release | `/opt/talent-match/current` (symlink) |
| Secrets | `/opt/talent-match/shared/talent.env` (root, mode 600, never in git) |
| Compose file | `deploy/compose.production.yaml` (project name `talent-match`) |
| Caddy site block | `deploy/Caddyfile.talent`, installed as `/opt/caddy-sites/talent.caddy` (imported by the edge Caddy) |
| Port | `127.0.0.1:8100` |

## Before the first deploy

1. **DNS**: add an `A` record `talent` → `107.170.64.16` for `moosecodes.net`,
   and wait until `dig +short talent.moosecodes.net` returns it. Caddy needs it
   to get the HTTPS certificate.
2. **Secrets file**: copy `deploy/talent.env.example`, fill in
   `OPENAI_API_KEY` and `ACCESS_CODES`, and pass it with `--env` on the first
   deploy (or whenever it changes).
3. **OpenAI spending limit**: set a monthly budget in the OpenAI dashboard.
   The app's own limits (`SCREENINGS_PER_DAY` and friends) are a second line of
   defense.

## Deploying

From your laptop (the SSH key must be loaded: `ssh-add ~/.ssh/yesterbox_do`):

```bash
deploy/deploy.sh v1.0.0 --env ~/secure/talent.env   # first deploy
deploy/deploy.sh v1.0.1                             # later deploys
```

You'll be asked for the deploy user's sudo password once. The script:

1. uploads `git archive` of the ref to `~/talent-match-uploads/` (the repo is
   private, so the droplet never needs GitHub credentials);
2. runs `deploy/remote-deploy.sh` with sudo, which creates `/opt/talent-match`
   on first run, installs the secrets file, builds the image and starts the
   container;
3. waits for `/api/health`, then switches `current`. If the health check fails
   it prints the logs and restarts the previous release;
4. whenever `deploy/Caddyfile.talent` has changed, installs it as
   `/opt/caddy-sites/talent.caddy`, validates the config inside
   `edge-caddy-1` and reloads Caddy. If validation fails it puts the previous
   file back, so the other sites are never left with a broken config. It
   never edits `/opt/edge` or another app's site file.

### Deploying from GitHub Actions (optional)

`.github/workflows/deploy.yml` can run the same script, but only if the deploy
user can run it without a sudo password. Because the script lives in a folder the
deploy user can write to, that gives anyone holding the deploy SSH key root on
the droplet, so it's off by default. To turn it on, add
`/etc/sudoers.d/talent-match` with
`deploy ALL=(root) NOPASSWD: /usr/bin/bash /home/deploy/talent-match-uploads/remote-deploy.sh *`
and the repository secrets `DEPLOY_SSH_KEY`, `DEPLOY_HOST`
(`deploy@107.170.64.16`) and `DEPLOY_KNOWN_HOSTS` (`ssh-keyscan 107.170.64.16`).

## Operating it

```bash
ssh yesterbox
sudo docker ps --filter name=talent-match
sudo docker logs -f --tail 100 talent-match-app-1
curl -s 127.0.0.1:8100/api/health
```

- **Rotate the admin code or the API key**: edit your local copy of `talent.env`
  and redeploy with `--env`.
- **Recruiter codes**: create, disable and delete them at
  `https://talent.moosecodes.net/admin` (sign in with the admin code). They and
  their usage log live in `/opt/talent-match/shared/data/talent-match.db`
  (SQLite), which survives redeploys. Back it up with
  `sudo sqlite3 /opt/talent-match/shared/data/talent-match.db ".backup /root/talent-match-codes.db"`.
- **Turn live screening off**: set `ACCESS_CODES=` (empty). The demo keeps working.
- **Resources**: the container is capped at 768 MB RAM and 1 CPU. It idles at
  roughly 150 MB.
- **State**: screenings, results and rate-limit counters are held in memory and
  reset on restart. The only thing written to disk is the recruiter-code
  database above; uploaded files are deleted as soon as their text is extracted.

## Refreshing the demo

```bash
python scripts/build_demo.py           # needs OPENAI_API_KEY and the sample data unpacked
git add talent_match/web/demo_data && git commit -m "Refresh demo data"
```
