"""Publishing a session's written document to a repository as a pull request.

The steps of publishing are in common.github.pulls, which knows nothing of
sessions. This module fixes what is the agent's own: the branch, the default
path, what makes a file a document of this skill, and the words of the commit
and the pull request, all laid out by the program from the session's record
and its skill's session.yaml.

Each document has a branch and a path of its own, made from the skill's
document.filename and from what the session is about:

    branch  docs/<filename>/<subject>
    path    docs/<filename>/<subject>.md

Nothing here logs.
"""

import re

from common.github import pulls
from common.github.app import Failed  # noqa: F401  (re-exported for callers)
from common.github.pulls import ADDED, OPENED, UNCHANGED, repository_name  # noqa: F401
from common.session import render
from common.session import schema as sch

SUBJECT_CHARS = 60
SLUG_CHARS = 60
NO_SUBJECT = "index"

_DATE_LINE = re.compile(r"^- \*\*Date\*\*: .*$", re.MULTILINE)


def _slug(record):
    slug = re.sub(r"[^a-z0-9]+", "-", str(record["subject"] or "").lower()).strip("-")
    return slug[:SLUG_CHARS].rstrip("-") or NO_SUBJECT


def branch(record):
    """Return the agent's branch for this session's document."""
    return f"docs/{record.schema.document_filename}/{_slug(record)}"


def default_path(record):
    """Return where the document goes unless a participant gives another path."""
    return f"docs/{record.schema.document_filename}/{_slug(record)}.md"


def check_path(text, record):
    """Return the path the document's file will have, or raise Failed("bad_path")."""
    return pulls.check_path(text, default_path(record))


def survey(repo, record, path, document):
    """Read what is there on the agent's branch and at the path, without writing."""
    return pulls.survey(repo, branch(record), path, document, recogniser(record), same_document)


def carry_out(repo, record, found, path, document, agent_name):
    """Publish to the agent's branch, from what `survey` just found. Only after a person has agreed."""
    return pulls.carry_out(
        repo, branch(record), found, path, document, title(record),
        description(record, path, agent_name),
        commit_message(record, new=True), commit_message(record, new=False),
    )


# --- what is particular to a document -----------------------------------------


def _key(subject):
    return re.sub(r"\s+", " ", str(subject or "")).strip().casefold()


def recogniser(record):
    """Return the function that says whether a file is a document of this skill, and of this subject.

    It answers None for any other file, ("same", "") for this subject's
    document, and ("other", <its subject>) for another subject's.
    """
    heading = re.compile(r"^# " + re.escape(record.schema.document_title) + r": (.*)$")
    mine = _key(render._text(record["subject"]))

    def recognise(text):
        first = (text or "").splitlines()[0] if text else ""
        found = heading.match(first.strip())
        if not found:
            return None
        other = found.group(1).strip()
        return ("same", "") if _key(other) == mine else ("other", other[:SUBJECT_CHARS])

    return recognise


def same_document(one, other):
    """Say whether two written documents are the same, leaving out the date they were written on."""
    return _DATE_LINE.sub("", one or "") == _DATE_LINE.sub("", other or "")


def names(record):
    """Return every person the written document names, in the order they appear.

    These are the participants, those who joined after, and whoever is named in
    a field of the type `people`. A name a participant typed into a text field
    is not known to be a name, and is not counted.
    """
    found = list(record["participants"]) + list(record["joinedAfter"])
    for item in record["items"]:
        kind = record.schema.kinds[item["kind"]]
        for field in kind.fields:
            if field.type == sch.PEOPLE:
                found.extend(item["values"].get(field.name) or [])
    return list(dict.fromkeys(name.strip() for name in found if isinstance(name, str) and name.strip()))


def _subject(record):
    return re.sub(r"\s+", " ", str(record["subject"])).strip()[:SUBJECT_CHARS].strip()


def title(record):
    return f"{record.schema.document_title}: {_subject(record)}"


def commit_message(record, new):
    return f"{'Add' if new else 'Update'} {record.schema.document_title.lower()}: {_subject(record)}"


