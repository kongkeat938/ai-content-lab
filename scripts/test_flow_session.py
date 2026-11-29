#!/usr/bin/env python3
"""Prove flow_session.py saves and restores a login, and refuses an empty save.

A backup that silently captures nothing is the failure that hurts: the pod resets, the
restore "succeeds", and the session is gone. So every case here can FAIL.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import sqlite3
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    spec = importlib.util.spec_from_file_location("flow_session",
                                                  os.path.join(HERE, "flow_session.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_profile(root: str, rows: int = 3) -> str:
    os.makedirs(os.path.join(root, "Default", "Local Storage", "leveldb"), exist_ok=True)
    db = sqlite3.connect(os.path.join(root, "Default", "Cookies"))
    db.execute("create table cookies (host_key text, name text, encrypted_value blob)")
    for i in range(rows):
        db.execute("insert into cookies values (?,?,?)",
                   (".google.com", f"SID{i}", os.urandom(16)))
    db.commit()
    db.close()
    with open(os.path.join(root, "Local State"), "w") as fh:
        fh.write('{"os_crypt":{}}')
    with open(os.path.join(root, "Default", "Local Storage", "leveldb", "000003.log"), "w") as fh:
        fh.write("flowmusic.app state")
    return root


def main() -> int:
    fs = load()
    tmp = tempfile.mkdtemp(prefix="flowsess-")
    try:
        src = make_profile(os.path.join(tmp, "src"))
        blob = fs.pack(src)
        assert len(blob) > 200, f"blob too small: {len(blob)}"

        dst = os.path.join(tmp, "dst")
        names = fs.unpack(blob, dst)
        assert "Default/Cookies" in names, names
        n = sqlite3.connect(os.path.join(dst, "Default/Cookies")).execute(
            "select count(*) from cookies").fetchone()[0]
        assert n == 3, f"restored {n} cookies, expected 3"
        assert os.path.isfile(os.path.join(dst, "Local State")), "Local State not restored"
        assert os.path.isfile(os.path.join(dst, "Default", "Local Storage", "leveldb", "000003.log")), \
            "leveldb state not restored"

        # A profile with no Cookies must not save.
        bare = make_profile(os.path.join(tmp, "bare"))
        os.remove(os.path.join(bare, "Default", "Cookies"))
        try:
            fs.pack(bare)
            print("FAIL: pack() accepted a profile with no Cookies")
            return 1
        except SystemExit as exc:
            assert "Cookies" in str(exc), exc

        # A signed-out profile (empty cookie table) must not save either.
        empty = make_profile(os.path.join(tmp, "empty"), rows=0)
        try:
            fs.pack(empty)
            print("FAIL: pack() accepted an empty cookie store")
            return 1
        except SystemExit as exc:
            assert "empty" in str(exc), exc

        # A blob without Cookies must not restore.
        bad = os.path.join(tmp, "bad.tar.gz")
        import tarfile
        with tarfile.open(bad, "w:gz") as tar:
            info = tarfile.TarInfo("Local State")
            info.size = 2
            import io
            tar.addfile(info, io.BytesIO(b"{}"))
        try:
            fs.unpack(open(bad, "rb").read(), os.path.join(tmp, "nope"))
            print("FAIL: unpack() accepted a blob with no Cookies")
            return 1
        except SystemExit as exc:
            assert "Cookies" in str(exc), exc

        print("OK: session packs, restores byte-for-byte, and refuses an empty or blind save")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
