#!/usr/bin/env bash
# Install the packages a rail needs, without the image's dead third-party apt sources.
#
# Measured 2026-12-14 (publish-batch run 49293457739): the ubuntu-26.04 runner image
# ships a sources file pointing at packages.microsoft.com/ubuntu/26.04, which answers
# 403 ("The repository ... is no longer signed"), so `apt-get update` exits 100 and the
# rail dies in its install step before it does any work. We install nothing from
# Microsoft, so the file is dropped and apt is retried before the failure is believed.
#
# Measured 2026-12-22 (tests run 51083291096, publish-shorts run 51191000406): a slow
# mirror turned `apt-get install` into a 420 s stall, `timeout` killed it with 124, and
# because the install was not retried the whole job died -- twice in one night, on two
# different rails. Every apt call now carries its own connection timeout, is retried,
# and names itself when it fails.
#
# Usage: bash scripts/apt_ready.sh ffmpeg fonts-tlwg-garuda ...
set -uo pipefail

# A slow mirror must cost minutes, not the whole rail window (measured 2026-12-09:
# one run sat 26 minutes in its install step and never reached the build).
TIMEOUT="${APT_TIMEOUT:-600}"
PAUSE="${APT_RETRY_SLEEP:-5}"
APT_OPTS=(-o Acquire::Retries=3 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30)

run() {
  if command -v timeout >/dev/null 2>&1; then timeout "$TIMEOUT" "$@"; else "$@"; fi
}

sudo rm -f /etc/apt/sources.list.d/*microsoft* /etc/apt/sources.list.d/azure-cli.list

retry() {
  local what="$1"; shift
  local i
  for i in 1 2 3; do
    if run sudo "$@"; then return 0; fi
    echo "$what failed (attempt $i/3), retrying in $((i * PAUSE))s" >&2
    sleep $((i * PAUSE))
  done
  echo "::error::$what failed three times; the rail cannot be trusted without it" >&2
  return 1
}

retry "apt-get update" apt-get update -qq "${APT_OPTS[@]}" || exit 1

if [ "$#" -gt 0 ]; then
  retry "apt-get install $*" apt-get install -y -qq "${APT_OPTS[@]}" "$@" || exit 1
fi
