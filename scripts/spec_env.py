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
