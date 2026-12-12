#!/usr/bin/env python3
"""Thai line breaking, in one place.

Two renderers draw Thai captions (make_short for stills, make_reel for b-roll) and
they drifted: make_short learned to break between words in 2026-12-05, make_reel
kept breaking between characters, so a shipped Short read "อธิบายค / วามรู้สึก".
Anything that wraps Thai text imports from here.

    from thai_text import wrap
    lines = wrap(draw, text, font, max_width_px)
"""
from __future__ import annotations

from PIL import ImageDraw, ImageFont

MARK_BEFORE = set("่้๊๋์ํำ")
LEAD_VOWEL = set("เแโใไ")


def words(text: str) -> list[str]:
    """Thai words, so a line never breaks inside one.

    Measured 2026-12-05 on a real Short: a character wrap cut "วุ่นวาย" into
    "วุ่-/นวาย" and "ความสงบ" into "ค-/วามสงบ", and the reviewer refused the clip for
    unreadable text. pythainlp knows the words; if it is missing we fall back to
    characters but still refuse to split a mark from its consonant.
    """
    try:
        from pythainlp.tokenize import word_tokenize
        return [w for w in word_tokenize(text, keep_whitespace=False) if w.strip()]
    except Exception:  # noqa: BLE001 -- a missing dictionary must not stop a build
        return list(text)


def wrap(draw: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont,
         max_w: int) -> list[str]:
    lines, cur = [], ""

    def push(piece: str) -> None:
        nonlocal cur
        if cur:
            lines.append(cur)
        cur = piece

    for w in words(text):
        # A word wider than the whole box cannot be honoured by breaking between words,
        # so it is broken inside -- but never where a mark would leave its consonant.
        if not cur and len(w) > 1 and draw.textlength(w, font=f) > max_w:
            for ch in w:
                if (cur and draw.textlength(cur + ch, font=f) > max_w
                        and ch not in MARK_BEFORE and cur[-1:] not in LEAD_VOWEL):
                    push(ch)
                else:
                    cur += ch
            continue
        trial = cur + w
        if draw.textlength(trial, font=f) <= max_w or not cur:
            cur = trial
            continue
        # the fallback hands us single characters: a mark belongs to the letter before
        # it and a leading vowel belongs to the letter after it, so neither may start a line
        if len(w) == 1 and (w in MARK_BEFORE or cur[-1:] in LEAD_VOWEL):
            cur = trial
            continue
        push(w)
    if cur:
        lines.append(cur)
    return lines
