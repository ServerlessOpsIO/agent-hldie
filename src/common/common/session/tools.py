"""The tools the model calls to change the session record.

One Turn is made for each request. Some tools are the same for every skill:
starting a session, moving between stages, hints, notes and the document. The
rest are made from the skill's session.yaml: for each kind of entry it names
there is an add_<kind> and an update_<kind> tool, whose arguments are the
kind's fields. Each tool reads the record from the agent's state, applies one
change through record.py, saves it, and answers with a short sentence the
model acts on.

The model is offered only the tools of the current stage. The rules are kept
here and in record.py, whatever the model was told. A refused call answers
with the reason and is not an error.

Nothing in this module logs what a tool was given or what it answered: both
hold what people said. A failure is logged by its type alone.
"""

import functools
import inspect
import logging
import re

from strands import tool
from strands.tools.tools import PythonAgentTool

from common.github.public import named_in
from common.session import record as rec
from common.session import render
from common.session import schema as sch
from common.session.record import Record, Refused
from common.session.summary import fields_line

logger = logging.getLogger("agent")

CHANNEL_THREAD = "channel_thread"
DIRECT_MESSAGE = "direct_message"

START = "start_session"
SESSION_TOOLS = (
    "complete_stage", "go_to_stage", "request_change", "resolve_change", "add_open_question",
    "give_hint", "hint_taken_up", "add_note", "write_document", "remove_item",
)
READING_TOOLS = ("list_repository_files", "read_repository_file")
REPOSITORY_TOOLS = READING_TOOLS + ("hold_finding",)
# What stays on offer once a session has ended, besides the tools for its entries.
AFTER_THE_END = ("add_open_question", "write_document", "remove_item")
# The tools of a skill with an artifacts profile, which records design entries
# against the sections of its templates in place of kinds of record.
ENTRY_TOOLS = ("add_entry", "update_entry", "confirm_entry", "reopen_entry")
REVISION_TOOL = "post_revised_hld"
HLD_TOOLS = ENTRY_TOOLS + (REVISION_TOOL,)
STATIC_TOOLS = (START,) + SESSION_TOOLS + HLD_TOOLS

# What the model is told to do with a repository file once it has read it.
AFTER_READING = (
    "This content will not be shown to you again: record what matters now, with hold_finding."
)

SOMETHING_WENT_WRONG = (
    "That could not be done because of a fault, not because of what was asked. "
    "Tell the participants it was not recorded and carry on."
)


_OWNER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
_REPOSITORY = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


def add_tool(kind_name):
    return f"add_{kind_name}"


def update_tool(kind_name):
    return f"update_{kind_name}"


def _entry_tools(kind_names):
    return tuple(name for kind in kind_names for name in (add_tool(kind), update_tool(kind)))


def tools_for(record):
    """Return the names of the tools the model is offered for the record as it stands."""
    if record is None:
        return (START,) + READING_TOOLS
    schema = record.schema
    if schema.artifacts is not None:
        if record.in_progress:
            return tuple(t for t in SESSION_TOOLS if t != "add_open_question") + REPOSITORY_TOOLS + ENTRY_TOOLS
        if record.finished:
            return ((START,) + REPOSITORY_TOOLS + ENTRY_TOOLS
                    + ("write_document", "remove_item", REVISION_TOOL))
        return (START,) + REPOSITORY_TOOLS + ("write_document",)
    if record.in_progress:
        stage = schema.stage(record["stage"])
        filled = tuple(update_tool(kind) for kind in stage.fills if kind not in stage.records)
        return SESSION_TOOLS + REPOSITORY_TOOLS + _entry_tools(stage.records) + filled
    return (START,) + REPOSITORY_TOOLS + _entry_tools(schema.kinds) + AFTER_THE_END


def _answers(method):
    """Make a tool method answer with a sentence whatever happens inside it."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        self.tool_calls += 1
        try:
            return method(self, *args, **kwargs)
        except Refused as refusal:
            return f"Not done. {refusal}"
        except Exception as error:  # A fault must not cost the reply, or reach a log with its text.
            logger.error("Tool %s failed: %s", method.__name__, type(error).__name__)
            return SOMETHING_WENT_WRONG
    return wrapper


def _changes(method):
    """Run a tool method against the session record and save what it did."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        session = rec.load(self.state, self.skills)
        if session is None:
            raise Refused("There is no session. Start one first.")
        answer = method(self, session, *args, **kwargs)
        rec.save(self.state, session)
        return answer
    signature = inspect.signature(method)
    wrapper.__signature__ = signature.replace(
        parameters=[p for name, p in signature.parameters.items() if name != "session"]
    )
    return wrapper


