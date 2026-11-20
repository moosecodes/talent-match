#!/usr/bin/env bash
# Deploy a git ref to the droplet.
#
#   deploy/deploy.sh            # deploy HEAD
#   deploy/deploy.sh v1.0.0     # deploy a tag
#
# Ships `git archive` of the ref over SSH (the repo is private, so the droplet
# never needs GitHub credentials), builds the image there, and switches the
# `current` symlink only after the new container passes its health check.
set -euo pipefail

REF="${1:-HEAD}"
HOST="${DEPLOY_HOST:-yesterbox}"          # SSH alias or user@host
BASE="${DEPLOY_DIR:-/opt/talent-match}"
PORT="${TALENT_PORT:-8100}"
KEEP=5

cd "$(git rev-parse --show-toplevel)"
VERSION="$(git describe --tags --always "$REF")"
SHA="$(git rev-parse --short "$REF")"
RELEASE="$BASE/releases/$VERSION-$SHA"

echo "Deploying $VERSION ($SHA) to $HOST:$RELEASE"

git archive --format=tar.gz "$REF" | ssh "$HOST" "
  set -euo pipefail
  test -f '$BASE/shared/talent.env' || { echo 'Missing $BASE/shared/talent.env'; exit 1; }
  mkdir -p '$RELEASE' && tar -xz -C '$RELEASE'
  cd '$RELEASE'
  export TALENT_VERSION='$VERSION' TALENT_PORT='$PORT' TALENT_ENV_FILE='$BASE/shared/talent.env'
  docker compose -f deploy/compose.production.yaml build
  docker compose -f deploy/compose.production.yaml up -d --remove-orphans

  echo 'Waiting for health check...'
  for i in \$(seq 1 30); do
    if curl -fsS 'http://127.0.0.1:$PORT/api/health' >/dev/null 2>&1; then
      ln -sfn '$RELEASE' '$BASE/current'
      echo \"Healthy: \$(curl -fsS http://127.0.0.1:$PORT/api/health)\"
      ls -1dt '$BASE'/releases/* | tail -n +$((KEEP + 1)) | xargs -r rm -rf
      docker image prune -f >/dev/null
      exit 0
    fi
    sleep 2
  done

  echo 'Health check failed. Recent logs:'
  docker compose -f deploy/compose.production.yaml logs --tail 50
  if [ -L '$BASE/current' ]; then
    echo 'Rolling back to the previous release...'
    cd \"\$(readlink -f '$BASE/current')\"
    export TALENT_VERSION=\"\$(basename \"\$PWD\" | sed 's/-[^-]*\$//')\"
    docker compose -f deploy/compose.production.yaml up -d
  fi
  exit 1
"
