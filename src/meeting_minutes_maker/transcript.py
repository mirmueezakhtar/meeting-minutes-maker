"""Reading .txt, .vtt and .srt transcripts into (speaker, text, seconds) utterances."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Utterance:
    speaker: str
    text: str
    start: float | None = None


TIME = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[.,](\d{1,3})|(\d{1,2}):(\d{2})[.,](\d{1,3})")
SPEAKER_LINE = re.compile(r"^\s*(?:\[?(\d{1,2}:\d{2}(?::\d{2})?)\]?\s*)?([A-Z][\w.'\- ]{0,30}?)\s*:\s+(.+)$")
VTT_VOICE = re.compile(r"<v(?:\.[\w.]+)?\s+([^>]+)>(.*?)(?:</v>|$)")


def _secs(m: re.Match) -> float:
    if m.group(1):
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    return int(m.group(5)) * 60 + int(m.group(6))


def _split_speaker(text: str) -> tuple[str, str]:
    m = VTT_VOICE.search(text)
    if m:
        return m.group(1).strip(), re.sub(r"<[^>]+>", "", m.group(2)).strip()
    m = re.match(r"^([A-Z][\w.'\- ]{0,30}?)\s*:\s+(.+)$", text)
    if m and len(m.group(1).split()) <= 3:
        return m.group(1).strip(), m.group(2).strip()
    return "", re.sub(r"<[^>]+>", "", text).strip()


def parse_cues(text: str) -> list[Utterance]:
    """VTT and SRT share the shape: optional id, a timing line, then text lines."""
    out: list[Utterance] = []
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    for block in blocks:
        lines = [l for l in block.strip().split("\n") if l.strip()]
        timing = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if timing is None:
            continue
        m = TIME.search(lines[timing])
        start = _secs(m) if m else None
        body = " ".join(lines[timing + 1:]).strip()
        if not body:
            continue
        speaker, said = _split_speaker(body)
        # captions often split one sentence over cues; merge same speaker
        if out and (speaker == out[-1].speaker or not speaker) and not re.search(r"[.?!]$", out[-1].text):
            out[-1].text += " " + said
        else:
            out.append(Utterance(speaker or (out[-1].speaker if out else "Unknown"), said, start))
    return out


def parse_txt(text: str) -> list[Utterance]:
    out: list[Utterance] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        m = SPEAKER_LINE.match(line)
        if m and len(m.group(2).split()) <= 3:
            start = None
            if m.group(1):
                parts = [int(x) for x in m.group(1).split(":")]
                start = parts[-1] + parts[-2] * 60 + (parts[-3] * 3600 if len(parts) == 3 else 0)
            out.append(Utterance(m.group(2).strip(), m.group(3).strip(), start))
        elif out:
            out[-1].text += " " + line.strip()
        else:
            out.append(Utterance("Unknown", line.strip()))
    return out


def load(path: str | Path) -> list[Utterance]:
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig")
    if p.suffix.lower() in (".vtt", ".srt") or text.lstrip().startswith("WEBVTT"):
        return parse_cues(text)
    return parse_txt(text)
