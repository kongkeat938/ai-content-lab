#!/usr/bin/env bash
# Bring a fresh pod back to a working state in one step.
#
# A recycled pod loses site-packages and ~/.config; the vault is the only thing
# that survives. Run this before any rail work:
#
#   OPENHANDS_API_KEY="$OPENHANDS_API_KEY" bash scripts/pod_boot.sh
#
# The variable must appear in the command text, otherwise the secret is not
# injected and the vault restore fails with a 401.
set -u
cd "$(dirname "$0")/.." || exit 1

echo "== python deps =="
python3 -m pip install -q -r requirements.txt static-ffmpeg httplib2 \
  || { echo "pip failed"; exit 2; }
FFBIN=$(python3 -c "import os,static_ffmpeg;print(os.path.join(os.path.dirname(static_ffmpeg.__file__),'bin','linux'))" 2>/dev/null)
[ -d "$FFBIN" ] && export PATH="$FFBIN:$PATH" && echo "ffmpeg on PATH: $FFBIN"

if [ -n "${OPENHANDS_API_KEY:-}" ]; then
  echo "== tokens from vault =="
  for ch in genx dharma kongkeat-story; do
    out="$HOME/.config/content-lab/yt_token_$ch.json"
    [ -f "$out" ] && { echo "$ch: present"; continue; }
    python3 scripts/yt_vault.py get --slug "$ch" --out "$out" 2>&1 | tail -1
  done
else
  echo "OPENHANDS_API_KEY not set -- skipping vault restore"
fi

echo "== channel health =="
python3 scripts/yt_health.py
