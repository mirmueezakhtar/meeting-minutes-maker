"""Rule-based extraction of decisions, action items, questions and topics.

The rules look at how people actually talk in meetings ("I'll send", "can you
check X by Friday", "let's go with", "moving on to"). They are made for
English, with a few Roman Urdu cues.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from .transcript import Utterance

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
# full names or the usual short forms, so "2 decisions" is not the 2nd of December
MONTH = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|"
         r"nov(?:ember)?|dec(?:ember)?)\b")
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
STOP = set("""a an the and or but if so of to in on at for with by from as is are was were be been it its this that these
those i you he she we they me him her us them my your our their do does did have has had will would can could should
just very really also then than there here what which who how when where why not no yes okay ok um uh like going
get got about into out up down over more some any all one two right well yeah think know want need let lets""".split())

SENT_SPLIT = re.compile(r"(?<=[.?!])\s+(?=[A-Z\"'])")

DECISION = re.compile(
    r"\b(we(?:'ve| have)? (?:decided|agreed)|(?:it's|it is) (?:decided|agreed)|let's go with|we(?:'ll| will) go with|"
    r"decision(?: is)?:|final(?:ly)?,? we|agreed(?: then)?[,.]|we are going with|we're going with|approved|"
    r"tay hua|final hai)", re.I)

ACTION_SELF = re.compile(r"\b(I'll|I will|I can|I'm going to|I am going to|let me|main kar (?:dunga|dungi|lunga))\s+(.+)", re.I)
ACTION_ASK = re.compile(r"\b(?:can|could|will) you\s+(?:please\s+)?(.+?)(?:\?|$)", re.I)
ACTION_NAMED = re.compile(r"\b([A-Z][a-z]+)(?:,)? (?:will|to|should|is going to|needs to|please)\s+(.+)")
ACTION_TAG = re.compile(r"^\s*(?:action(?: item)?|todo|AI)\s*[:\-]\s*(?:@?([A-Z][a-z]+)\s*(?:to|will|-|:)?\s*)?(.+)", re.I)
NOT_ACTION = re.compile(r"\b(think|guess|remember|hope|feel|believe|agree|mean|see|was|were|already|did|hear|join|be there|stay|not|never|only)\b", re.I)
NOT_DECIDED = re.compile(r"\b(?:not|n't|never|if|once|until|unless)\b(?:\W+\w+){0,3}\W+(?:decided|agreed|approved|go(?:ing)? with)\b", re.I)

NOT_NAMES = {"We", "I", "It", "Need", "Going", "Want", "Try", "Remember", "Everything", "Nothing", "There", "Users", "People", "This", "That", "They", "He", "She", "You", "The", "Then", "Today", "Everyone", "Someone", "Who"}
VAGUE = re.compile(r"^(?:do|handle|check|take|manage|try)\s+(?:that|it|this)\b\W*$", re.I)

QUESTION_OPEN = re.compile(r"\b(open question|not sure|need to check|tbd|to be decided|don't know yet|parking lot|pata nahi)\b", re.I)
TOPIC_CUE = re.compile(r"\b(?:next (?:item|topic|point) is|moving on to|let's (?:talk about|discuss|move to)|agenda item\s*\d*[:,]?|"
                       r"first (?:item|thing) is|next up is|now about)\s+(?:the\s+)?([^.?!,]+)", re.I)
ATTEND = re.compile(r"\b(?:present|attendees|joining us|joined by)\s*[:\-]?\s*([A-Z][a-z]+(?:\s*(?:,|and)\s*[A-Z][a-z]+)*)")


@dataclass
class ActionItem:
    owner: str
    task: str
    due: str = ""
    source: str = ""


@dataclass
class Minutes:
    title: str
    date: str
    attendees: list[str]
    topics: list[dict]
    decisions: list[str]
    actions: list[ActionItem]
    questions: list[str]
    summary: list[str] = field(default_factory=list)


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENT_SPLIT.split(text) if s.strip()]


def parse_due(text: str, meeting: date) -> str:
    t = text.lower()
    if re.search(r"\b(today|eod|end of (the )?day|aaj)\b", t):
        return meeting.isoformat()
    if re.search(r"\b(tomorrow|kal)\b", t):
        return (meeting + timedelta(days=1)).isoformat()
    if "next week" in t:
        return (meeting + timedelta(days=7 - meeting.weekday())).isoformat()
    if re.search(r"\b(end of (the )?week|this week)\b", t):
        return (meeting + timedelta(days=(4 - meeting.weekday()) % 7)).isoformat()
    m = re.search(r"\b(?:by|before|on|until|till)\s+(?:next\s+)?(" + "|".join(WEEKDAYS) + r")\b", t)
    if m:
        diff = (WEEKDAYS.index(m.group(1)) - meeting.weekday()) % 7 or 7
        if "next " + m.group(1) in t:
            diff += 7 if diff < 7 else 0
        return (meeting + timedelta(days=diff)).isoformat()
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + MONTH + r"|\b" + MONTH + r"\s+(\d{1,2})(?:st|nd|rd|th)?\b", t)
    if m:
        day = int(m.group(1) or m.group(4))
        mon = MONTHS.index((m.group(2) or m.group(3))[:3]) + 1
        year = meeting.year + (1 if mon < meeting.month else 0)
        try:
            return date(year, mon, day).isoformat()
        except ValueError:
            return ""
    m = re.search(r"\bin (\d+|two|three|four|five) days\b", t)
    if m:
        n = {"two": 2, "three": 3, "four": 4, "five": 5}.get(m.group(1)) or int(m.group(1))
        return (meeting + timedelta(days=n)).isoformat()
    return ""


def _clean_task(task: str) -> str:
    task = re.sub(r"\s+", " ", task).strip(" .,;")
    task = re.sub(r"^(?:please|also|just|then)\s+", "", task, flags=re.I)
    return task[:1].upper() + task[1:] if task else task


def _next_speaker(utts: list[Utterance], i: int) -> str:
    for u in utts[i + 1:i + 3]:
        if u.speaker != utts[i].speaker:
            return u.speaker
    return ""


def _addressee(sentence: str, names: list[str]) -> str:
    for n in names:
        if re.search(rf"\b{re.escape(n.split()[0])}\b", sentence):
            return n
    return ""


def _is_name(word: str, sentence: str, attendees: list[str], text: str) -> bool:
    """Known people always count. Other capitalized words count if they are written like this inside of a sentence,
    or if they 'will' do something and do not look like a thing (Testing will ..., The payments will ...)."""
    if any(word == n.split()[0] for n in attendees):
        return True
    if word in NOT_NAMES:
        return False
    does = re.search(rf"\b{word},? (?:will|needs to|is going to)\b", sentence)
    return re.search(rf"[a-z,] {word}\b", text) is not None or bool(does and not re.search(r"(?:ing|ion|ment|ity|s)$", word))


def extract(utts: list[Utterance], meeting: date, title: str = "Meeting", attendees: list[str] | None = None) -> Minutes:
    speakers = list(dict.fromkeys(u.speaker for u in utts if u.speaker and u.speaker != "Unknown"))
    attendees = list(dict.fromkeys(speakers + (attendees or [])))
    everything = " ".join(u.text for u in utts)
    decisions, actions, questions, topics = [], [], [], []
    current = {"title": "General", "points": []}
    for i, u in enumerate(utts):
        for s in sentences(u.text):
            m = ATTEND.search(s)
            if m:
                for n in re.split(r"\s*(?:,|and)\s*", m.group(1)):
                    if n and n not in attendees:
                        attendees.append(n)
            m = TOPIC_CUE.search(s)
            if m:
                if current["points"] or current["title"] != "General":
                    topics.append(current)
                current = {"title": _clean_task(m.group(1))[:60], "points": []}
            current["points"].append(f"{u.speaker}: {s}")

            if DECISION.search(s) and not NOT_DECIDED.search(s) and not s.endswith("?"):
                decisions.append(_clean_task(re.sub(r"^(?:ok(?:ay)?|so|right|alright)[,]?\s+", "", s, flags=re.I)))
            if QUESTION_OPEN.search(s) or (s.endswith("?") and re.search(r"\b(should we|do we|are we|who will|when will|how do we)\b", s, re.I)
                                           and not ACTION_ASK.search(s)):
                questions.append(s)

            item = None
            m = ACTION_TAG.match(s)
            if m:
                item = ActionItem(m.group(1) or u.speaker, _clean_task(m.group(2)))
            elif (m := ACTION_SELF.search(s)) and not NOT_ACTION.match(m.group(2)) and not s.endswith("?"):
                item = ActionItem(u.speaker, _clean_task(m.group(2)))
            elif m := ACTION_ASK.search(s):
                owner = _addressee(s, attendees) or _next_speaker(utts, i) or "Unassigned"
                item = ActionItem(owner, _clean_task(m.group(1)))
            elif (m := ACTION_NAMED.search(s)) and _is_name(m.group(1), s, attendees, everything) and not NOT_ACTION.match(m.group(2)):
                owner = next((n for n in attendees if n.split()[0] == m.group(1)), m.group(1))
                item = ActionItem(owner, _clean_task(m.group(2)))
            if item and len(item.task.split()) >= 2 and not VAGUE.match(item.task):
                item.due = parse_due(s, meeting)
                item.task = re.sub(r"\s+(?:by|before|until)\s+(?:the\s+)?(?:end of (?:the )?(?:day|week)|next week|tomorrow|today|eod|next \w+|\w+day|\d{1,2}(?:st|nd|rd|th)?\s+\w+|\w+ \d{1,2}(?:st|nd|rd|th)?)\b.*$", "", item.task, flags=re.I)
                item.source = s
                if not any(a.task.lower() == item.task.lower() for a in actions):
                    actions.append(item)
    if current["points"]:
        topics.append(current)
    for t in topics:
        t["summary"] = summarize([p.split(": ", 1)[1] for p in t["points"]], 2)
    return Minutes(title, meeting.isoformat(), attendees, topics, decisions, actions, questions,
                   summarize([s for u in utts for s in sentences(u.text)], 3))


def summarize(sents: list[str], k: int) -> list[str]:
    """Plain frequency summary: score sentences by the frequency of their content words."""
    words = lambda s: [w for w in re.findall(r"[a-z']+", s.lower()) if w not in STOP and len(w) > 2]
    freq = Counter(w for s in sents for w in words(s))
    if not freq:
        return []
    top = max(freq.values())
    scored = []
    for i, s in enumerate(sents):
        ws = words(s)
        if len(ws) < 4:
            continue
        scored.append((sum(freq[w] / top for w in ws) / (len(ws) ** 0.5), i, s))
    best = sorted(scored, reverse=True)[:k]
    return [s for _, _, s in sorted(best, key=lambda x: x[1])]