def description(record, path, agent_name):
    """Return the pull request's description, laid out from the record."""
    schema = record.schema
    stages = [(stage, status) for stage, status in record.unfinished_stages()
              if stage != schema.last_stage]
    skipped = [schema.stage_title(stage) for stage, status in stages if status == "skipped"]
    unfinished = [schema.stage_title(stage) for stage, status in stages if status != "skipped"]

    rows = [("Participants", ", ".join(render._text(n) for n in record["participants"]) or render.EMPTY)]
    if record["joinedAfter"]:
        rows.append(("Joined after the session", ", ".join(render._text(n) for n in record["joinedAfter"])))
    rows.append(("Recorded", ", ".join(
        f"{kind.title} {len(record.items_of(kind.name))}" for kind in schema.kinds.values()
    )))
    if skipped:
        rows.append(("Stages skipped", ", ".join(skipped)))
    if unfinished:
        rows.append(("Stages not finished", ", ".join(unfinished)))

    return "\n".join([
        f"{schema.document_title} for **{render._text(_subject(record))}**, from a session on "
        f"{record['startedOn']}.",
        "",
        "| | |",
        "|---|---|",
        *(f"| {label} | {value} |" for label, value in rows),
        "",
        f"The document is at `{path}`.",
        "",
        "---",
        "",
        f"Opened by {agent_name}, an AI agent. What the document records was said or decided by the",
        f"participants; {agent_name} asked the questions and recorded the answers. Please review it as",
        "you would any change: it becomes this repository's record when it is merged.",
        "",
    ])


# --- an HLD: nine files under docs/hld/, from a frozen revision ------------------
#
# A skill with an artifacts profile publishes its frozen revision, not a document
# laid out again: the bytes participants saw in Slack, to the repository bound to the
# session, at fixed paths. The steps are in common.github.hld; this is what is the
# agent's own: the paths, what may be overwritten, the catalog entry, the plan that an
# approval is bound to, and the words of the commit and the pull request.

import hashlib  # noqa: E402
import json  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402

import hld_catalog  # noqa: E402
from common.github import hld as gh  # noqa: E402

HLD_FOLDER = "docs/hld"
CATALOG_PATH = f"{HLD_FOLDER}/catalog-info.yaml"
ROOT_CATALOG = "catalog-info.yaml"


def hld_paths(profile):
    """Return the paths of an artifact set's files, in order."""
    return [f"{HLD_FOLDER}/{name}" for name in profile.names]


@dataclass
class HldPlan:
    """What an approval to publish an HLD is for. Built by reading only."""

    repository: str
    survey: object
    files: dict                       # path -> the frozen revision's exact text
    revision_id: str
    set_digest: str
    blocked: list = field(default_factory=list)   # every Markdown path that may not be written
    overwrites: dict = field(default_factory=dict)  # path -> blob ID of a file to be replaced
    covered: dict = field(default_factory=dict)    # path -> what established it is this design's
    catalog_path: object = None
    catalog_text: object = None
    catalog_omitted: str = ""         # why the catalog entry is left out, or ""
    fingerprint: str = ""

    @property
    def changes(self):
        """Every path written and its text: the nine files and, when included, the catalog entry."""
        out = dict(self.files)
        if self.catalog_text is not None:
            out[self.catalog_path] = self.catalog_text
        return out


def _trusted(record, path, sha):
    """Say whether this session itself published exactly this blob at this path."""
    hld = record.hld or {}
    return any(r.get("outcome") in (gh.OPENED, gh.UPDATED, gh.CURRENT) and (r.get("blobs") or {}).get(path) == sha
               for r in hld.get("receipts") or [])


def _covering(evidence, repository, path, sha):
    for statement in evidence:
        if (statement.get("repository", "").lower() == repository.lower()
                and (statement.get("paths") or {}).get(path) == sha):
            return statement
    return None


def _catalog(plan, found):
    if found.root_catalog_kind == gh.OTHER:
        return None, "not_a_file"
    if found.root_catalog_kind == "too_large":
        return None, "too_large"
    entry, reason = hld_catalog.derive(found.root_catalog, plan.repository)
    if entry is None:
        return None, reason
    at = found.base[CATALOG_PATH]
    if at.kind == gh.ABSENT or (at.kind == gh.FILE and at.sha == gh.blob_sha(entry)):
        return entry, ""
    if at.kind == gh.FILE and hld_catalog.related(found.destination_catalog, entry):
        return entry, ""
    return None, "unrelated_destination"


