import json
from datetime import date
from pathlib import Path

from meeting_minutes_maker import extract, load, parse_cues, parse_due, parse_txt
from meeting_minutes_maker.cli import main
from meeting_minutes_maker.render import load_previous, markdown, to_html

EX = Path(__file__).parent.parent / "examples"
MON = date(2026, 12, 21)  # a Monday


def test_parse_txt_speakers_and_continuations():
    u = parse_txt("Ali: hello there\nstill talking\n[00:01:05] Sara: hi")
    assert [x.speaker for x in u] == ["Ali", "Sara"]
    assert u[0].text == "hello there still talking" and u[1].start == 65


def test_parse_vtt_voice_tags_and_merge():
    u = load(EX / "standup.vtt")
    assert u[1].speaker == "Bilal" and u[1].text.endswith("update the API docs.")
    assert len({x.speaker for x in u}) == 3


def test_parse_srt_with_name_prefix():
    u = parse_cues("1\n00:00:01,000 --> 00:00:02,000\nOmar: Hi all.\n\n2\n00:00:03,000 --> 00:00:04,000\nZara: Hello.\n")
    assert [(x.speaker, x.start) for x in u] == [("Omar", 1), ("Zara", 3)]


def test_due_dates():
    assert parse_due("by Friday", MON) == "2026-12-25"
    assert parse_due("send it tomorrow", MON) == "2026-12-22"
    assert parse_due("before 24th December", MON) == "2026-12-24"
    assert parse_due("by Jan 5", MON) == "2027-01-05"
    assert parse_due("next week", MON) == "2026-12-28"
    assert parse_due("in two days", MON) == "2026-12-23"
    assert parse_due("whenever", MON) == ""


def test_actions_owners_and_dates():
    m = extract(load(EX / "fyp-meeting.txt"), MON)
    got = {(a.owner, a.due) for a in m.actions}
    assert ("Hamza", "2026-12-24") in got and ("Ayesha", "2026-12-25") in got
    assert not any(a.task.lower() == "do that" for a in m.actions)


def test_decisions_and_questions():
    m = extract(load(EX / "fyp-meeting.txt"), MON)
    assert len(m.decisions) == 2
    assert any("cost tracking" in q for q in m.questions)


def test_attendees_include_mentioned_people():
    m = extract(load(EX / "fyp-meeting.txt"), MON)
    assert {"Usman", "Mueez", "Ayesha", "Hamza"} <= set(m.attendees)


def test_topics_split_on_cues():
    m = extract(load(EX / "fyp-meeting.txt"), MON)
    titles = [t["title"] for t in m.topics]
    assert "Alert feature" in titles
    assert any("problem statement" in t.lower() for t in titles)


def test_previous_review_marks_done(tmp_path):
    prev = tmp_path / "prev.md"
    prev.write_text("- [ ] **Mueez:** Finish the regex layer (due 2026-12-15)\n- [ ] **Hamza:** Book the lab\n")
    items = load_previous(prev)
    assert [i.owner for i in items] == ["Mueez", "Hamza"]
    m = extract(load(EX / "fyp-meeting.txt"), MON)
    md = markdown(m, items, " ".join(u.text for u in load(EX / "fyp-meeting.txt")))
    assert "- [x] **Mueez:** Finish the regex layer (due 2026-12-15) - done" in md
    assert "Book the lab - carried over" in md


def test_html_output_is_escaped():
    html = to_html("# A <b>\n- [ ] **X:** y", "t")
    assert "&lt;b&gt;" in html and "<strong>X:</strong>" in html


def test_cli_json_and_eval(tmp_path, capsys):
    out = tmp_path / "m.json"
    assert main([str(EX / "client-call.srt"), "-d", "2026-12-21", "-f", "json", "-o", str(out)]) == 0
    data = json.loads(out.read_text())
    assert {a["owner"] for a in data["actions"]} == {"Omar", "Zainab"}
    assert main(["--evaluate", str(EX)]) == 0
    assert "precision" in capsys.readouterr().out


def test_cli_errors(tmp_path):
    assert main([str(tmp_path / "missing.txt")]) == 2
    f = tmp_path / "a.txt"
    f.write_text("Ali: hi")
    assert main([str(f), "-d", "21-12-2026"]) == 2


def run_text(text, **kw):
    from meeting_minutes_maker.transcript import parse_txt
    return extract(parse_txt(text), date(2026, 12, 21), **kw)


def test_numbers_before_other_words_are_no_dates():
    from meeting_minutes_maker.extract import parse_due
    d = date(2026, 12, 21)
    assert parse_due("I will write 2 decisions down", d) == ""
    assert parse_due("I will check 5 markets", d) == ""
    assert parse_due("send it by 5th of January", d) == "2027-01-05"
    assert parse_due("send it by Sept 3", d) == "2027-09-03"


def test_what_is_not_an_action_or_decision():
    m = run_text("Ali: Need to finish the report soon.\nSara: Testing will start after lunch.\nAli: I can hear you now fine.\n"
                 "Sara: We have not agreed on the color yet.\nAli: Is the budget approved?\nSara: Once it is approved we start.")
    assert m.actions == [] and m.decisions == []


def test_people_who_do_not_speak():
    text = "Ali: Abbas will write the test plan by Friday."
    assert run_text(text).actions == []
    a = run_text(text, attendees=["Abbas"]).actions
    assert [(x.owner, x.due) for x in a] == [("Abbas", "2026-12-25")]
    assert run_text("Ali: I talked with Abbas about it.\n" + text).actions[0].owner == "Abbas"
    assert run_text("Ali: Omar will write it down today.").actions[0].owner == "Omar"


def test_previous_minutes_can_be_used_again_and_again(tmp_path):
    from meeting_minutes_maker.render import load_previous, markdown
    from meeting_minutes_maker.extract import ActionItem
    m = run_text("Ali: I will send the draft_v2_final file by Friday.")
    p = tmp_path / "m.md"
    p.write_text(markdown(m, [ActionItem("Sara", "Fix the login page", "2026-12-20"), ActionItem("Bilal", "Update server settings")],
                          "The server settings are finished, I will update nothing."), encoding="utf-8")
    items = load_previous(p)
    assert [(i.owner, i.task, i.due) for i in items] == [("Sara", "Fix the login page", "2026-12-20"), ("Ali", "Send the draft_v2_final file", "2026-12-25")]


def test_html_keeps_file_names():
    from meeting_minutes_maker.render import to_html
    assert "my_file_name" in to_html("- my_file_name\n_None._\n", "t") and "<em>None.</em>" in to_html("_None._\n", "t")
