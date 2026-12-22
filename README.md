# meeting-minutes-maker

![tests](https://github.com/mirmueezakhtar/meeting-minutes-maker/actions/workflows/tests.yml/badge.svg)

Turns a meeting transcript (`.txt`, Zoom/Teams `.vtt`, or `.srt`) into minutes: attendees, topics, decisions, action items with an owner and a due date, and open questions. It runs offline with simple rules, no API key needed. A local LLM can optionally write the summary.

Good minutes follow a fixed format: first a review of last time's action items, then the new ones. Writing that from memory can take longer than the meeting, so this tool does it from the transcript.

## Example

```
$ meeting-minutes-maker examples/standup.vtt -d 2026-12-21 -t "Team standup"
...
## Decisions

- We agreed to freeze features on Thursday for the release

## New action items

| Owner | Task | Due |
|---|---|---|
| Bilal | Review the payment PR and update the API docs | 2026-12-21 |
| Sara | Reset the staging password today | 2026-12-21 |
| Hira | Finish the CSV export | 2026-12-23 |

- [ ] **Bilal:** Review the payment PR and update the API docs (due 2026-12-21)
- [ ] **Sara:** Reset the staging password today (due 2026-12-21)
- [ ] **Hira:** Finish the CSV export (due 2026-12-23)

## Open questions

- Do we need a code review from security?
- Not sure, I need to check with Ali.
```

Note how "Hira: Sara, can you reset the staging password today?" becomes an action for Sara, not Hira, and "by Wednesday" becomes a real date.

## Install

```bash
pip install git+https://github.com/mirmueezakhtar/meeting-minutes-maker
```

## Usage

```bash
meeting-minutes-maker transcript.vtt -d 2026-12-21 -t "FYP meeting 7"
meeting-minutes-maker transcript.txt --previous minutes-6.md -o minutes-7.md
meeting-minutes-maker transcript.srt -f html -o minutes.html     # print to PDF from the browser
meeting-minutes-maker transcript.txt -f json                       # for your own scripts
meeting-minutes-maker transcript.txt --llm-url http://localhost:11434/v1 --llm-model llama3.2
```

| Option | Meaning |
|---|---|
| `-d, --date` | meeting date, used to turn "by Friday" into a date (default today) |
| `-t, --title` | heading of the minutes |
| `--attendees "Omar, Sana"` | people who are there but do not speak |
| `-f md\|html\|json` | output format |
| `-o FILE` | write to a file |
| `--previous FILE` | last minutes (`.md` from this tool or `.json`); adds the review section and marks items as done when someone says so in this meeting. Open items are carried over from week to week |
| `--llm-url`, `--llm-model` | OpenAI-compatible endpoint (Ollama, LM Studio, llama.cpp) for the summary only |
| `--evaluate FOLDER` | score extraction against labelled samples |

### Transcript formats

- `.txt`: `Name: what they said`, one speaker turn per line, optional `[00:01:05]` timestamps. Lines without a name continue the previous turn.
- `.vtt`: WebVTT with `<v Name>` voice tags (Teams, Zoom) or `Name:` prefixes. Captions split mid-sentence are merged.
- `.srt`: subtitles with `Name:` prefixes.

## How it works

Every sentence is checked against a few groups of patterns:

- **Decisions**: "we decided", "we agreed", "let's go with", "approved", "decision:", plus a couple of Roman Urdu cues ("tay hua", "final hai").
- **Action items**: "I'll ...", "I will ...", "let me ..." (owner = speaker); "can you ... ?" (owner = the person named in the sentence, or whoever speaks next); "Omar will ..." (owner = Omar); "Action: Mueez to ..." lines.
- **Due dates**: today, tomorrow, by Friday, next week, end of week, 24th December, Jan 5, in two days, all relative to `--date`.
- **Open questions**: "not sure", "need to check", "open question", "TBD", and "should we / do we ...?" questions.
- **Topics**: "first item is", "moving on to", "next topic is", "agenda item 2:".

The summary picks the sentences with the most frequent content words (a plain extractive method). With `--llm-url` the model writes the summary instead, but decisions and actions always come from the rules, so you can trace every item back to a sentence.

## Evaluation

`examples/` has three written transcripts (an FYP meeting, a standup, a client call) with expected action items and decision counts. An action item only counts as correct when both the owner and the due date match.

```
$ meeting-minutes-maker --evaluate examples
client-call.srt              actions 2/2 found, 0 extra; decisions 1/1
fyp-meeting.txt              actions 4/4 found, 0 extra; decisions 2/2
standup.vtt                  actions 3/3 found, 0 extra; decisions 1/1

action items (owner + due date must match): precision 1.00, recall 1.00
decisions (count based):                    precision 1.00, recall 1.00
```

Be careful with these numbers: the rules were written while looking at these samples, so this shows they work on this style of speech, not how well they generalise. On real transcripts with crosstalk and filler expect misses. Adding your own labelled transcripts to a folder and running `--evaluate` on them is the honest test.

## Compared to other tools

- **Teams / Zoom / Otter AI summaries** are better at fuzzy summaries but need a paid plan, send audio to a cloud, and do not produce the "previous items / new items" format.
- **Asking ChatGPT** works, but each answer has a different layout and it sometimes invents owners or dates. Here every action item comes from a real sentence.

## Limitations

- English with a little Roman Urdu; Urdu script is not handled
- Needs speaker names in the transcript to assign owners. For people who never speak, use `--attendees`
- A decision or a task that is said in an unusual way is missed. Read the minutes once before you send them
- Pronouns ("he will do it") are not resolved

## Development

```bash
pip install -e ".[dev]"
pytest
```

## License

MIT
