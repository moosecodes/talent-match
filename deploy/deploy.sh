#!/usr/bin/env bash
# Deploy a git ref to talent.moosecodes.net.
#
#   deploy/deploy.sh                           # deploy HEAD
#   deploy/deploy.sh v1.0.0                    # deploy a tag
#   deploy/deploy.sh v1.0.0 --env talent.env   # also install/replace the secrets file
#
# Uploads `git archive` of the ref to the deploy user's home (the repo is
# private, so the droplet never needs GitHub credentials), then runs
# deploy/remote-deploy.sh with sudo. You'll be asked for the deploy user's
# sudo password once.
set -euo pipefail

REF="${1:-HEAD}"
shift || true
ENV_FILE=""
if [ "${1:-}" = "--env" ]; then ENV_FILE="$2"; fi

HOST="${DEPLOY_HOST:-yesterbox}"   # SSH alias or user@host
cd "$(git rev-parse --show-toplevel)"
VERSION="$(git describe --tags --always "$REF")"
SHA="$(git rev-parse --short "$REF^{commit}")"  # the commit, not an annotated tag object
NAME="$VERSION-$SHA"
UPLOADS='~/talent-match-uploads'

if [ -n "$(git status --porcelain)" ] && [ "$REF" = "HEAD" ]; then
  echo "Note: uncommitted changes are NOT deployed (git archive uses the commit)."
fi

echo "Uploading $NAME to $HOST"
ssh "$HOST" "mkdir -p $UPLOADS && chmod 700 $UPLOADS"
git archive --format=tar.gz "$REF" | ssh "$HOST" "cat > $UPLOADS/$NAME.tar.gz"
git show "$REF:deploy/remote-deploy.sh" | ssh "$HOST" "cat > $UPLOADS/remote-deploy.sh"
if [ -n "$ENV_FILE" ]; then
  ssh "$HOST" "umask 077 && cat > $UPLOADS/talent.env" < "$ENV_FILE"
fi

echo "Running the deploy on $HOST (sudo password needed)"
ssh -t "$HOST" "sudo bash $UPLOADS/remote-deploy.sh '$NAME' \$HOME/talent-match-uploads/$NAME.tar.gz"
