"""Unit tests for the tools the model calls."""

import asyncio
import logging

import pytest

import example
from common.session import record as rec
from common.session import tools
from common.session.tools import Turn

ANA, BEN = "Ana Souza", "Ben Okafor"


def turn_for(state, speaker=ANA, kind=tools.DIRECT_MESSAGE, ends=None):
    return Turn(state, speaker, example.SKILLS, kind, ends, today="2026-11-22", agent_name="Dee")


def load(state):
    return rec.load(state, example.SKILLS)


def next_message(state, speaker=ANA, **kwargs):
    """Move to the next message the way main.py does, and return its Turn."""
    session = load(state)
    session.next_turn()
    session.add_person(speaker)
    rec.save(state, session)
    return turn_for(state, speaker, **kwargs)


@pytest.fixture
def turn(state):
    t = turn_for(state)
    t.start_session(example.SKILL, "Login service")
    return t


@pytest.fixture
def reviewed(turn):
    """A session with a part and a finding, in the findings stage."""
    turn.complete_stage()
    turn.add_item("part", {"name": "API"})
    turn.complete_stage()
    turn.add_item("finding", {"part": "P1", "text": "No rate limit"})
    return turn


def call(tool, **arguments):
    """Call a tool made from session.yaml the way the framework does, and return its words."""
    async def run():
        return [event async for event in tool.stream({"toolUseId": "t1", "input": arguments}, {})]
    result = asyncio.run(run())[-1].tool_result
    assert result["toolUseId"] == "t1" and result["status"] == "success"
    return result["content"][0]["text"]


# --- which tools are offered -----------------------------------------------------


def test_without_a_session_only_starting_and_reading_are_offered():
    assert tools.tools_for(None) == ("start_session", "list_repository_files", "read_repository_file")


def test_each_stage_offers_its_own_recording_tools(turn, state):
    offered = set(tools.tools_for(load(state)))
    assert {"add_scope_item", "update_scope_item"} <= offered and "add_part" not in offered
    assert set(tools.SESSION_TOOLS) | set(tools.REPOSITORY_TOOLS) <= offered
    assert "start_session" not in offered

    turn.complete_stage()
    offered = set(tools.tools_for(load(state)))
    assert {"add_part", "update_part"} <= offered and "add_scope_item" not in offered


def test_a_stage_that_only_fills_offers_the_update_tool_alone(reviewed, state):
    reviewed.complete_stage()
    offered = set(tools.tools_for(load(state)))
    assert "update_finding" in offered and "add_finding" not in offered


def test_after_the_end_every_entry_can_still_be_changed_and_a_new_session_started(turn, state):
    turn.request_change("finish")
    next_message(state).resolve_change(True)
    offered = set(tools.tools_for(load(state)))
    assert {"start_session", "write_document", "remove_item", "add_open_question"} <= offered
    assert {"add_scope_item", "update_part", "add_finding", "update_fix"} <= offered
    assert not {"complete_stage", "give_hint", "add_note", "request_change"} & offered


def test_the_tools_put_in_place_are_exactly_those_offered(turn, state):
    static = tools.make_tools(turn, extra={"list_repository_files": lambda repository: ""})
    assert set(static) == set(tools.STATIC_TOOLS) | {"list_repository_files"}

    none = tools.current_tools(turn_for(example.FakeState()), static, None)
    assert set(none) == {"start_session", "list_repository_files"}  # only what exists is offered

    current = tools.current_tools(turn, static, load(state))
    assert {"add_scope_item", "update_scope_item", "complete_stage"} <= set(current)
    assert "add_part" not in current and "start_session" not in current


# --- starting ------------------------------------------------------------------------


def test_starting_gives_the_opening_from_the_skill(state):
    said = turn_for(state).start_session(example.SKILL, "Login service")
    assert said.startswith('Session started on "Login service".')
    assert "the 6 stages: scope, parts, findings, rating, plan, report" in said
    assert "you will not name findings" in said  # the skill's own point
    assert "Then name the scope stage" in said
    assert "stay quiet" not in said and "stops being answered" not in said
    assert load(state)["participants"] == [ANA]


def test_in_a_thread_the_opening_covers_quiet_guests_and_the_end(state):
    said = turn_for(state, kind=tools.CHANNEL_THREAD, ends="2026-11-29 10:00").start_session(
        example.SKILL, "Login service")
    assert "you may stay quiet" in said and "full members" in said
    assert "stops being answered at 2026-11-29 10:00 (UTC)" in said


