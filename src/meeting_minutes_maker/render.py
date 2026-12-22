"""Markdown, HTML and JSON output, plus reading previous minutes for the review section."""

from __future__ import annotations

import html
import json
import re
from dataclasses import asdict
from pathlib import Path

from .extract import ActionItem, Minutes


def load_previous(path: str | Path) -> list[ActionItem]:
    """Accepts our own JSON output or a markdown file with '- [ ] Owner: task (due ...)' lines.
    Items that are ticked are finished and left out."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix == ".json":
        data = json.loads(text)
        return [ActionItem(**{k: a.get(k, "") for k in ("owner", "task", "due")}) for a in data.get("actions", [])]
    items = []
    for m in re.finditer(r"^\s*[-*]\s*\[ \]\s*(?:\*\*)?([^:*]+?)(?:\*\*)?:(?:\*\*)?\s*(.+?)(?:\s*\(due ([\d-]+)\))?(?: - carried over)?\s*$", text, re.M):
        item = ActionItem(m.group(1).strip(), m.group(2).strip(), m.group(3) or "")
        if not any((i.owner, i.task) == (item.owner, item.task) for i in items):
            items.append(item)
    return items


def _status(prev: ActionItem, transcript_text: str) -> str:
    # mark done if someone said the task (or its key words) is done / finished / sent
    words = [w for w in re.findall(r"[a-z]{4,}", prev.task.lower())][:4]
    for sent in re.split(r"(?<=[.?!])\s+", transcript_text):
        s = sent.lower()
        if re.search(r"\b(done|finished|completed|sent|submitted|shared|fixed|merged|ho gaya)\b", s) and sum(w in s for w in words) >= 2:
            return "done"
    return "carried over"


def markdown(m: Minutes, previous: list[ActionItem] | None = None, transcript_text: str = "") -> str:
    out = [f"# {m.title}", "", f"**Date:** {m.date}  ", f"**Attendees:** {', '.join(m.attendees) or '-'}", ""]
    if m.summary:
        out += ["## Summary", ""] + [f"- {s}" for s in m.summary] + [""]
    if previous is not None:
        out += ["## Review of previous action items", ""]
        if not previous:
            out.append("_No previous action items._")
        for a in previous:
            st = _status(a, transcript_text)
            out.append(f"- [{'x' if st == 'done' else ' '}] **{a.owner}:** {a.task}" + (f" (due {a.due})" if a.due else "") + f" - {st}")
        out.append("")
    out += ["## Discussion", ""]
    for t in m.topics:
        out.append(f"### {t['title']}")
        out += [f"- {s}" for s in t["summary"]] or ["- (short discussion)"]
        out.append("")
    out += ["## Decisions", ""] + ([f"- {d}" for d in m.decisions] or ["_None recorded._"]) + [""]
    out += ["## New action items", ""]
    if m.actions:
        out += ["| Owner | Task | Due |", "|---|---|---|"]
        out += [f"| {a.owner} | {a.task.replace('|', '/')} | {a.due or '-'} |" for a in m.actions]
        out += [""] + [f"- [ ] **{a.owner}:** {a.task}" + (f" (due {a.due})" if a.due else "") for a in m.actions]
    else:
        out.append("_None recorded._")
    out += ["", "## Open questions", ""] + ([f"- {q}" for q in m.questions] or ["_None._"])
    return "\n".join(out) + "\n"


def to_html(md: str, title: str) -> str:
    """Tiny markdown subset to HTML, enough for our own output."""
    body, in_list, in_table = [], False, False
    inline = lambda s: re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", re.sub(r"^_(.+)_$", r"<em>\1</em>", html.escape(s)))
    for line in md.splitlines():
        if in_list and not line.startswith("- "):
            body.append("</ul>"); in_list = False
        if in_table and not line.startswith("|"):
            body.append("</table>"); in_table = False
        if line.startswith("### "):
            body.append(f"<h3>{inline(line[4:])}</h3>")
        elif line.startswith("## "):
            body.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.startswith("# "):
            body.append(f"<h1>{inline(line[2:])}</h1>")
        elif line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-"):
                continue
            if not in_table:
                body.append("<table>"); in_table = True
                body.append("<tr>" + "".join(f"<th>{inline(c)}</th>" for c in cells) + "</tr>")
            else:
                body.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in cells) + "</tr>")
        elif line.startswith("- "):
            if not in_list:
                body.append("<ul>"); in_list = True
            item = line[2:]
            item = item.replace("[x] ", "&#9745; ", 1) if item.startswith("[x] ") else item.replace("[ ] ", "&#9744; ", 1)
            body.append(f"<li>{inline(item) if '&#97' not in item else item[:8] + inline(item[8:])}</li>")
        elif line.strip():
            body.append(f"<p>{inline(line)}</p>")
    if in_list:
        body.append("</ul>")
    if in_table:
        body.append("</table>")
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title><style>"
            "body{font-family:system-ui,sans-serif;max-width:820px;margin:32px auto;padding:0 16px;line-height:1.5;color:#1f2937}"
            "h1{border-bottom:2px solid #1f2937;padding-bottom:6px}h2{margin-top:28px;color:#0f766e}"
            "table{border-collapse:collapse;width:100%}td,th{border:1px solid #d1d5db;padding:6px 8px;text-align:left}"
            "th{background:#f3f4f6}@media print{body{margin:0}}</style></head><body>" + "\n".join(body) + "</body></html>")


def to_json(m: Minutes) -> str:
    return json.dumps(asdict(m), indent=2, ensure_ascii=False)
