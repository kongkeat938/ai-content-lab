"""Filter graphs we actually use, built as strings so they can be tested.

Learned 2026-12-09 (docs/EFFECTS.md): the effects that matter for us are the
quiet ones -- slow motion in the frame, a soft glow, fine grain, a vignette --
because sleep content must stay calm while still visibly moving. Each builder
returns a filter string; nothing here touches ffmpeg, so a test can check the
graph without a render.
"""
from __future__ import annotations


def ken_burns(w: int, h: int, fps: int, seconds: float, zoom: float = 1.12) -> str:
    """Slow push in. A still that never moves reads as a frozen video."""
    frames = max(1, int(round(fps * seconds)))
    step = (zoom - 1.0) / frames
    return (f"zoompan=z='min(zoom+{step:.6f},{zoom})':x='iw/2-(iw/zoom/2)':"
            f"y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={fps}")


def glow(sigma: int = 24, mix: float = 0.35) -> str:
    """Soft bloom: blur a copy, blend it back. Gives depth without colour shift."""
    return (f"split=2[base][bl];[bl]gblur=sigma={sigma}:steps=3[soft];"
            f"[base][soft]blend=all_mode=screen:all_opacity={mix:.2f}")


def grain(amount: int = 6) -> str:
    """Luma-only film grain. Colour noise looks like a broken encoder."""
    return f"noise=c0s={amount}:c0f=t+u:c1s=0:c2s=0"


def vignette(angle: float = 0.55) -> str:
    return f"vignette=angle={angle:.3f}:mode=forward"


def warm_grade() -> str:
    """Gentle warm lift for a bedtime read; stays inside bt709 range."""
    return "curves=preset=increase_contrast,eq=saturation=1.04:gamma=1.02"


def fade_in(seconds: float = 1.0) -> str:
    return f"fade=t=in:st=0:d={seconds:.2f}"


def chain(*filters: str) -> str:
    """Join simple filters with commas; complex graphs already carry their own labels."""
    return ",".join(f for f in filters if f)


def is_complex(graph: str) -> bool:
    return "[" in graph or ";" in graph