def _recorded(what):
    return f"Recorded as {what} Say this back to the participants in one line, with the identifier."


class Turn:
    """What one request needs to run the tools: the state, who is speaking, and what to attach.

    skills maps each skill's name to the loaded skill, which has the schema its
    sessions follow. agent_name is what the agent is called in the documents.
    """

    def __init__(self, state, speaker, skills, conversation_type=DIRECT_MESSAGE,
                 thread_ends_at=None, today=None, agent_name="The agent", message_id=None,
                 message_text=None, org=None):
        self.state = state
        self.speaker = speaker
        self.skills = skills
        self.conversation_type = conversation_type
        self.thread_ends_at = thread_ends_at
        self.today = today
        self.agent_name = agent_name
        self.documents = []
        self.tool_calls = 0
        # The message this request answers: its identifier, kept as evidence of who
        # confirmed what, and its words, in which a repository must be named to be bound.
        self.message_id = message_id
        self.message_text = message_text
        # The GitHub organisation of the deployment, which a bare repository name belongs to.
        self.org = org or None
        # For a frozen artifact set attached to this reply: what Slack's worker must
        # confirm it delivered whole. None for anything else.
        self.delivery = None
        # What an optional part of the agent adds (see main.EXTENSIONS). Each
        # function in after_finish is given the record when a session is
        # finished, and returns a sentence for the model that is added to the
        # tool's answer.
        self.after_finish = []

    # --- documents ------------------------------------------------------------

    def _attach(self, session, kind, markdown):
        name = render.filename(session, kind)
        self.documents = [d for d in self.documents if d["filename"] != name]
        self.documents.append({
            "filename": name, "title": render.title(session, kind), "markdown": markdown,
        })

    def _attach_files(self, session, files):
        """Attach an artifact set's files, in order, after anything attached before."""
        profile = session.schema.artifacts
        names = set(profile.names)
        self.documents = [d for d in self.documents if d["filename"] not in names]
        for name, markdown in files:
            self.documents.append({
                "filename": name, "title": render.artifact_title(session, profile.file(name)),
                "markdown": markdown,
            })

    def _attach_notes(self, session):
        self._attach(session, render.NOTES, render.facilitator_notes(session, self.agent_name))

    def _attach_revision(self, session, revision, notes):
        """Attach a frozen revision's exact bytes, and say what Slack must confirm it delivered."""
        self._attach_files(session, [(f["name"], f["markdown"]) for f in revision["files"]])
        if notes:
            self._attach_notes(session)
        self.delivery = {
            "sessionId": revision["sessionId"], "revisionId": revision["id"],
            "setDigest": revision["setDigest"],
            "files": [{"filename": f["name"], "digest": f["digest"]} for f in revision["files"]],
        }

    def _attach_documents(self, session, notes):
        repositories = rec.load_repositories(self.state)
        self._attach(session, render.DOCUMENT, render.written_document(
            session, repositories, self.today, self.agent_name))
        if notes:
            self._attach(session, render.NOTES, render.facilitator_notes(session, self.agent_name))

    # --- starting -------------------------------------------------------------

    def _skill(self, name):
        name = (name or "").strip()
        if name in self.skills:
            return name
        if len(self.skills) == 1:
            return next(iter(self.skills))
        raise Refused("Say which skill the session uses. One of: " + ", ".join(self.skills) + ".")

    def _repository(self, text):
        """Return owner/name for the repository a participant named in this message, or refuse."""
        text = (text or "").strip()
        text = re.sub(r"^(https?://)?(www\.)?github\.com/", "", text, flags=re.IGNORECASE).strip("/")
        if text.lower().endswith(".git"):
            text = text[:-4]
        if not text:
            raise Refused(
                "No repository was given. Ask which repository the HLD is for, and start when a "
                "participant names one."
            )
        owner, slash, name = text.rpartition("/")
        if not slash:
            if not self.org:
                raise Refused("Ask for the repository as owner/name, as GitHub spells it.")
            owner = self.org
        if (not _OWNER.match(owner) or not _REPOSITORY.match(name) or name in (".", "..")
                or "/" in owner):
            raise Refused("That is not a repository's name. Ask for it as owner/name, as GitHub spells it.")
        if self.message_text is not None and not named_in(name, [self.message_text], owner):
            raise Refused(
                f"No participant named {owner}/{name} in this message. Ask which repository the "
                "HLD is for, and start when a participant names it."
            )
        return f"{owner}/{name}"

    @_answers
    def start_session(self, skill: str, subject: str, repository: str = "") -> str:
        """Start a session with one of your skills. Use only when someone asks for one.

        Args:
            skill: The name of the skill the session uses, as given under AVAILABLE SKILLS.
            subject: The name of what the session is about, as the person gave it.
            repository: For a skill that writes for a repository, such as hld: the repository a participant named in this message, as they wrote it. Leave empty otherwise.
        """
        skill = self._skill(skill)
        schema = self.skills[skill].schema
        last = rec.load(self.state, self.skills)
        if last and last.in_progress:
            raise Refused(
                f"A session on \"{last['subject']}\" is in progress. Ask whether to continue it "
                "or abandon it."
            )
        if last and last["replaceWarnedOnTurn"] in (None, last["turn"]):
            last.data["replaceWarnedOnTurn"] = last["turn"]
            rec.save(self.state, last)
            raise Refused(
                f"The session on \"{last['subject']}\" has ended. Tell them that starting a new one "
                "replaces it: it can then no longer be changed or asked for, though any files "
                "already posted stay where they are. If they still want to, call start_session "
                "again on their next message."
            )

        bound = self._repository(repository) if schema.artifacts is not None else None
        session = Record.start(skill, schema, subject, self.speaker, self.today, self.message_id)
        if bound:
            session.bind_repository(bound, self.speaker, self.message_id)
        rec.save(self.state, session)
        repositories = rec.load_repositories(self.state)
        for repository in repositories:
            repository["filesRead"] = []
        rec.save_repositories(self.state, repositories)

        titles = [stage.title.lower() for stage in schema.stages]
        points = [
            f"the {len(titles)} stages: {', '.join(titles)}",
            "the participants do the work and you facilitate: you ask, explain and record",
            "you keep notes on what was missed, posted with the document when the session ends",
        ]
        points += list(schema.opening)
        if self.conversation_type == CHANNEL_THREAD:
            points += [
                "you may stay quiet when they talk among themselves, and a mention always gets a reply",
                "you see only what full members of the workspace write",
            ]
            if self.thread_ends_at:
                points.append(f"this thread stops being answered at {self.thread_ends_at} (UTC), "
                              "so the session must finish before then")
        return (
            f"Session started on \"{session['subject']}\". Give the opening now, briefly, "
            "covering: " + "; ".join(points) + f". Then name the {titles[0]} stage and ask "
            "its first question."
        )

    # --- moving through the session -------------------------------------------

    def _findings_text(self, findings):
        if not findings:
            return ""
        listed = " ".join(
            f"[{f['kind'].replace('_', ' ')}] {f['repository']}/{f['file']}: {f['fact']}"
            for f in findings
        )
        return (
            "Report these repository findings now, together, as facts, naming each file, and "
            "ask the participants which is right or whether it belongs in the record. Add "
            f"nothing to the record until they say so. {listed}"
        )

    def _entered(self, session, entered):
        if entered:
            return (f"Now in the {session.schema.stage_title(entered).lower()} stage. Name it "
                    "and ask its first question.")
        return "That was the last stage. Ask whether the participants want to finish."

    @_answers
    @_changes
    def complete_stage(self, session) -> str:
        """Mark the current stage complete and enter the next. Use when the participants have nothing more to add to it."""
        done = session.complete_stage()
        parts = [f"The {session.schema.stage_title(done['left']).lower()} stage is complete."]
        if done["lacking"]:
            listed = "; ".join(
                f"{identifier}: {', '.join(render.words(name) for name in missing)}"
                for identifier, missing in done["lacking"]
            )
            parts.append(
                f"Left unfilled: {listed}. Say once that these will show as empty in the "
                "document and that they can go back. This is not a hint; supply nothing yourself."
            )
        parts.append(self._findings_text(done["released"]))
        parts.append(self._entered(session, done["entered"]))
        return " ".join(part for part in parts if part)

    @_answers
    @_changes
    def go_to_stage(self, session, stage: str) -> str:
        """Go to another stage, earlier or later, without completing or skipping the current one.

        Args:
            stage: The name of the stage, as it appears in the session record.
        """
        session.go_to_stage(stage)
        return f"Now in the {session.schema.stage_title(stage).lower()} stage. Say so."

    def _skipped(self, session):
        if session.in_progress and session["stages"][session["stage"]] == "in_progress":
            entered = session["stage"]
        else:
            entered = None
        return " ".join(part for part in (
            "Skipped.", self._findings_text(session.released), self._entered(session, entered),
        ) if part)

    @_answers
    @_changes
    def request_change(self, session, action: str) -> str:
        """Record that a participant asked to skip the current stage, finish the session or abandon it.

        Args:
            action: One of skip_stage, finish, abandon.
        """
        if session.request_change(action) == "applied":
            return self._skipped(session)
        if action == "skip_stage":
            return (
                "Pending. Tell the participants the stage is about to be skipped. On the next "
                "message call resolve_change, confirmed true unless that message objects."
            )
        return (
            "Pending. Tell the participants that the document and your notes are about to "
            "be posted and that changes made afterwards will be marked. On the next message "
            "call resolve_change, confirmed true unless that message objects."
        )

    @_answers
    @_changes
    def resolve_change(self, session, confirmed: bool) -> str:
        """Confirm or drop the change that was announced. Use on the message after the announcement.

        Args:
            confirmed: True when the message does not object. False when it objects, asks to wait or questions it.
        """
        action = session.resolve_change(confirmed)
        if action is None:
            return "Dropped. Carry on with the session. If they ask again later, announce it afresh."
        if action == "skip_stage":
            return self._skipped(session)
        if session.hld is not None:
            return self._ended_with_files(session, action)
        self._attach_documents(session, notes=True)
        word = "finished" if action == "finish" else "abandoned"
        said = (
            f"The session is {word}. The document and the facilitator's notes are attached "
            "to this reply as files. Say so in a sentence or two. Do not write them out."
        )
        if action == "finish":
            said = " ".join([said] + [more(session) for more in self.after_finish])
        return said

    def _ended_with_files(self, session, action):
        """Post an artifact set at the end: frozen when finished, laid out as it stands when abandoned."""
        if action == "finish":
            revision = session.freeze_revision(render.artifact_files(session, self.agent_name))
            self._attach_revision(session, revision, notes=True)
            said = (
                f"The session is finished. The {len(revision['files'])} files of the HLD and, "
                "separately, the facilitator's notes are attached to this reply. Say so in a "
                "sentence or two. Do not write them out."
            )
            return " ".join([said] + [more(session) for more in self.after_finish])
        self._attach_files(session, render.artifact_files(session, self.agent_name))
        self._attach_notes(session)
        return ("The session is abandoned. The files as they stood and the facilitator's notes "
                "are attached. Say so in a sentence. Do not write them out.")

    def _write_files(self, session):
        if session.in_progress:
            self._attach_files(session, render.artifact_files(session, self.agent_name))
            return (f"A draft of the {len(session.schema.artifacts.files)} files is attached, with "
                    "missing, skipped and open items marked and without your notes. Say so. "
                    "Do not write them out, and do not offer to publish a draft.")
        if not session.finished:
            self._attach_files(session, render.artifact_files(session, self.agent_name))
            self._attach_notes(session)
            return "The files as they stood when the session was abandoned, and the notes, are attached. Say so."
        if session.hld["pendingCorrection"]:
            raise Refused(
                f"The HLD has changed since it was posted. Call {REVISION_TOOL} with a summary of "
                "what changed, which posts the revised files."
            )
        revision = session.current_revision()
        self._attach_revision(session, revision, notes=True)
        return (f"The finished files ({revision['id']}), unchanged, and the notes are attached "
                "again. Say so. Do not write them out.")

    @_answers
    @_changes
    def write_document(self, session) -> str:
        """Attach the written document to this reply as a file. Use when asked for the document."""
        if session.hld is not None:
            return self._write_files(session)
        self._attach_documents(session, notes=session.ended)
        if session.ended:
            return ("The document and the facilitator's notes are attached as files. "
                    "Say so. Do not write them out.")
        return ("The document as it stands is attached as a file, with unfinished stages "
                "marked. Say so. Do not write it out.")

    @_answers
    @_changes
    def add_open_question(self, session, text: str) -> str:
        """Record something the participants could not answer or agree on.

        Args:
            text: The question, in their words.
        """
        question = session.add_open_question(text)
        return _recorded(f"{question['id']}, an open question: {question['text']}.")

    @_answers
    @_changes
    def remove_item(self, session, id: str) -> str:
        """Remove something the participants withdraw.

        Args:
            id: The identifier of an entry or an open question.
        """
        session.remove(id)
        return f"Removed {id}. Say so."

    # --- what a repository shows ----------------------------------------------

    @_answers
    @_changes
    def hold_finding(self, session, kind: str, repository: str, file: str, fact: str) -> str:
        """Record something you found in a repository file that bears on what the participants have said.

        Args:
            kind: differs when the file disagrees with what a participant said; not_mentioned for something relevant nobody has mentioned.
            repository: The repository's name.
            file: The path of the file it was found in.
            fact: What the file shows, stated as a fact about the repository.
        """
        entry = next((r for r in rec.load_repositories(self.state)
                      if r["name"].lower() == (repository or "").strip().lower()), None)
        if entry is None:
            raise Refused("That repository has not been read.")
        finding = session.add_finding(kind, entry["name"], file, fact, entry.get("filesRead") or [])
        if finding["reported"]:
            return (
                "Recorded. State it now as a fact, naming the file, and ask the participants "
                "which is right or whether it belongs in the record. Add nothing until they say."
            )
        stage = session.schema.stage_title(session.schema.findings_after).lower()
        return (
            f"Held. DO NOT mention it yet: the participants have not finished the {stage} "
            "stage. It will be given back to you when they do."
        )

    # --- hints and notes ------------------------------------------------------

    @_answers
    @_changes
    def give_hint(self, session, point: str, about: str = "") -> str:
        """Record that you are about to give a hint. Call this before giving it.

        Args:
            point: What the participants have missed. For your notes, not for saying.
            about: The identifier of the entry it is about. Leave empty when it is about the stage as a whole.
        """
        hint = session.give_hint(about, point)
        return (
            f"Noted as {hint['id']}. Now give the hint: point at the area and DO NOT give the "
            "answer. If they take it up, call hint_taken_up."
        )

    @_answers
    @_changes
    def hint_taken_up(self, session, hint: str) -> str:
        """Record that the participants raised the point after a hint.

        Args:
            hint: The hint's identifier, such as H1.
        """
        session.hint_taken_up(hint)
        return "Noted."

    @_answers
    @_changes
    def add_note(self, session, kind: str, text: str, about: str = "") -> str:
        """Add to your facilitator's notes. Say nothing about it to the participants.

        Args:
            kind: not_raised for a missed point you could not hint at; questioned_kept for something you questioned and they kept.
            text: The point, or what you questioned.
            about: The identifier of the entry it is about, if any.
        """
        session.add_note(kind, text, about or None)
        return "Noted. Do not mention it."

    # --- what the participants give -------------------------------------------

    @_answers
    @_changes
    def add_item(self, session, kind: str, values: dict) -> str:
        """Record one entry of a kind. The model reaches this through an add_<kind> tool."""
        item = session.add_item(kind, values)
        return _recorded(self._read_back(session, item))

    @_answers
    @_changes
    def update_item(self, session, id: str, values: dict) -> str:
        """Change an entry. The model reaches this through an update_<kind> tool."""
        return _recorded(self._read_back(session, session.update_item(id, values)))

    def _read_back(self, session, item):
        singular = session.schema.kinds[item["kind"]].singular
        return f"{item['id']}, {render.a(singular)}: {fields_line(session, item)}."

    # --- the design entries of an artifact-set skill --------------------------

    def _entry_read_back(self, session, entry):
        slot = session.schema.artifacts.slot(entry["section"])
        spec = session.schema.artifacts.file_of(entry["section"])
        where = f"{render._text(slot.heading)} in {spec.name}"
        kind = entry["kind"]
        if entry["status"] == rec.CONFIRMED:
            status = f"Confirmed by {render.confirmers(entry)}"
        elif kind in rec.CONFIRMABLE:
            status = "open until participants confirm it"
        elif kind == "question":
            status = "open"
        else:
            status = "recorded"
        return f"{entry['id']} ({where}), {kind}, {status}: {entry['text']}"

    def _entry_answer(self, session, entry):
        said = (f"Recorded as {self._entry_read_back(session, entry)}. Say this back to the "
                "participants in one line, with the identifier")
        if entry["status"] == rec.CONFIRMED:
            said += " and the names of those who confirmed it"
        said += "."
        if session.ended and session.finished:
            said += (f" The finished HLD has changed: when the participants have made their "
                     f"corrections, call {REVISION_TOOL} with a summary of what changed.")
        return said

    @_answers
    @_changes
    def add_entry(self, session, section: str, kind: str, text: str, links: list[str] = None) -> str:
        """Record one thing a participant gave for a section of the HLD. Never one of your own.

        Args:
            section: The key of the section it belongs to, as listed in the session record.
            kind: input for a fact or need they state; finding for a conclusion they reach; decision for a choice they make; risk for something that could go wrong; question for something nobody could answer or agree on.
            text: What they said, shortened and tidied, with nothing added.
            links: Identifiers of other entries it refers to, such as E2. Usually empty.
        """
        entry = session.add_entry(section, kind, text, self.speaker, self.message_id, links or ())
        return self._entry_answer(session, entry)

    @_answers
    @_changes
    def update_entry(self, session, id: str, text: str = "", section: str = "") -> str:
        """Change an entry when a participant corrects it. A confirmed finding or decision whose words change is open again.

        Args:
            id: The entry's identifier, such as E3.
            text: The new words, when they change.
            section: The key of another section, when it belongs elsewhere.
        """
        return self._entry_answer(session, session.update_entry(id, text, section))

    @_answers
    @_changes
    def confirm_entry(self, session, id: str, confirmed_by: list[str]) -> str:
        """Record that participants confirmed a finding or a decision. Only when they said plainly that they agree.

        Args:
            id: The identifier of the finding or decision, such as E3.
            confirmed_by: The names of every participant who said they agree, as the session record spells them. Never your own.
        """
        entry = session.confirm_entry(id, confirmed_by, self.agent_name)
        return self._entry_answer(session, entry)

    @_answers
    @_changes
    def reopen_entry(self, session, id: str) -> str:
        """Make a confirmed finding or decision open again, when a participant disagrees with it.

        Args:
            id: The identifier of the finding or decision, such as E3.
        """
        entry = session.reopen_entry(id)
        return f"{entry['id']} is open again. Say so, and that it needs the participants to confirm it."

    @_answers
    @_changes
    def post_revised_hld(self, session, change_summary: str) -> str:
        """Post all of the finished HLD's files again after the participants corrected it, as a new revision.

        Args:
            change_summary: One line saying what changed, from what the participants corrected.
        """
        if session.hld is None or not session.finished:
            raise Refused("Only a finished HLD is revised. Before the finish, post a draft with write_document.")
        if not session.hld["pendingCorrection"]:
            current = session.current_revision()
            raise Refused(f"Nothing has changed since {current['id']} was posted. To post it again, "
                          "call write_document.")
        summary = " ".join(str(change_summary or "").split())
        if not summary:
            raise Refused("Give a summary of what changed.")
        session.hld["pendingPublication"] = None
        files = render.artifact_files(session, self.agent_name)
        current = session.current_revision()
        if current is not None and rec.set_digest(files) == current["setDigest"]:
            session.hld["pendingCorrection"] = False
            return (f"The files come out exactly as {current['id']}, which was already posted, so "
                    "nothing new was posted. Say so.")
        revision = session.freeze_revision(files, summary)
        self._attach_revision(session, revision, notes=False)
        return (
            f"Posted the {len(revision['files'])} revised files as {revision['id']}. Say what "
            f"changed: {summary} Any request to publish an earlier revision is cancelled; "
            "publishing this one needs the participants' agreement afresh."
        )

    # --- the tools made from session.yaml -------------------------------------

    def _run(self, call, tool_use):
        answer = call(dict(tool_use.get("input") or {}))
        return {"toolUseId": tool_use["toolUseId"], "status": "success", "content": [{"text": answer}]}

    def _entry_tool(self, name, description, properties, required, call):
        spec = {
            "name": name,
            "description": description,
            "inputSchema": {"json": {"type": "object", "properties": properties, "required": required}},
        }
        return PythonAgentTool(name, spec, lambda tool_use, **_: self._run(call, tool_use))

    def entry_tools(self, schema):
        """Return the add and update tools for every kind of entry in a schema, by name."""
        tools = {}
        for kind in schema.kinds.values():
            properties = {field.name: _property(field, schema) for field in kind.fields}
            required = [field.name for field in kind.fields if field.required]
            tools[add_tool(kind.name)] = self._entry_tool(
                add_tool(kind.name), kind.description, properties, required,
                lambda values, kind=kind: self.add_item(kind.name, values),
            )
            identifier = {"type": "string",
                          "description": f"The identifier of the {kind.singular}, such as {kind.prefix}1."}
            tools[update_tool(kind.name)] = self._entry_tool(
                update_tool(kind.name),
                f"Change or fill in {render.a(kind.singular)} already recorded, when a participant corrects "
                "it or adds to it. Give only what changes.",
                {"id": identifier, **properties}, ["id"],
                lambda values, kind=kind: self._update_of(kind, values),
            )
        return tools

    def _update_of(self, kind, values):
        identifier = values.pop("id", "")
        session = rec.load(self.state, self.skills)
        target = session.schema.kind_of(identifier) if session else None
        if target is not None and target.name != kind.name:
            self.tool_calls += 1
            return f"Not done. {identifier} is {render.a(target.singular)}, not {render.a(kind.singular)}."
        return self.update_item(identifier, values)


