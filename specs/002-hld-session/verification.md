# Verification record: Guided HLD Session

**Branch**: `feature/002-hld-session` | **Recorded**: 2026-12-27

Safe outcomes only. No transcript, Slack attachment, participant name or repository
content is recorded here or committed; private evidence stays with whoever runs the live
checks (see [quickstart](quickstart.md)).

## Local checks (quickstart § 1): passed

`pipenv run test` on Python 3.14: **1296 passed**, 0 failed (baseline before this feature:
1102 passed, 5 skipped; the skipped tests were the session-file checks, which now run
against `data/sessions/hld.yaml`).

| Area | Covered by |
|---|---|
| Skill selection, template parity, stage and heading order, malformed profiles, legacy loading | `tests/unit/test_skills.py`, `tests/unit/session/test_schema.py` |
| Repository binding (missing, ambiguous, not named, no read needed), entries, confirmation evidence, open vs confirmed, draft, objection, later-turn finish, notes apart, byte-stable re-share, corrections | `tests/unit/session/test_tools.py`, `test_record.py`, `test_render.py` |
| Nine ordered uploads, middle failure, digest mismatch, delivery receipt only when whole, no content in logs | `tests/unit/handlers/AnswerSlackMessage/test_function.py`, `tests/unit/common/test_agentcore.py`, `tests/unit/test_main.py` |
| Artifact-set player checks and the 100-second ceiling | `tests/unit/test_play_session.py` |
| Approval gates: disabled, other repository or path, draft/abandoned, delivery not recorded or for another revision, worker-to-approval handoff after a failed upload, group, public (warning per revision), stale, replayed, correction precedence, prior PR, drift, same-design statement | `tests/unit/session/test_publishing_tools.py`, `tests/unit/test_publishing.py` |
| GitHub contract: read-only plan, every conflict listed, structural collisions, new and existing PRs with an unchanged file absent from the diff, all nine head blobs exact, only approved paths, no default-ref write, ownership, no-op and already-current, concurrent advance, accepted-then-failed writes at tree/commit/ref/PR, unknown reconciliation, no retry, budget | `tests/unit/test_hld_github.py` |
| Catalog derivation, selection by repository name, named omissions, unrelated destination left untouched, read failure not taken for absence | `tests/unit/test_hld_catalog.py`, `tests/unit/test_hld_github.py` |

Logs: tests assert that the Slack worker, the runtime (including delivery receipts) and
publishing log no participant words, names, paths or file content.

## Outstanding: not run in this environment

These need a deployed stack and access that this environment does not have (no AWS
credentials, no `AGENT_RUNTIME_ARN`, no Slack workspace, no `gh`). They are **outstanding,
not passed**.

| Check | Criterion | Task | Status |
|---|---|---|---|
| Three fresh scripted AgentCore runs with `data/sessions/hld.yaml`, every transcript and all nine previews audited | SC-001 | T016 | Outstanding: no deployed runtime |
| Live Slack: start by naming a repository, quiet side talk, replies when addressed, draft, objected and later finish, nine attachments and separate notes opened; multi-attachment delivery time measured | SC-002 | T016 | Outstanding: no Slack deployment |
| First real publication: zero pre-approval Git object/ref/PR writes from a complete request trace or provider evidence, one PR, unchanged default SHA, nine raw head blobs equal to the approved Slack downloads, derived catalog in the same PR | SC-003 | T028 | Outstanding: no publishing-enabled deployment or GitHub access |

The stand-in tests do not substitute for SC-003. Before the first real publication, reserve
the `docs/hld` branch for the app (see `docs/handbook/11-github.md`, "Publishing an HLD").