def test_the_only_skill_is_used_when_none_or_a_wrong_one_is_named(state):
    assert turn_for(state).start_session("", "Login service").startswith("Session started")
    assert load(state)["skill"] == example.SKILL


def test_with_several_skills_one_must_be_named(state):
    skills = {"one": example.SKILLS[example.SKILL], "two": example.SKILLS[example.SKILL]}
    said = Turn(state, ANA, skills, today="2026-11-22").start_session("three", "Login service")
    assert said == "Not done. Say which skill the session uses. One of: one, two."
    assert state.get(rec.KEY_SESSION) is None


def test_a_session_in_progress_is_not_replaced(turn, state):
    said = turn.start_session(example.SKILL, "Another system")
    assert said.startswith('Not done. A session on "Login service" is in progress')
    assert load(state)["subject"] == "Login service"


def test_an_ended_session_is_replaced_only_after_a_warning_on_an_earlier_message(turn, state):
    turn.request_change("abandon")
    ended = next_message(state)
    ended.resolve_change(True)
    assert "replaces it" in ended.start_session(example.SKILL, "Shop")
    assert "replaces it" in ended.start_session(example.SKILL, "Shop")  # same message: still a warning
    assert load(state)["subject"] == "Login service"

    assert next_message(state).start_session(example.SKILL, "Shop").startswith("Session started")
    assert load(state)["subject"] == "Shop" and load(state)["items"] == []


def test_starting_forgets_which_repository_files_were_read(state):
    rec.save_repositories(state, [{"name": "shop", "listed": True, "filesRead": ["README.md"]}])
    turn_for(state).start_session(example.SKILL, "Shop")
    assert rec.load_repositories(state)[0]["filesRead"] == []


# --- the tools made from session.yaml ----------------------------------------------------


def test_each_kind_has_an_add_and_an_update_tool_with_its_fields(turn):
    made = turn.entry_tools(example.SCHEMA)
    assert set(made) == {f"{verb}_{kind}" for verb in ("add", "update") for kind in example.SCHEMA.kinds}

    add = made["add_finding"].tool_spec
    assert add["name"] == "add_finding"
    assert add["description"] == "Record a finding a participant named. Never one of your own."
    schema = add["inputSchema"]["json"]
    assert schema["required"] == ["part", "text"]
    assert schema["properties"]["level"]["enum"] == ["high", "low"]
    assert schema["properties"]["level"]["description"] == "How serious the participants say it is."
    assert "identifier of a part, such as P1" in schema["properties"]["part"]["description"]

    update = made["update_fix"].tool_spec["inputSchema"]["json"]
    assert update["required"] == ["id"] and "such as FX1" in update["properties"]["id"]["description"]
    assert update["properties"]["findings"] == {
        "type": "array", "items": {"type": "string"},
        "description": "Addresses. The identifiers of each finding, such as F1.",
    }
    assert update["properties"]["agreed_by"]["type"] == "array"


def test_an_add_tool_records_and_asks_for_it_to_be_read_back(turn, state):
    made = turn.entry_tools(example.SCHEMA)
    said = call(made["add_scope_item"], kind="included", text="the API")
    assert said == ("Recorded as S1, a scope item: kind: Included; text: the API. "
                    "Say this back to the participants in one line, with the identifier.")
    assert load(state).item("S1")["values"]["text"] == "the API"
    assert turn.tool_calls == 2  # start_session, then this


def test_an_update_tool_changes_only_its_own_kind(reviewed, state):
    made = reviewed.entry_tools(example.SCHEMA)
    assert "F1, a finding: part: P1 (API); finding: No rate limit; level: High." in call(
        made["update_finding"], id="F1", level="high")
    assert call(made["update_part"], id="F1", name="x") == "Not done. F1 is a finding, not a part."
    assert load(state).item("F1")["values"]["level"] == "high"


def test_a_refused_call_answers_with_the_reason_and_changes_nothing(reviewed, state):
    made = reviewed.entry_tools(example.SCHEMA)
    assert call(made["add_finding"], part="P7", text="x") == "Not done. There is no entry P7."
    assert call(made["add_finding"], text="x") == "Not done. The part is missing."
    assert len(load(state)["items"]) == 2


