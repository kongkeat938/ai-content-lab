#!/usr/bin/env python3
"""The live manifest check must report exactly the ids the channel does not have."""
import sys

from verify_live_manifest import compare

fails = []
if compare(["a", "b"], {"a", "b"}) != []:
    fails.append("a full set must pass")
if compare(["a", "b"], {"a"}) != ["b"]:
    fails.append("a missing id must be reported")
if compare([], set()) != []:
    fails.append("an empty manifest must pass")
if compare(["a", "a"], {"a"}) != []:
    fails.append("duplicates must not be reported as missing")

if fails:
    for f in fails:
        print("FAIL:", f)
    sys.exit(1)
print("OK: the live manifest check reports exactly the ids the channel lacks")
