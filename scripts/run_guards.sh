#!/usr/bin/env bash
# The offline guard tests, in one list that the pod and CI both run.
#
# Every entry here must pass without network, secrets or a browser: these are
# the checks that catch a guard that stopped guarding. Network-dependent tests
# belong in their own rail, not here.
#
#   bash scripts/run_guards.sh
set -u
cd "$(dirname "$0")/.." || exit 1
export PATH="$HOME/.local/bin:$PATH"
FFBIN=$(python3 -c "import os,static_ffmpeg;print(os.path.join(os.path.dirname(static_ffmpeg.__file__),'bin','linux'))" 2>/dev/null)
[ -d "$FFBIN" ] && export PATH="$FFBIN:$PATH"

GUARDS="test_measure_d10 test_watch_comment test_yt_health test_yt_auth_state
test_sync_upload_log test_workflow_deps test_repo_hygiene test_memory_budget test_publish_shorts_cap test_angle_pool
test_all_builders_4k test_content_no_repeat"

fail=0
for t in $GUARDS; do
  [ -f "scripts/$t.py" ] || { echo "SKIP $t (missing)"; continue; }
  out=$(timeout 600 python3 "scripts/$t.py" 2>&1); rc=$?
  if [ $rc -eq 0 ]; then
    echo "PASS $t -- $(printf '%s' "$out" | tail -1 | cut -c1-80)"
  else
    echo "FAIL $t (exit $rc)"
    printf '%s\n' "$out" | tail -12
    fail=$((fail + 1))
  fi
done

echo
if [ $fail -eq 0 ]; then echo "all guards passed"; else echo "$fail guard(s) failed"; fi
exit $([ $fail -eq 0 ] && echo 0 || echo 1)