def test_a_tool_without_a_session_says_so(state):
    assert turn_for(state).complete_stage() == "Not done. There is no session. Start one first."


def test_a_fault_is_answered_and_logged_by_its_type_alone(turn, monkeypatch, caplog):
    def broken(*args, **kwargs):
        raise RuntimeError("the flamingo detail")
    monkeypatch.setattr(rec.Record, "add_open_question", broken)
    with caplog.at_level(logging.ERROR, logger="agent"):
        assert turn.add_open_question("Who owns it?") == tools.SOMETHING_WENT_WRONG
    assert "RuntimeError" in caplog.text and "flamingo" not in caplog.text


# --- moving through the session ------------------------------------------------------------


def test_completing_a_stage_names_the_next(turn):
    assert turn.complete_stage() == (
        "The scope stage is complete. Now in the parts stage. Name it and ask its first question."
    )


def test_completing_a_stage_says_once_what_was_left_unfilled(reviewed):
    reviewed.complete_stage()
    said = reviewed.complete_stage()
    assert "Left unfilled: F1: level." in said and "supply nothing yourself" in said


def test_completing_the_stage_that_holds_findings_hands_them_over(turn, state):
    turn.complete_stage()
    session = load(state)
    session.add_finding("differs", "shop", "README.md", "There is a queue.", ["README.md"])
    rec.save(state, session)
    said = turn.complete_stage()
    assert "Report these repository findings now" in said
    assert "[differs] shop/README.md: There is a queue." in said


def test_completing_the_last_stage_asks_about_finishing(turn):
    for _ in range(5):
        turn.complete_stage()
    assert turn.complete_stage().endswith(
        "That was the last stage. Ask whether the participants want to finish.")


def test_going_to_a_stage_and_a_stage_that_does_not_exist(turn, state):
    assert turn.go_to_stage("findings") == "Now in the findings stage. Say so."
    assert turn.go_to_stage("nowhere").startswith("Not done. The stage must be one of: scope, parts")
    assert load(state)["stage"] == "findings"


def test_one_person_skips_at_once(turn, state):
    assert turn.request_change("skip_stage") == (
        "Skipped. Now in the parts stage. Name it and ask its first question.")
    assert load(state)["stages"]["scope"] == "skipped"


def test_a_group_s_skip_waits_for_the_next_message(turn, state):
    assert next_message(state, BEN).request_change("skip_stage").startswith("Pending.")
    assert load(state)["stage"] == "scope"
    assert next_message(state).resolve_change(True).startswith("Skipped. Now in the parts stage.")


def test_a_finish_is_refused_on_the_message_that_asked_and_done_on_the_next(turn, state):
    assert "about to be posted" in turn.request_change("finish")
    assert turn.resolve_change(True).startswith("Not done. It was only just announced.")
    assert turn.documents == []

    later = next_message(state)
    assert later.resolve_change(True).startswith("The session is finished.")
    assert [d["filename"] for d in later.documents] == [
        "review-login-service.md", "facilitator-notes-login-service.md"]
    assert later.documents[1]["markdown"].startswith("# Facilitator's notes: Login service")
    assert "Dee's own observations" in later.documents[1]["markdown"]


def test_an_objection_drops_the_finish(turn, state):
    turn.request_change("finish")
    later = next_message(state)
    assert later.resolve_change(False).startswith("Dropped.")
    assert later.documents == [] and load(state).in_progress


# --- the document ------------------------------------------------------------------------------


def test_the_document_part_way_comes_without_the_notes(reviewed):
    assert "as it stands" in reviewed.write_document()
    assert [d["filename"] for d in reviewed.documents] == ["review-login-service.md"]
    assert reviewed.documents[0]["title"] == "Review: Login service"
    assert "> Status: **In progress**." in reviewed.documents[0]["markdown"]
    assert "led by Dee, an AI agent" in reviewed.documents[0]["markdown"]


def test_asking_twice_attaches_each_document_once(reviewed):
    reviewed.write_document()
    reviewed.write_document()
    assert len(reviewed.documents) == 1


def test_after_the_end_the_document_comes_with_the_notes(turn, state):
    turn.request_change("abandon")
    next_message(state).resolve_change(True)
    later = next_message(state)
    assert "facilitator's notes are attached" in later.write_document()
    assert len(later.documents) == 2


# --- hints, notes, questions, removing --------------------------------------------------------------