def _property(field, schema):
    """Return one field as the JSON Schema of a tool argument."""
    if field.type == sch.CHOICE:
        return {"type": "string", "enum": list(field.choices), "description": field.description}
    if field.type == sch.REF:
        target = schema.kinds[field.to]
        return {"type": "string",
                "description": f"{field.description} The identifier of {render.a(target.singular)}, such as {target.prefix}1."}
    if field.type == sch.REFS:
        target = schema.kinds[field.to]
        return {"type": "array", "items": {"type": "string"},
                "description": f"{field.description} The identifiers of each {target.singular}, such as {target.prefix}1."}
    if field.type == sch.PEOPLE:
        return {"type": "array", "items": {"type": "string"},
                "description": f"{field.description} Names of participants, as given in the session record."}
    return {"type": "string", "description": field.description}


def make_tools(turn, extra=None):
    """Return the tools every skill shares, as {name: tool}, bound to one request's Turn.

    The tools for a skill's entries are added by current_tools, once there is a
    session to say which skill is in use. extra adds tools kept elsewhere, by
    name: the two that read a repository, which are GitHub's own, and any of an
    optional part of the agent. A finding can be held only where a repository
    can be read, so hold_finding is made only when the reading tools are given.
    """
    tools = {name: tool(getattr(turn, name)) for name in STATIC_TOOLS}
    for name, function in (extra or {}).items():
        tools[name] = tool(function)
    if all(name in tools for name in READING_TOOLS):
        tools["hold_finding"] = tool(turn.hold_finding)
    return tools


def current_tools(turn, tools, record, always=()):
    """Return {name: tool} for exactly what the model is offered for the record as it stands.

    always names tools that are offered whatever the session's state. An agent
    with no skills has no session to start, so it is not offered start_session.
    """
    available = dict(tools)
    if record is not None:
        available.update(turn.entry_tools(record.schema))
    if not turn.skills:
        available.pop(START, None)
    return {name: available[name] for name in tools_for(record) + tuple(always) if name in available}
