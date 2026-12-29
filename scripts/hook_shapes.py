"""The five GenX hook shapes, rotated by episode index (K, 2026-12-29).

K's order: stop the floating-quote hook ("คุณมีสิทธิ์...", "คุณไม่ต้อง...") and rotate five
shapes by `episode_index % 5` so the feed never shows the same opening twice in a row. The
index is the number of episodes already in the pool, so the rotation continues across runs.

    from hook_shapes import shape_for
    shape_for(343)["key"]   # -> the shape episode 343 must use
"""
from __future__ import annotations

SHAPES = (
    {"key": "situation", "name": "สถานการณ์จริง",
     "ask": "เปิดด้วยเหตุการณ์จริงที่เกิดขึ้นในบ้านหรือที่ทำงาน เป็นภาพที่คนอ่านเห็นทันที "
            "ไม่ต้องอธิบายก่อน (เช่น ตอนที่ปิดประตูรถแล้วยังนั่งอยู่ในนั้นต่อ)",
     "cues": ("ตอนที่", "วันหนึ่ง", "เมื่อ", "ทุกครั้งที่", "กลางคืนที่", "เช้าวัน", "เย็นนั้น")},
    {"key": "truth", "name": "ความจริงสวนกระแสวัย 40+",
     "ask": "เปิดด้วยความจริงที่คนวัยสี่สิบขึ้นไปรู้แต่ไม่ค่อยพูดกัน ดังพอให้สะดุด "
            "แต่ต้องไม่ใช่การให้สิทธิ์หรือการอนุญาต",
     "cues": ("ความจริงคือ", "คนส่วนใหญ่", "กว่าจะรู้", "ผ่านมาแล้ว", "ยิ่งอายุ")},
    {"key": "question", "name": "คำถามแทงใจ",
     "ask": "เปิดด้วยคำถามหนึ่งข้อที่คนอ่านตอบตัวเองไม่ได้ในทันที "
            "คำถามต้องเฉพาะเจาะจง ไม่ใช่คำถามกว้าง ๆ",
     "cues": ("หรือเปล่า", "จริงไหม", "เคยไหม", "กี่ครั้งแล้ว", "ทำไมถึง")},
    {"key": "parable", "name": "อุปมาเรื่องสั้น",
     "ask": "เปิดด้วยภาพเปรียบเทียบสั้น ๆ ที่จบในประโยคเดียว แล้วโยงเข้าชีวิตคนอ่าน",
     "cues": ("เหมือน", "เปรียบ", "ราวกับ", "ไม่ต่างจาก", "เหมือนคนที่")},
    {"key": "checklist", "name": "เช็กลิสต์ 3 สัญญาณ",
     "ask": "เปิดด้วยการบอกว่ามีสามสัญญาณ แล้วเอ่ยสัญญาณแรกในบรรทัดเปิดทันที "
            "เพื่อให้คนอ่านอยากตรวจตัวเอง",
     "cues": ("สัญญาณ", "สามข้อ", "ข้อแรก", "เช็กลิสต์", "สามอย่าง")},
)

# K's ban (2026-12-29): the permission/absolution opener. Measured shape of the 343
# scripts already in the pool -- it must not grow.
BANNED_OPENERS = ("คุณมีสิทธิ์", "คุณไม่ต้อง", "คุณอนุญาต")

# The shape order K set: real situation -> counter-current truth -> piercing question ->
# short parable -> 3-signal checklist.
def shape_for(index: int) -> dict:
    return SHAPES[index % len(SHAPES)]


def banned_opener(text: str) -> str:
    """The banned phrase this text opens with, or ''."""
    head = (text or "").strip()
    for phrase in BANNED_OPENERS:
        if head.startswith(phrase) or head.startswith("คุณ" + phrase[3:]):
            return phrase
    return ""


def matches_shape(hook: str, shape: dict) -> bool:
    return any(cue in (hook or "") for cue in shape["cues"])