def test_a_hint_is_recorded_before_it_is_given_and_a_second_is_refused(reviewed, state):
    assert reviewed.give_hint("who may call it", "P1").startswith("Noted as H1. Now give the hint")
    refused = reviewed.give_hint("something else", "P1")
    assert refused.startswith("Not done. A hint has already been given") and "add_note" in refused
    assert reviewed.hint_taken_up("H1") == "Noted."
    assert load(state)["hints"][0]["takenUp"] is True


def test_a_note_is_kept_and_not_to_be_mentioned(reviewed, state):
    assert reviewed.add_note("questioned_kept", "low seemed low", "F1") == "Noted. Do not mention it."
    assert load(state)["notes"][0]["about"] == "F1"


def test_an_open_question_is_read_back(turn):
    assert turn.add_open_question("Who owns it?").startswith(
        "Recorded as Q1, an open question: Who owns it?.")


def test_removing_says_so_and_refuses_what_is_named(reviewed, state):
    assert reviewed.remove_item("P1") == "Not done. It is named by F1. Change or remove those first."
    assert reviewed.remove_item("F1") == "Removed F1. Say so."
    assert [item["id"] for item in load(state)["items"]] == ["P1"]


# --- what an optional part of the agent may add -----------------------------------------------------


def test_a_finish_carries_what_an_optional_part_adds_and_an_abandon_does_not(turn, state):
    turn.request_change("finish")
    later = next_message(state)
    later.after_finish.append(lambda session: f"Then offer the extra for {session['subject']}.")
    assert later.resolve_change(True).endswith(
        "Do not write them out. Then offer the extra for Login service.")

    other = example.FakeState()
    t = turn_for(other)
    t.start_session(example.SKILL, "Shop")
    t.request_change("abandon")
    later = next_message(other)
    later.after_finish.append(lambda session: "Then offer the extra.")
    assert "extra" not in later.resolve_change(True)


def test_tools_named_as_always_offered_are_offered_whatever_the_record(turn, state):
    static = tools.make_tools(turn, extra={"an_extra": lambda: ""})
    assert "an_extra" not in tools.current_tools(turn, static, load(state))
    assert "an_extra" in tools.current_tools(turn, static, load(state), always=("an_extra",))
    assert "an_extra" in tools.current_tools(turn, static, None, always=("an_extra",))


def test_a_finding_can_be_held_only_where_a_repository_can_be_read(turn):
    assert "hold_finding" not in tools.make_tools(turn)
    reading = {name: (lambda repository: "") for name in tools.READING_TOOLS}
    assert "hold_finding" in tools.make_tools(turn, extra=reading)


def test_a_finding_is_held_by_the_session_s_own_tool(turn, state):
    rec.save_repositories(state, [{"name": "shop", "listed": True, "filesRead": ["README.md"]}])
    assert turn.hold_finding("differs", "Shop", "README.md", "There is a queue.").startswith(
        "Held. DO NOT mention it yet: the participants have not finished the parts stage.")
    assert turn.hold_finding("differs", "other", "README.md", "x") == (
        "Not done. That repository has not been read.")
    assert "has not been read from shop" in turn.hold_finding("differs", "shop", "secrets.txt", "x")
    turn.complete_stage()
    turn.complete_stage()
    assert turn.hold_finding("not_mentioned", "shop", "README.md", "There is a cache.").startswith(
        "Recorded. State it now as a fact")


def test_an_agent_with_no_skills_is_not_offered_a_session_to_start(state):
    turn = Turn(state, ANA, {}, today="2026-11-22")
    static = tools.make_tools(turn, extra={name: (lambda repository: "") for name in tools.READING_TOOLS})
    assert set(tools.current_tools(turn, static, None)) == set(tools.READING_TOOLS)


# --- the hld skill's session in Slack (spec 002: contracts/slack-session.md) -------------

import hld_example as hx  # noqa: E402
from common.session import render  # noqa: E402


def test_an_hld_session_starts_for_the_repository_the_participant_named(state):
    hx.started(state)
    session = hx.load(state)
    assert session.hld["repository"]["fullName"] == hx.REPOSITORY
    assert session.hld["repository"]["messageId"] == "m1"


