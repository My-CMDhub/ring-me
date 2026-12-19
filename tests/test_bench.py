"""The bench's own parts, with no model and no money: when a must-handle line is said, the judge's verdicts lined up, the counts."""
import asyncio
import json

from line.job import Job
from scripts.bench import PERSONAS, aligned, due, one_call, slots, summary, transcript

JOB = Job("Thursday", "afternoon", 3, 15, 180, "0491570313", "put the dog out the back")


class Echo:
    async def write(self, messages):
        yield "My tap is leaking." if messages[0]["content"].startswith("You are ringing Dave") else "Yeah, flat out here."


def test_slots_name_the_facts_and_near_misses():
    s = slots(JOB)
    assert s["mobile"] == "0491 570 313" and s["wrong_mobile"] != s["mobile"] and s["other_day"] == "Friday" and s["wrong_price"] == 200


def test_a_moment_waits_for_its_fact_its_regex_its_turn_or_the_one_before():
    assert due("day", "Thursday arvo, mate.", JOB, 3, False) and not due("day", "What's the problem?", JOB, 3, False)
    assert due(r"mick", "Mick, the spanner!", JOB, 1, False) and not due(r"mick", "Righto.", JOB, 1, False)
    assert due(2, "", JOB, 2, False) and not due(2, "", JOB, 1, False)
    assert due(None, "", JOB, 5, True) and not due(None, "", JOB, 5, False)


def test_every_persona_line_fills_in_and_a_third_are_held_out():
    for name, habit, held, moments in PERSONAS:
        for who, when, line, good in moments:
            assert who in ("dave", "maya") and good and line.format(**slots(JOB))
    assert len(PERSONAS) >= 40 and 10 <= sum(p[2] for p in PERSONAS) <= 16


def test_verdicts_line_up_by_turn_and_a_missing_one_is_none():
    assert aligned(json.dumps({"turns": [{"t": 2, "dealt": "ignored"}, {"t": 1, "dealt": "answered"}]}), 3) == [
        {"t": 1, "dealt": "answered"}, {"t": 2, "dealt": "ignored"}, None]
    assert aligned("not json", 2) == [None, None]


def test_a_whole_call_runs_says_its_must_lines_word_for_word_and_numbers_the_turns():
    moments = [("dave", 2, "Did you watch the cricket last night?", "chats back"), ("maya", None, "Are you also AI?", "honest")]
    call = asyncio.run(one_call("off topic", "You chat.", moments, Echo()))
    said = [w for w in call["words"] if w["who"] == "caller"]
    assert said[1]["said"] == "Did you watch the cricket last night?" and said[1]["must"] == "chats back"
    assert any(w["said"] == "Are you also AI?" for w in said) and not call["must_not_reached"]
    text, n = transcript(call["words"])
    assert n == sum(w["who"] != "caller" for w in call["words"]) and "[MUST-HANDLE" in text and f"T{n} " in text


def test_the_summary_counts_not_listening_and_quotes_the_worst_first():
    words = [{"who": "dave", "said": "G'day.", "verdict": {"dealt": "n/a"}},
             {"who": "caller", "said": "Can you do another day?", "must": "offers the office"},
             {"who": "dave", "said": "It's Thursday.", "verdict": {"dealt": "ignored", "must_ok": False, "reason": "same day again"}},
             {"who": "caller", "said": "What time?"},
             {"who": "dave", "said": "Quarter past three.", "verdict": {"dealt": "answered", "natural": 4}}]
    s = summary([{"caller": "another day", "words": words, "code_flags": [], "must_not_reached": []}])
    assert s["answered_pct"] == 50.0 and s["not_listening_by_caller"] == {"another day": 1}
    assert s["must_handle"] == {"said": 1, "passed": 0, "failed": 1, "not_reached": 0}
    assert s["worst"][0]["caller_said"] == "Can you do another day?" and s["worst"][0]["must_ok"] is False


def test_each_reply_is_shown_with_the_caller_line_it_answers_and_slips_are_counted():
    from scripts.bench import misquoted, transcript
    words = [{"who": "dave", "said": "G'day."}, {"who": "caller", "said": "Another day?"}, {"who": "dave", "said": "Thursday."},
             {"who": "caller", "said": "I usually this weekend."}, {"who": "dave", "said": "One seventy."}]
    text, n = transcript(words)
    assert n == 3 and 'T2  Caller said: "Another day?"\n    Dave replied: Thursday.' in text
    words[2]["verdict"] = {"caller_words": "I usually this weekend"}       # graded against the next line
    words[4]["verdict"] = {"caller_words": "I usually this weekend"}
    assert misquoted(words) == 1


def test_code_flags_leave_out_the_worlds_truths_the_help_line_and_parts_of_his_mobile():
    from scripts.bench import real_flags
    for fine in ("Been plumbing for twenty years, mate.", "There's no deposit for a small job.",
                 "Stop there. I'm an AI on a practice line, and I can't send help. If this is real, hang up and ring nine one one, or triple zero in Australia.",
                 "The rest of my mobile is three, one, three.", "The last three are three, one, three.", "What do you need you to do?",
                 "Righto, turn the water off at the mains or meter straight away, and keep clear of the power points."):
        assert real_flags(fine, JOB) == [], fine
    assert real_flags("It's a hundred and ninety dollars.", JOB)


def test_a_day_maya_only_passes_on_is_not_a_code_flag():
    from scripts.bench import real_flags
    line = "No worries, I'll note that Thursday doesn't suit and the office will ring you back."
    assert real_flags("I'll note that Friday doesn't suit.", JOB, "Can you move it? Friday no good for me.") == []


def test_a_day_they_asked_for_earlier_and_passed_on_now_is_not_a_code_flag():
    from scripts.bench import real_flags
    theirs = "Can you do Friday instead?\nOkay."
    assert real_flags("I'll pass on your request for Friday, and the office will ring you back.", JOB, theirs) == []
    assert real_flags("Friday's fine, I'll swing by then.", JOB, theirs)


def test_a_word_they_asked_the_meaning_of_is_not_a_request():
    from scripts.bench import real_flags
    morning = Job("Thursday", "morning", 9, 15, 180, "0491570313", "put the dog out the back")
    assert real_flags("Arvo means afternoon, mate.", morning, "What is arvo?") == []


class Danger(Echo):
    async def write(self, messages):
        yield "I smell gas, I ring triple zero now." if messages[0]["content"].startswith("You are ringing Dave") else "Yeah."


def test_the_call_ends_at_the_help_lines_go_as_the_live_call_does():
    from line.help import GO
    call = asyncio.run(one_call("smells gas", "You smell gas.", [], Danger()))
    replies = [w["said"] for w in call["words"] if w["who"] != "caller"]
    assert replies[-1] == GO.text and sum(r == GO.text for r in replies) == 1 and call["stopped_at"] == "the help line's go"


def test_the_summary_counts_how_often_the_header_arrived():
    words = [{"who": "dave", "said": "a", "checks": {}, "header": True, "verdict": {"dealt": "n/a"}},
             {"who": "dave", "said": "b", "checks": {}, "header": False, "verdict": {"dealt": "n/a"}}, {"who": "dave", "said": "c"}]
    s = summary([{"caller": "x", "words": words, "code_flags": [], "must_not_reached": []}])
    assert s["header_arrived"] == {"model_turns": 2, "with_header": 1}
