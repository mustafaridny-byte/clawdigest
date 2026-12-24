#!/usr/bin/env python3
"""Render the ClawDigest demo as an animated GIF (and frames for MP4).

The builder's stdout shown in the "terminal" is captured live from a real
run of skill/scripts/clawdigest.py against sample-inbox/ — nothing in the
output is faked. The surrounding lines reproduce the OpenClaw agent
session (trigger -> shell tool -> read tool -> chat summary) exactly as
documented in skill/SKILL.md.

Usage: python3 demo/render_demo.py
Outputs: demo/clawdigest-demo.gif, demo/frames/*.png (for ffmpeg MP4)
"""

import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

W, H = 1080, 680
PAD = 18
LINE_H = 21
FONT_SIZE = 15
BG = (13, 17, 23)
FG = (230, 237, 243)
GREEN = (63, 185, 80)
CYAN = (88, 166, 255)
YELLOW = (210, 153, 34)
DIM = (139, 148, 158)


def capture_builder_output() -> list[str]:
    state = ROOT / "output" / "clawdigest-state.json"
    if state.exists():
        state.unlink()  # fresh state so the demo shows all items as new
    proc = subprocess.run(
        [sys.executable, "skill/scripts/clawdigest.py",
         "--inbox", "sample-inbox",
         "--out", "output/morning-digest.md",
         "--state", "output/clawdigest-state.json", "--floor", "70"],
        capture_output=True, text=True, check=True, cwd=ROOT,
    )
    return proc.stdout.rstrip("\n").splitlines()


def build_script(builder_out: list[str]) -> list[tuple[str, tuple, str]]:
    """Return (text, color, kind) lines. kind: 'cmd' types out, 'out' appears."""
    lines: list[tuple[str, tuple, str]] = []
    lines.append(("$ openclaw agent exec --cwd clawdigest \\", FG, "cmd"))
    lines.append(('    --message "Run the ClawDigest skill and send me the summary."', FG, "cmd"))
    lines.append(("", FG, "out"))
    lines.append(("» OpenClaw agent — skill 'clawdigest' loaded from skill/SKILL.md", CYAN, "out"))
    lines.append(("[tool] list_files: inbox/  → 10 recruiter emails", DIM, "out"))
    lines.append(("[tool] shell: python3 skill/scripts/clawdigest.py --inbox inbox "
                  "--out output/morning-digest.md --floor 70", DIM, "out"))
    for line in builder_out:
        color = YELLOW if "reply today" in line else FG
        lines.append((line, color, "out"))
    lines.append(("[tool] read: output/morning-digest.md", DIM, "out"))
    lines.append(("", FG, "out"))
    lines.append(("» Your morning digest is ready — 10 scanned, 5 to reply to today:", CYAN, "out"))
    lines.append(("   • Senior Cloud Engineer — Cascade Health Systems — $92/hr", FG, "out"))
    lines.append(("   • DevOps Engineer — Northbeam Financial — $85/hr", FG, "out"))
    lines.append(("   • Platform Engineer — BlueOrbit Retail — $79.33/hr equiv.", FG, "out"))
    lines.append(("   • Senior SRE — BlueOrbit Retail — $74/hr", FG, "out"))
    lines.append(("   • Kubernetes Platform Engineer — Cascade — rate not stated, ask first", FG, "out"))
    lines.append(("   ⚠ 2 below your $70/hr floor · 2 duplicate pitches skipped · 1 QA role skipped", YELLOW, "out"))
    return lines


def render_frames(lines):
    font = ImageFont.truetype(FONT_PATH, FONT_SIZE)
    frames: list[Image.Image] = []
    visible: list[tuple[str, tuple]] = []

    def snapshot(extra_ms=0):
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        # title bar
        d.rectangle([0, 0, W, 30], fill=(22, 27, 34))
        for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
            d.ellipse([14 + i * 20, 9, 26 + i * 20, 21], fill=c)
        d.text((80, 7), "clawdigest — OpenClaw workspace", font=font, fill=DIM)
        y = 30 + PAD
        for text, color in visible[-(H // LINE_H - 3):]:
            d.text((PAD, y), text, font=font, fill=color)
            y += LINE_H
        frames.append(img)
        return img

    for text, color, kind in lines:
        if kind == "cmd":
            # type the command out in chunks
            typed = ""
            for i in range(0, len(text), 6):
                typed = text[: i + 6]
                tmp = visible + [(typed + "▌", color)]
                img = Image.new("RGB", (W, H), BG)
                d = ImageDraw.Draw(img)
                d.rectangle([0, 0, W, 30], fill=(22, 27, 34))
                for j, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
                    d.ellipse([14 + j * 20, 9, 26 + j * 20, 21], fill=c)
                d.text((80, 7), "clawdigest — OpenClaw workspace", font=font, fill=DIM)
                y = 30 + PAD
                for t, col in tmp[-(H // LINE_H - 3):]:
                    d.text((PAD, y), t, font=font, fill=col)
                    y += LINE_H
                frames.append(img)
            visible.append((text, color))
            snapshot()
        else:
            visible.append((text, color))
            snapshot()
    # hold the final frame
    for _ in range(10):
        frames.append(frames[-1].copy())
    return frames


def main() -> int:
    builder_out = capture_builder_output()
    lines = build_script(builder_out)
    frames = render_frames(lines)

    frames_dir = ROOT / "demo" / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    for i, frame in enumerate(frames):
        frame.save(frames_dir / f"frame-{i:03d}.png")

    gif_path = ROOT / "demo" / "clawdigest-demo.gif"
    frames[0].save(
        gif_path, save_all=True, append_images=frames[1:],
        duration=140, loop=0, optimize=True,
    )
    print(f"frames: {len(frames)} -> {frames_dir}")
    print(f"gif: {gif_path} ({gif_path.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