def test_with_no_repository_named_the_participant_is_asked_for_one(state):
    turn = hx.turn_for(state, hx.ANA, "Let's write an HLD", "m1")
    answer = turn.start_session(hx.SKILL, "URL shortener")
    assert answer.startswith("Not done.") and "which repository" in answer
    assert hx.load(state) is None


def test_a_repository_the_participant_did_not_name_is_not_bound(state):
    turn = hx.turn_for(state, hx.ANA, "Let's write an HLD for our shortener", "m1")
    answer = turn.start_session(hx.SKILL, "URL shortener", "ExampleOrg/link-service")
    assert answer.startswith("Not done.") and "named" in answer
    assert hx.load(state) is None


def test_a_bare_name_takes_the_organisation_and_without_one_the_owner_is_asked_for(state):
    turn = hx.turn_for(state, hx.ANA, "An HLD for shortener please", "m1")
    assert turn.start_session(hx.SKILL, "URL shortener", "shortener").startswith("Session started")
    assert hx.load(state).hld["repository"]["fullName"] == hx.REPOSITORY

    other = hx.turn_for(hx.example_state(), hx.ANA, "An HLD for shortener please", "m1")
    other.org = None
    answer = other.start_session(hx.SKILL, "URL shortener", "shortener")
    assert answer.startswith("Not done.") and "owner/name" in answer


def test_binding_reads_nothing_from_github(state, monkeypatch):
    import urllib.request

    def refuse(*args, **kwargs):
        raise AssertionError("no repository is read to bind it")
    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    hx.started(state)


def test_the_opening_names_the_stages_and_the_roles(state):
    turn = hx.turn_for(state, hx.ANA, "An HLD for ExampleOrg/shortener", "m1")
    answer = turn.start_session(hx.SKILL, "URL shortener", hx.REPOSITORY)
    for stage in hx.SCHEMA.stages:
        assert stage.title.lower() in answer
    assert "the participants do the work" in answer


def test_an_hld_session_offers_its_entry_tools_and_not_the_single_document_ones(state):
    hx.started(state)
    offered = set(tools.tools_for(hx.load(state)))
    assert {"add_entry", "update_entry", "confirm_entry", "reopen_entry"} <= offered
    assert "add_open_question" not in offered and "post_revised_hld" not in offered


def test_a_recorded_entry_is_read_back_and_a_confirmed_one_names_the_confirmers(state):
    hx.started(state)
    turn = hx.next_message(state, hx.BEN, "We decided: a shortener service", "m2")
    answer = turn.add_entry("intro", "decision", "Build a shortener service.")
    assert "E1" in answer and "open" in answer.lower()
    turn = hx.next_message(state, hx.ANA, "Yes, agreed", "m3")
    answer = turn.confirm_entry("E1", [hx.ANA, hx.BEN])
    assert "Confirmed by Ana Souza, Ben Okafor" in answer and "E1" in answer
    evidence = hx.load(state).entry("E1")["confirmations"]
    assert {(e["participant"], e["messageId"]) for e in evidence} == {(hx.ANA, "m3"), (hx.BEN, "m2")}


def test_confirmation_cannot_rest_on_silence_or_on_the_agent(state):
    hx.started(state)
    turn = hx.next_message(state, hx.BEN, "maybe a queue?", "m2")
    turn.add_entry("intro", "decision", "Use a queue.")
    load_state = hx.load(state)
    load_state.add_person("Cy Dlamini")
    rec.save(state, load_state)
    turn = hx.next_message(state, hx.BEN, "HLDie, you pick", "m3")
    assert turn.confirm_entry("E1", ["Cy Dlamini"]).startswith("Not done.")
    assert turn.confirm_entry("E1", [hx.AGENT]).startswith("Not done.")
    assert hx.load(state).entry("E1")["status"] == "open"


def test_a_draft_is_nine_files_without_the_notes_and_without_an_offer(state):
    hx.started(state)
    turn = hx.next_message(state, hx.BEN, "can we see a draft?", "m2")
    answer = turn.write_document()
    assert [d["filename"] for d in turn.documents] == list(hx.PROFILE.names)
    assert "do not offer to publish" in answer.lower() and "pull request" not in answer.lower()
    assert turn.delivery is None


def test_an_objection_to_finishing_posts_nothing(state):
    hx.started(state)
    turn = hx.next_message(state, hx.BEN, "let's finish", "m2")
    assert turn.request_change("finish").startswith("Pending")
    turn = hx.next_message(state, hx.ANA, "wait, not yet", "m3")
    assert turn.resolve_change(False).startswith("Dropped")
    assert turn.documents == [] and turn.delivery is None
    assert hx.load(state).in_progress


