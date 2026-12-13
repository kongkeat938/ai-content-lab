#!/usr/bin/env python3
"""A thumbnail that is already live must leave the queue.

The manifest is a queue, not a history. Before 2026-12-13 it kept every cover it
had ever set, so health.py reported 13 "queued" covers when 12 were already ours
and foreman.py kept dispatching the setter for nothing.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import set_thumbnails as st  # noqa: E402

man = {"thumbnails": {"a": "a.jpg", "b": "b.jpg"}}
removed = st.prune_done(man, ["a", "missing"])
assert removed == 1, removed
assert man["thumbnails"] == {"b": "b.jpg"}, man
assert st.prune_done(man, ["a"]) == 0
print("OK: only entries that are now live leave the queue")
