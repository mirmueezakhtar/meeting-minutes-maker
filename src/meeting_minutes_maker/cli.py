from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import __version__
from .extract import extract
from .llm import llm_summary
from .render import load_previous, markdown, to_html, to_json
from .transcript import load


def evaluate(folder: Path) -> int:
    """Each sample has <name>.txt|vtt|srt and <name>.expected.json with expected actions and decisions."""
    tp_a = fp_a = fn_a = tp_d = fp_d = fn_d = 0
    for exp_file in sorted(folder.glob("*.expected.json")):
        stem = exp_file.name[:-len(".expected.json")]
        src = next(p for p in folder.iterdir() if p.stem == stem and p.suffix in (".txt", ".vtt", ".srt"))
        exp = json.loads(exp_file.read_text(encoding="utf-8"))
        m = extract(load(src), date.fromisoformat(exp["date"]))
        got_a = {(a.owner, a.due) for a in m.actions}
        want_a = {(a["owner"], a.get("due", "")) for a in exp["actions"]}
        got_d, want_d = len(m.decisions), exp["decisions"]
        tp_a += len(got_a & want_a); fp_a += len(got_a - want_a); fn_a += len(want_a - got_a)
        tp_d += min(got_d, want_d); fp_d += max(0, got_d - want_d); fn_d += max(0, want_d - got_d)
        print(f"{src.name:28} actions {len(got_a & want_a)}/{len(want_a)} found, {len(got_a - want_a)} extra; "
              f"decisions {got_d}/{want_d}")
    pr = lambda tp, fp, fn: (tp / (tp + fp) if tp + fp else 0, tp / (tp + fn) if tp + fn else 0)
    pa, ra = pr(tp_a, fp_a, fn_a)
    pd, rd = pr(tp_d, fp_d, fn_d)
    print(f"\naction items (owner + due date must match): precision {pa:.2f}, recall {ra:.2f}")
    print(f"decisions (count based):                    precision {pd:.2f}, recall {rd:.2f}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="meeting-minutes-maker", description="Turn a meeting transcript into minutes.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("transcript", nargs="?", help=".txt, .vtt or .srt file")
    p.add_argument("-t", "--title", default="Meeting minutes")
    p.add_argument("-d", "--date", help="meeting date YYYY-MM-DD (used for due dates like 'by Friday'); default today")
    p.add_argument("-f", "--format", choices=["md", "html", "json"], default="md")
    p.add_argument("-o", "--output")
    p.add_argument("--attendees", default="", help="names of people who are there but do not speak, with commas")
    p.add_argument("--previous", help="last meeting's minutes (.md or .json) to review its action items")
    p.add_argument("--llm-url", help="OpenAI-compatible endpoint for a better summary, e.g. http://localhost:11434/v1")
    p.add_argument("--llm-model", default="llama3.2")
    p.add_argument("--evaluate", metavar="FOLDER", help="score extraction on labelled samples")
    args = p.parse_args(argv)

    if args.evaluate:
        return evaluate(Path(args.evaluate))
    if not args.transcript:
        p.error("transcript is required")
    path = Path(args.transcript)
    if not path.exists():
        print(f"error: {path} not found", file=sys.stderr)
        return 2
    try:
        when = date.fromisoformat(args.date) if args.date else date.today()
    except ValueError:
        print("error: --date must look like 2026-12-21", file=sys.stderr)
        return 2
    try:
        utts = load(path)
        previous = load_previous(args.previous) if args.previous else None
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if not utts:
        print("error: no text found in the transcript", file=sys.stderr)
        return 2
    m = extract(utts, when, args.title, [n.strip() for n in args.attendees.split(",") if n.strip()])
    full_text = " ".join(u.text for u in utts)
    if args.llm_url:
        try:
            m.summary = llm_summary("\n".join(f"{u.speaker}: {u.text}" for u in utts), args.llm_url, args.llm_model) or m.summary
        except Exception as e:
            print(f"warning: LLM summary failed ({e}), using the built-in summary", file=sys.stderr)
    md = markdown(m, previous, full_text)
    out = {"md": md, "html": to_html(md, args.title), "json": to_json(m)}[args.format]
    if args.output:
        Path(args.output).write_text(out, encoding="utf-8")
        print(f"wrote {args.output}: {len(m.actions)} action items, {len(m.decisions)} decisions", file=sys.stderr)
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