def test_a_finish_confirmed_on_a_later_turn_posts_nine_files_and_the_notes_apart(state):
    hx.started(state)
    turn = hx.next_message(state, hx.BEN, "let's finish", "m2")
    turn.request_change("finish")
    assert turn.resolve_change(True).startswith("Not done.")  # not on the same message
    turn = hx.next_message(state, hx.ANA, "fine by me", "m3")
    turn.resolve_change(True)
    names = [d["filename"] for d in turn.documents]
    assert names[:9] == list(hx.PROFILE.names)
    assert len(names) == 10 and names[9].startswith(render.NOTES_FILE_STEM)
    session = hx.load(state)
    revision = session.current_revision()
    assert [d["markdown"] for d in turn.documents[:9]] == [f["markdown"] for f in revision["files"]]
    assert turn.delivery == {
        "sessionId": session.hld["sessionId"], "revisionId": "r1", "setDigest": revision["setDigest"],
        "files": [{"filename": f["name"], "digest": f["digest"]} for f in revision["files"]],
    }


def test_sharing_again_gives_the_same_bytes(state):
    hx.started(state)
    turn = hx.next_message(state, hx.BEN, "finish", "m2")
    turn.request_change("finish")
    turn = hx.next_message(state, hx.ANA, "ok", "m3")
    turn.resolve_change(True)
    first = [(d["filename"], d["markdown"]) for d in turn.documents]
    delivery = turn.delivery
    later = hx.next_message(state, hx.BEN, "post the files again please", "m4")
    later.write_document()
    assert [(d["filename"], d["markdown"]) for d in later.documents] == first
    assert later.delivery == delivery


# --- a correction after the finish (spec 002: FR-008) -----------------------------------


def finished_hld(state):
    hx.started(state)
    t = hx.next_message(state, hx.BEN, "we decided on a service", "m2")
    t.add_entry("intro", "decision", "Build a shortener service.")
    t = hx.next_message(state, hx.ANA, "agreed", "m3")
    t.confirm_entry("E1", [hx.ANA, hx.BEN])
    t.request_change("finish")
    t = hx.next_message(state, hx.BEN, "ok", "m4")
    t.resolve_change(True)
    return t


def test_a_correction_after_the_finish_is_posted_as_a_new_revision_with_a_summary(state):
    finished_hld(state)
    session = hx.load(state)
    session.hld["pendingPublication"] = {"revisionId": "r1"}
    rec.save(state, session)
    t = hx.next_message(state, hx.ANA, "change E1: a library, not a service", "m5")
    answer = t.update_entry("E1", text="Build a shortener library.")
    assert "post_revised_hld" in answer
    session = hx.load(state)
    assert session.hld["pendingPublication"] is None and session.hld["pendingCorrection"]
    assert session.entry("E1")["status"] == "open"  # the changed conclusion needs confirming again

    assert t.write_document().startswith("Not done.")  # the old files are not posted as if current
    answer = t.post_revised_hld("E1 is now a library.")
    assert "r2" in answer and "E1 is now a library." in answer
    assert [d["filename"] for d in t.documents] == list(hx.PROFILE.names)
    revision = hx.load(state).current_revision()
    assert revision["id"] == "r2" and revision["changeSummary"] == "E1 is now a library."
    assert revision["producedOnTurn"] == hx.load(state)["turn"]
    assert "library" in t.documents[0]["markdown"] and "Open decision" in t.documents[0]["markdown"]
    assert t.delivery["revisionId"] == "r2"


def test_a_correction_that_changes_no_byte_posts_nothing_new(state):
    finished_hld(state)
    t = hx.next_message(state, hx.ANA, "move E1 and back", "m5")
    t.update_entry("E1", section="goals")
    t.update_entry("E1", section="intro")
    answer = t.post_revised_hld("Nothing really.")
    assert "nothing new was posted" in answer and t.documents == []
    assert hx.load(state).current_revision()["id"] == "r1"


def test_with_nothing_changed_there_is_nothing_to_revise(state):
    finished_hld(state)
    t = hx.next_message(state, hx.ANA, "repost", "m5")
    assert t.post_revised_hld("x").startswith("Not done.")
