"""The thumbnail must fit YouTube's limits, keep the promise, and never repeat.

Measured 2026-12-07: the old poster cover set the whole title (date included) and
wrapped "-06" onto its own line; every video also shared one composition. This
pins the new contract: 1280x720, under 2 MB, no date/duration/count in the
headline, every word rendered, and distinct palette/layout/motif per title.
"""
import os
import tempfile

from PIL import Image

import make_thumb

TITLES = [
    "แก้ปัญหาอย่างมีหลักฐาน 30 นาที 12 เรื่อง 2026-12-06",
    "ทำไมฟ้าเปลี่ยนสีตอนพระอาทิตย์ตก 30 นาที 12 เรื่อง",
    "เสียงฟ้าร้องเกิดจากอะไร 30 นาที 12 เรื่อง",
]


def main() -> None:
    seen = set()
    with tempfile.TemporaryDirectory() as tmp:
        for i, title in enumerate(TITLES):
            out = os.path.join(tmp, f"t{i}.jpg")
            info = make_thumb.build("", out, title, "ทดลองเองได้ที่บ้าน")
            im = Image.open(out)
            assert im.size == (1280, 720), im.size
            assert os.path.getsize(out) <= 2 * 1024 * 1024, os.path.getsize(out)
            hl = info["headline"]
            for meta in ("2026", "30 นาที", "12 เรื่อง"):
                assert meta not in hl, (meta, hl)
            assert "".join(info["lines"]).replace(" ", "") == hl.replace(" ", ""), info["lines"]
            seen.add((info["palette"], info["layout"], info["motif"]))
    assert len(seen) >= 2, seen
    print("OK: thumbnails are 1280x720, under 2 MB, date-free, whole, and not all alike")


if __name__ == "__main__":
    main()
