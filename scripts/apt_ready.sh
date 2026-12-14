#!/usr/bin/env bash
# Install the packages a rail needs, without the image's dead third-party apt sources.
#
# Measured 2026-12-14 (publish-batch run 49293457739): the ubuntu-26.04 runner image
# ships a sources file pointing at packages.microsoft.com/ubuntu/26.04, which answers
# 403 ("The repository ... is no longer signed"), so `apt-get update` exits 100 and the
# rail dies in its install step before it does any work. We install nothing from
# Microsoft, so the file is dropped and apt is retried before the failure is believed.
#
# Usage: bash scripts/apt_ready.sh ffmpeg fonts-tlwg-garuda ...
set -uo pipefail

# A slow mirror must cost minutes, not the whole rail window (measured 2026-12-09:
# one run sat 26 minutes in its install step and never reached the build).
run() {
  if command -v timeout >/dev/null 2>&1; then timeout 420 "$@"; else "$@"; fi
}

sudo rm -f /etc/apt/sources.list.d/*microsoft* /etc/apt/sources.list.d/azure-cli.list

ok=0
for i in 1 2 3; do
  if run sudo apt-get update -qq -o Acquire::Retries=3; then ok=1; break; fi
  echo "apt-get update failed (attempt $i/3), retrying in $((i * 5))s" >&2
  sleep $((i * 5))
done
if [ "$ok" != 1 ]; then
  echo "::error::apt-get update failed three times; the package lists are stale and the rail cannot be trusted" >&2
  exit 1
fi

if [ "$#" -gt 0 ]; then
  run sudo apt-get install -y -qq -o Acquire::Retries=3 "$@"
fi