def hld_plan(repo, record, revision, evidence=()):
    """Read the repository and return the plan for publishing a frozen revision. Writes nothing.

    evidence is the participants' same-design statements kept in the session. A file
    a write would replace is allowed only when its exact blob is covered by one, or
    this session published that very blob. Anything that is not a plain file where a
    Markdown file goes blocks it. One blocked path blocks the whole set.
    """
    files = {f"{HLD_FOLDER}/{f['name']}": f["markdown"] for f in revision["files"]}
    found = gh.survey(repo, list(files) + [CATALOG_PATH], ROOT_CATALOG, CATALOG_PATH)
    plan = HldPlan(repository=found.full_name, survey=found, files=files,
                   revision_id=revision["id"], set_digest=revision["setDigest"])
    for path, text in files.items():
        at, there = found.base[path], found.head.get(path)
        if at.kind == gh.OTHER or (there is not None and there.kind == gh.OTHER):
            plan.blocked.append(path)
            continue
        if at.kind == gh.FILE and at.sha != gh.blob_sha(text):
            plan.overwrites[path] = at.sha
            statement = _covering(evidence, found.full_name, path, at.sha)
            if statement is not None:
                plan.covered[path] = f"statement:{statement.get('turn')}"
            elif _trusted(record, path, at.sha):
                plan.covered[path] = "receipt"
            else:
                plan.blocked.append(path)
    plan.catalog_text, reason = _catalog(plan, found)
    if plan.catalog_text is not None:
        plan.catalog_path = CATALOG_PATH
    else:
        plan.catalog_omitted = hld_catalog.explain(reason)
    plan.fingerprint = hashlib.sha256(json.dumps({
        "facts": found.facts(), "revision": plan.revision_id, "set": plan.set_digest,
        "blocked": plan.blocked, "covered": plan.covered,
        "catalog": gh.blob_sha(plan.catalog_text) if plan.catalog_text is not None else plan.catalog_omitted,
    }, sort_keys=True).encode("utf-8")).hexdigest()
    return plan


def same_design_evidence(plan, participant, turn, message_id, statement):
    """Return a participant's statement that the files a plan would replace belong to this design.

    It covers exactly those files, as they are now: a file changed afterwards is not covered.
    """
    paths = {path: plan.survey.base[path].sha for path in plan.files
             if plan.survey.base[path].kind == gh.FILE and path in plan.overwrites}
    return {"participant": participant, "turn": turn, "messageId": message_id or None,
            "statement": " ".join(str(statement or "").split())[:300],
            "repository": plan.repository, "paths": paths}


def hld_title(record):
    return f"HLD: {_subject(record)}"


def hld_commit_message(record, revision):
    return f"Add HLD: {_subject(record)} ({revision['id']})"


def hld_description(record, revision, plan, agent_name):
    """Return the pull request's description, laid out from the record and the plan."""
    names = "\n".join(f"- `{path}`" for path in plan.files)
    catalog = (f"The catalog entry `{plan.catalog_path}` is derived from the repository's root "
               "`catalog-info.yaml`." if plan.catalog_text is not None
               else f"No catalog entry is included: {plan.catalog_omitted}.")
    return "\n".join([
        f"The high-level design of **{render._text(_subject(record))}**, from a session on "
        f"{record['startedOn']}, revision {revision['id']}.",
        "",
        names,
        "",
        catalog,
        "",
        "---",
        "",
        f"Opened by {agent_name}, an AI agent. What the HLD records was said or decided by the",
        "participants, and each finding and decision names who confirmed it. Please review it as",
        "you would any change: it becomes this repository's record when it is merged.",
        "",
    ])


def hld_carry_out(repo, plan, record, revision, agent_name):
    """Publish a planned revision. Only after a person has agreed. Return a common.github.hld.Result.

    Raises Failed when nothing was written, and gh.Incomplete when a write was made
    and the publication did not complete.
    """
    if plan.blocked:
        raise Failed("conflict")
    if plan.revision_id != revision["id"] or plan.set_digest != revision["setDigest"]:
        raise Failed("changed")
    return gh.publish(repo, plan.survey, plan.changes, hld_title(record),
                      hld_description(record, revision, plan, agent_name),
                      hld_commit_message(record, revision))
