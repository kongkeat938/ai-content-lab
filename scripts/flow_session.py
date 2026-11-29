#!/usr/bin/env python3
"""Keep the Google browser session across pod resets, so Flow Music and Gemini stay
signed in and the rails can run for hours without K touching a phone.

The CDP browser keeps its profile in /tmp (`--user-data-dir=/tmp/chrome-profile2`), and
/tmp dies with the pod -- which is why every reset used to mean a fresh login. The
session-critical files are ~250 KB, so they fit in the same durable KV vault that holds
`ak.github.token`; the profile itself is 233 MB and never leaves the pod.

    python3 scripts/flow_session.py save      # after a login (K, one tap)
    python3 scripts/flow_session.py restore   # in a fresh pod, before launching Chromium
    python3 scripts/flow_session.py status    # is flowmusic.app signed in right now?

The vault value is a credential: never print it, never commit it, never send it anywhere
but the vault (the repo is public).
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import sqlite3
import sys
import tarfile
import time
import urllib.request

AID = "94068e1c-c98c-4f3b-96f5-0df4a1e9a78a"
VAULT_KEY = "ak.google.browser"
PROFILE = os.environ.get("FLOW_PROFILE", "/tmp/chrome-profile2")
CDP = os.environ.get("FLOW_CDP", "http://127.0.0.1:9222")

# Relative to the profile root. Cookies and Local State carry the login; the leveldb
# stores carry the per-site state that makes Flow Music reopen where it was.
NEEDED = [
    "Default/Cookies",
    "Local State",
    "Default/Preferences",
    "Default/Local Storage/leveldb",
    "Default/Session Storage",
]
# Cookies is a live SQLite file; copying it while Chromium writes can capture a torn
# page, so it is snapshotted through the sqlite backup API instead.
SQLITE = {"Default/Cookies"}


def _vault(method: str, value: dict | None = None, key: str = VAULT_KEY) -> dict | None:
    token = os.environ.get("OPENHANDS_API_KEY") or os.environ.get("KONGKEAT_OH_KEY")
    if not token:
        raise SystemExit("no OPENHANDS_API_KEY / KONGKEAT_OH_KEY -- cannot reach the vault")
    url = f"https://app.all-hands.dev/api/automation/v1/kv/{key}?automation_id={AID}"
    body = json.dumps({"value": json.dumps(value)}).encode() if value is not None else None
    req = urllib.request.Request(url, data=body, method=method,
                                 headers={"Authorization": "Bearer " + token,
                                          "Content-Type": "application/json"})
    r = urllib.request.urlopen(req, timeout=60)
    raw = json.loads(r.read().decode()).get("value")
    if isinstance(raw, str):
        raw = json.loads(raw)
    if isinstance(raw, dict) and isinstance(raw.get("value"), str):
        raw = json.loads(raw["value"])
    return raw if isinstance(raw, dict) else None


def _snapshot_cookies(path: str) -> bytes:
    src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    mem = sqlite3.connect(":memory:")
    src.backup(mem)
    src.close()
    tmp = "/tmp/_flow_cookies_snapshot.db"
    if os.path.exists(tmp):
        os.remove(tmp)
    disk = sqlite3.connect(tmp)
    mem.backup(disk)
    mem.close()
    disk.close()
    with open(tmp, "rb") as fh:
        data = fh.read()
    os.remove(tmp)
    return data


def pack(profile: str = PROFILE) -> bytes:
    """Tar the session files. Refuses a profile with no usable Cookies -- an empty save
    would look like success and restore nothing."""
    cookies = os.path.join(profile, "Default/Cookies")
    if not os.path.isfile(cookies) or os.path.getsize(cookies) == 0:
        raise SystemExit(f"FAIL: {cookies} missing or empty -- nothing to save")
    rows = sqlite3.connect(f"file:{cookies}?mode=ro", uri=True).execute(
        "select count(*) from cookies").fetchone()[0]
    if rows == 0:
        raise SystemExit("FAIL: the cookie store is empty -- not signed in, nothing saved")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for rel in NEEDED:
            full = os.path.join(profile, rel)
            if not os.path.exists(full):
                continue
            if rel in SQLITE:
                data = _snapshot_cookies(full)
                info = tarfile.TarInfo(rel)
                info.size, info.mtime = len(data), int(time.time())
                tar.addfile(info, io.BytesIO(data))
            elif os.path.isdir(full):
                for base, _, files in os.walk(full):
                    for f in files:
                        p = os.path.join(base, f)
                        tar.add(p, arcname=os.path.relpath(p, profile))
            else:
                tar.add(full, arcname=rel)
    return buf.getvalue()


def unpack(blob: bytes, profile: str = PROFILE) -> list[str]:
    """Write the session back. Chromium must not be running, or it overwrites this."""
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        names = [m.name for m in tar.getmembers() if m.isfile()]
        if not any(n.endswith("Default/Cookies") for n in names):
            raise SystemExit("FAIL: the saved blob has no Cookies -- refusing a blind restore")
        os.makedirs(profile, exist_ok=True)
        tar.extractall(profile, filter="data")
    return names


def signed_in() -> bool | None:
    """None = no flowmusic tab on CDP (cannot tell)."""
    try:
        tabs = [t for t in json.load(urllib.request.urlopen(CDP + "/json/list", timeout=10))
                if t.get("type") == "page" and "flowmusic.app" in t.get("url", "")]
    except Exception:                                     # noqa: BLE001 - browser down
        return None
    if not tabs:
        return None
    from websocket import create_connection
    c = create_connection(tabs[0]["webSocketDebuggerUrl"], timeout=30)
    # A freshly restored profile renders blank on its first load and is fine on the
    # second (measured 2026-11-29), so an empty body is retried once, not trusted.
    expr = ("(()=>{const t=document.body.innerText;"
            "return {blank:t.trim().length===0,"
            "in:t.indexOf('Continue with Google')<0 && document.querySelectorAll('textarea').length>0};})()")
    for attempt in range(2):
        c.send(json.dumps({"id": attempt + 1, "method": "Runtime.evaluate",
                           "params": {"expression": expr, "returnByValue": True}}))
        while True:
            r = json.loads(c.recv())
            if r.get("id") == attempt + 1:
                got = r.get("result", {}).get("result", {}).get("value") or {}
                break
        if not got.get("blank"):
            c.close()
            return bool(got.get("in"))
        c.send(json.dumps({"id": 90 + attempt, "method": "Page.reload",
                           "params": {"ignoreCache": False}}))
        time.sleep(8)
    c.close()
    return False


CHUNK = 40_000   # the vault answers 413 above ~112 KB, so the session is split


def save() -> int:
    blob = pack()
    b64 = base64.b64encode(blob).decode()
    parts = [b64[i:i + CHUNK] for i in range(0, len(b64), CHUNK)]
    for i, part in enumerate(parts):
        _vault("PUT", {"part": part}, key=f"{VAULT_KEY}.{i}")
    _vault("PUT", {"parts": len(parts), "sha256": hashlib.sha256(blob).hexdigest(),
                   "saved": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "profile": PROFILE, "bytes": len(blob)})
    print(f"saved {len(blob)} bytes in {len(parts)} parts from {PROFILE} -> vault:{VAULT_KEY}")
    return 0


def restore() -> int:
    manifest = _vault("GET") or {}
    n = int(manifest.get("parts") or 0)
    if not n:
        print("FAIL: nothing saved in the vault yet")
        return 2
    b64 = "".join((_vault("GET", key=f"{VAULT_KEY}.{i}") or {}).get("part", "")
                  for i in range(n))
    blob = base64.b64decode(b64)
    if hashlib.sha256(blob).hexdigest() != manifest.get("sha256"):
        print("FAIL: restored bytes do not match the saved checksum -- refusing")
        return 3
    names = unpack(blob)
    print(f"restored {len(names)} files, {len(blob)} bytes (saved {manifest.get('saved')}) -> {PROFILE}")
    return 0


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "save":
        return save()
    if cmd == "restore":
        return restore()
    if cmd == "status":
        st = signed_in()
        print({True: "signed in", False: "NOT signed in", None: "no flowmusic tab on CDP"}[st])
        return 0 if st else 1
    print(__doc__)
    return 64


if __name__ == "__main__":
    sys.exit(main())
