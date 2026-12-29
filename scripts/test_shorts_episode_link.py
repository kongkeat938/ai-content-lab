#!/usr/bin/env python3
"""A Short must send its viewer to the episode it came from, not to the channel page.

Measured defect (2026-12-29): the ch4 tail carried no {long} at all -- only a playlist index -- and
the cutter fell back to the channel URL whenever --video-id was omitted. A viewer taps the Short,
lands on a shelf, and leaves; the tap that was supposed to earn watch-hours earns nothing. This
guard holds the three surfaces that can carry the link (description tail, pinned comment, cutter's
.desc.txt) and fails if any of them goes back to a channel page.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cut_short_from_episode as cut  # noqa: E402
import publish_shorts as ps  # noqa: E402

FAILS: list[str] = []
CHANNEL_PAGES = ("youtube.com/@", "youtube.com/channel/")


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("ok   " if ok else "FAIL ") + name + (f" -- {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def urls(text: str) -> list[str]:
    return [w for w in text.replace("\n", " ").split() if w.startswith("http")]


def test_every_channel_links_an_episode() -> None:
    for name, spec in ps.CHANNELS.items():
        tail = ps.tail_text(spec, privacy={})
        us = urls(tail)
        if not us:
            check(f"{name}: tail has a link", False, "no URL at all")
            continue
        first = us[0]
        check(f"{name}: first link is an episode (not a channel page)",
              "youtu.be/" in first and not any(c in first for c in CHANNEL_PAGES), first)
        yt = [u for u in us if "youtu.be/" in u]
        check(f"{name}: exactly one episode link", len(yt) == 1, str(yt))


def test_ch4_carries_the_episode_in_both_surfaces() -> None:
    """The regression guard: ch4's tail and pinned comment must both name the episode."""
    spec = ps.CHANNELS["kongkeat"]
    check("ch4: tail has {long}", "{long}" in spec.get("tail", ""), spec.get("tail", "")[:60])
    check("ch4: pin_cta has {long}", "{long}" in spec.get("pin_cta", ""), spec.get("pin_cta", "")[:60])
    tail = ps.tail_text(spec, privacy={})
    pin = ps.fill_links(spec["pin_cta"], spec)
    check("ch4: tail resolves to a youtu.be link", "https://youtu.be/" in tail, tail[:80])
    check("ch4: pinned comment resolves to a youtu.be link", "https://youtu.be/" in pin, pin[:80])


def test_the_short_owns_its_episode() -> None:
    spec = ps.CHANNELS["kongkeat"]
    rec = {"long_video_id": "abc123XYZ99", "long_duration_sec": 1014.6}
    tail = ps.tail_text(spec, privacy={}, record=rec)
    pin = ps.fill_links(spec["pin_cta"], spec, rec)
    check("a Short cut from an episode links that episode", "https://youtu.be/abc123XYZ99" in tail, tail[:80])
    check("the pinned comment links the same episode", "https://youtu.be/abc123XYZ99" in pin, pin[:80])
    # Only a tail that prints {minutes} can prove the length is taken from the episode: dharma's
    # does, ch4's does not, so asserting it on ch4 would be a check that cannot fail.
    dharma = ps.CHANNELS["dharma"]
    d_tail = ps.tail_text(dharma, privacy={}, record=rec)
    check("the episode's own length is used (1014.6 s -> 20 min), not the 120 fallback",
          "20 นาที" in d_tail, d_tail.split("\n")[2] if len(d_tail.split("\n")) > 2 else d_tail[:80])
    # A Short with no source falls back to the newest live episode -- still an episode.
    newest = ps.tail_text(spec, privacy={})
    check("a Short with no source still links an episode",
          "https://youtu.be/" in newest and "abc123XYZ99" not in newest, newest[:80])


def test_cutter_refuses_a_channel_page() -> None:
    real = cut.resolve_video_id("ramakien_04")
    check("the cutter finds a published episode id in the ledger", len(real) >= 6, real)
    check("the cutter does not invent an id for an unpublished key",
          cut.resolve_video_id("ramakien_99") == "", cut.resolve_video_id("ramakien_99"))
    desc = cut.description_for({"text": "ก. ข."}, f"https://youtu.be/{real}")
    check("the cut description carries the episode link", f"https://youtu.be/{real}" in desc, desc)
    check("the cut description never carries a channel page",
          not any(c in desc for c in CHANNEL_PAGES), desc)


def test_mutation_guard_bites() -> None:
    """Force the record path off: ch4 must then resolve to the newest live episode instead."""
    spec = ps.CHANNELS["kongkeat"]
    original = ps.episode_url
    try:
        ps.episode_url = lambda record: None
        tail = ps.tail_text(spec, privacy={}, record={"long_video_id": "abc123XYZ99"})
    finally:
        ps.episode_url = original
    ok = "abc123XYZ99" not in tail and "https://youtu.be/" in tail
    check("mutating episode_url away is visible in the tail (the guard bites)", ok, tail[:80])


if __name__ == "__main__":
    test_every_channel_links_an_episode()
    test_ch4_carries_the_episode_in_both_surfaces()
    test_the_short_owns_its_episode()
    test_cutter_refuses_a_channel_page()
    test_mutation_guard_bites()
    print(f"\n{'FAILED: ' + str(len(FAILS)) if FAILS else 'all checks passed'}")
    sys.exit(1 if FAILS else 0)
