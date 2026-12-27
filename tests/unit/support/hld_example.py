"""What the HLD tests share: the agent's own hld skill, and a session walked through it.

The hld skill is the agent's real skill in src/agent/skills/hld, not a copy, so
that these tests check the skill that is shipped.
"""

import loader
from common.session import record as rec
from common.session.record import Record
from common.session.tools import CHANNEL_THREAD, Turn

SKILL = "hld"
SKILLS = {SKILL: loader.SKILLS[SKILL]}
SCHEMA = SKILLS[SKILL].schema
PROFILE = SCHEMA.artifacts
ANA, BEN = "Ana Souza", "Ben Okafor"
AGENT = "HLDie"
REPOSITORY = "ExampleOrg/shortener"
ORG = "ExampleOrg"
TODAY = "2026-12-26"


def turn_for(state, speaker=ANA, text="", message_id=None, kind=CHANNEL_THREAD):
    return Turn(state, speaker, SKILLS, kind, None, today=TODAY, agent_name=AGENT,
                message_id=message_id, message_text=text, org=ORG)


def load(state):
    return rec.load(state, SKILLS)


def next_message(state, speaker=ANA, text="", message_id=None):
    """Move to the next message the way main.py does, and return its Turn."""
    session = load(state)
    session.next_turn()
    session.add_person(speaker)
    session.note_turn(speaker, message_id)
    rec.save(state, session)
    return turn_for(state, speaker, text, message_id)


def started(state):
    """A session started by Ana for the shortener repository, with Ben present."""
    turn = turn_for(state, ANA, "Let's write an HLD for ExampleOrg/shortener", "m1")
    answer = turn.start_session(SKILL, "URL shortener", REPOSITORY)
    assert answer.startswith("Session started"), answer
    return turn


def record_with_entries():
    """A record in its first stage with one confirmed decision, one open finding and an input."""
    record = Record.start(SKILL, SCHEMA, "URL shortener", ANA, TODAY, message_id="m1")
    record.bind_repository(REPOSITORY, ANA, "m1")
    record.next_turn()
    record.add_person(BEN)
    record.note_turn(BEN, "m2")
    record.add_entry("intro", "input", "Links are too long to share.", BEN, "m2")
    record.add_entry("intro", "decision", "Build a shortener service.", BEN, "m2")
    record.add_entry("intro", "finding", "Most links are shared in chat.", BEN, "m2")
    record.next_turn()
    record.note_turn(ANA, "m3")
    record.confirm_entry("E2", [ANA, BEN], AGENT)
    return record


def finished_record():
    """A record finished with a later-turn confirmation, its first revision frozen."""
    from common.session import render

    record = record_with_entries()
    record.request_change("finish")
    record.next_turn()
    record.note_turn(BEN, "m4")
    assert record.resolve_change(True) == "finish"
    record.freeze_revision(render.artifact_files(record, AGENT))
    return record


def example_state():
    import example
    return example.FakeState()
