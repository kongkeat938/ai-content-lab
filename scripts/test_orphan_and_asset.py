#!/usr/bin/env python3
"""The two silent failures must be catchable: an orphaned clip, and a green empty build."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_build_asset as A  # noqa: E402
import check_ready_publisher as R  # noqa: E402

bad = 0

# INC-004: a ready clip on a channel with no rail is an orphan.
orphans = R.find_orphans({"genx": [{"key": "k1", "state": "ready"}]}, {}, {"genx"}, set())
if not orphans:
    print("FAIL: a ready clip with no rail must be an orphan")
    bad += 1
# ... and the same clip is fine once a rail exists.
if R.find_orphans({"genx": [{"key": "k1", "state": "ready"}]},
                  {"genx": ["publish-batch.yml"]}, {"genx"}, set()):
    print("FAIL: a ready clip with a rail is not an orphan")
    bad += 1
# A published clip is never an orphan, rail or not.
if R.find_orphans({"genx": [{"key": "k1", "state": "published"}]}, {}, {"genx"}, set()):
    print("FAIL: a published clip cannot be an orphan")
    bad += 1
# Another agent's channel is not our business.
if R.find_orphans({"kongkeat": [{"key": "k9", "state": "ready"}]}, {}, {"genx", "dharma"}, set()):
    print("FAIL: a channel we do not own must be ignored")
    bad += 1

# INC-005: green and empty.
ok, why = A.judge([])
if ok or not why:
    print("FAIL: an empty release must be refused")
    bad += 1
ok, why = A.judge([{"name": "video.mp4", "size": 2_000_000, "state": "uploaded"}])
if ok:
    print("FAIL: a 2 MB 'video' must be refused")
    bad += 1
ok, why = A.judge([{"name": "video.mp4", "size": 792_000_000, "state": "uploaded"}])
if not ok:
    print(f"FAIL: a real asset must pass: {why}")
    bad += 1
ok, why = A.judge([{"name": "video.mp4", "size": 792_000_000, "state": "starter"}])
if ok:
    print("FAIL: an asset that is not uploaded must be refused")
    bad += 1

if bad:
    sys.exit(1)
print("OK: orphans and empty builds are both refused, and a real asset passes")
