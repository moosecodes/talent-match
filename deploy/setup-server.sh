#!/usr/bin/env bash
# One-time setup on the droplet, run as the deploy user:
#   ssh yesterbox 'bash -s' < deploy/setup-server.sh
set -euo pipefail
BASE=/opt/talent-match

sudo mkdir -p "$BASE/releases" "$BASE/shared"
sudo chown -R "$USER":"$USER" "$BASE"
if [ ! -f "$BASE/shared/talent.env" ]; then
  umask 077
  cat > "$BASE/shared/talent.env" <<'ENV'
LLM_PROVIDER=openai
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini
ACCESS_CODES=
ENV
  echo "Created $BASE/shared/talent.env: fill in OPENAI_API_KEY and ACCESS_CODES."
fi
ls -la "$BASE" "$BASE/shared"
