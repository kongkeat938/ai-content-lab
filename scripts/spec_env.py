#!/usr/bin/env python3
"""Print the CONTENT/TITLE/ENGINE lines a spec implies, for $GITHUB_ENV."""
import json
import os
import sys

spec = sys.argv[1]
data = json.load(open(spec, encoding="utf-8"))
print("CONTENT=" + os.path.dirname(spec))
print("TITLE=" + data["title"])
print("ENGINE=explainer")
# The build step chooses the spec path by looking at $SPEC, so the picker must set it:
# on 2026-12-15 a story picked by the schedule reached the 12-question builder and died
# on a glob for content/af_longform/ramakien_02/[0-9]*.txt.
print("SPEC=" + os.path.abspath(spec))
