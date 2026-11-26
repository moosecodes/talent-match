#!/usr/bin/env bash
# Runs ON THE DROPLET as root (via sudo), started by deploy/deploy.sh:
#
#   sudo bash remote-deploy.sh <release-name> <path-to-release.tar.gz>
#
# 1. Creates /opt/talent-match and installs the secrets file on first run
# 2. Unpacks the release and builds/starts the container
# 3. Waits for /api/health, then points `current` at the release
#    (or restores the previous release if the health check fails)
# 4. Installs the talent.moosecodes.net block as /opt/caddy-sites/talent.caddy
#    when it changed, validates it, and reloads Caddy (restoring it if invalid)
#
# Caddy is the standalone edge app in /opt/edge (container edge-caddy-1, host
# network), so the app only listens on 127.0.0.1.
set -euo pipefail

RELEASE_NAME="$1"
TARBALL="$2"
BASE=/opt/talent-match
OWNER="${SUDO_USER:-deploy}"
UPLOADS="$(getent passwd "$OWNER" | cut -d: -f6)/talent-match-uploads"
BIND=127.0.0.1        # the edge Caddy uses host networking
PORT=8100
EDGE=edge-caddy-1            # the Caddy container, from /opt/edge
SITES_DIR=/opt/caddy-sites   # imported by the edge Caddy
SITE_FILE="$SITES_DIR/talent.caddy"
DOMAIN=talent.moosecodes.net
KEEP=5

[ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }
log() { printf '\n==> %s\n' "$*"; }

# Before the edge cutover, Caddy ran in a Docker network and couldn't reach
# 127.0.0.1, so moving the app there would take the site down. Check first.
if [ "$(docker inspect -f '{{.State.Running}}' "$EDGE" 2>/dev/null)" != "true" ]; then
  echo "$EDGE isn't running. This release needs the /opt/edge Caddy; do the cutover"
  echo "(see the droplet-edge README) or deploy v1.3.0 instead."
  exit 1
fi

# ---------------------------------------------------------------- 1. layout
log "Preparing $BASE"
install -d -o "$OWNER" -g "$OWNER" "$BASE" "$BASE/releases"
install -d -m 700 -o root -g root "$BASE/shared"
# Recruiter-code database, written by the container's user (uid 10001)
install -d -m 700 -o 10001 -g 10001 "$BASE/shared/data"
ENV_FILE="$BASE/shared/talent.env"
if [ -f "$UPLOADS/talent.env" ]; then
  install -m 600 -o root -g root "$UPLOADS/talent.env" "$ENV_FILE"
  shred -u "$UPLOADS/talent.env" 2>/dev/null || rm -f "$UPLOADS/talent.env"
  echo "Installed new secrets file."
fi
[ -f "$ENV_FILE" ] || { echo "Missing $ENV_FILE (see deploy/talent.env.example)."; exit 1; }

# --------------------------------------------------------------- 2. release
RELEASE="$BASE/releases/$RELEASE_NAME"
log "Unpacking $RELEASE_NAME"
rm -rf "$RELEASE"
install -d -o "$OWNER" -g "$OWNER" "$RELEASE"
tar -xzf "$TARBALL" -C "$RELEASE"
chown -R "$OWNER:$OWNER" "$RELEASE"
rm -f "$TARBALL"

PREVIOUS=""
[ -L "$BASE/current" ] && PREVIOUS="$(readlink -f "$BASE/current")"

compose() {
  local dir="$1"; shift
  (cd "$dir" && TALENT_VERSION="$(basename "$dir")" TALENT_BIND="$BIND" TALENT_PORT="$PORT" \
    TALENT_ENV_FILE="$ENV_FILE" docker compose -f deploy/compose.production.yaml "$@")
}

log "Building image"
compose "$RELEASE" build
log "Starting container"
compose "$RELEASE" up -d --remove-orphans

log "Waiting for health check on $BIND:$PORT"
healthy=""
for _ in $(seq 1 40); do
  if curl -fsS "http://$BIND:$PORT/api/health" >/dev/null 2>&1; then healthy=1; break; fi
  sleep 2
done

if [ -z "$healthy" ]; then
  echo "Health check failed. Recent logs:"
  compose "$RELEASE" logs --tail 60 || true
  if [ -n "$PREVIOUS" ] && [ -d "$PREVIOUS" ]; then
    log "Restoring previous release $(basename "$PREVIOUS")"
    compose "$PREVIOUS" up -d
  fi
  exit 1
fi
curl -fsS "http://$BIND:$PORT/api/health"; echo
ln -sfn "$RELEASE" "$BASE/current"
ls -1dt "$BASE"/releases/* | tail -n +$((KEEP + 1)) | xargs -r rm -rf
docker image prune -f >/dev/null

# ----------------------------------------------------------------- 3. Caddy
# The edge Caddy imports every /opt/caddy-sites/*.caddy file (mounted into the
# container at /etc/caddy/sites). Install this site's block there, never in
# /opt/edge, then validate and reload.
SITE_SRC="$RELEASE/deploy/Caddyfile.talent"
if cmp -s "$SITE_SRC" "$SITE_FILE"; then
  log "Caddy already serves $DOMAIN"
else
  log "Installing $SITE_FILE"
  BACKUP=""
  if [ -f "$SITE_FILE" ]; then
    BACKUP="$(mktemp)"
    cp -p "$SITE_FILE" "$BACKUP"
  fi
  install -m 644 -o "$OWNER" -g "$OWNER" "$SITE_SRC" "$SITE_FILE"
  if docker exec "$EDGE" caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1; then
    docker exec "$EDGE" caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
    echo "Caddy reloaded."
    [ -z "$BACKUP" ] || rm -f "$BACKUP"
  else
    echo "New site file failed validation; restoring the previous one."
    docker exec "$EDGE" caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile || true
    if [ -n "$BACKUP" ]; then mv "$BACKUP" "$SITE_FILE"; else rm -f "$SITE_FILE"; fi
    exit 1
  fi
fi

log "Deployed $RELEASE_NAME"
