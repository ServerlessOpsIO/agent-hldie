# Implementation Plan: Guided HLD Session

**Branch**: `feature/002-hld-session` | **Reflects clarifications through**: 2026-12-25 | **Spec**: [spec.md](spec.md)

**Input**: `specs/002-hld-session/spec.md` and its nine [author templates](templates/).

## Summary

Add `hld` as HLDie's template-driven guided session. Reuse the existing conversation, memory, and finish workflow. Render nine Markdown artifacts from the session's structured record and freeze each finished revision at delivery. In the optional publishing extension, validate the named repository, secure approval of that specific revision, and expose the complete set in one GitHub branch update with a derived catalog entry when eligible. Keep existing single-document behavior and the persona intact.

## Technical Context

**Language/Version**: Python 3.14; YAML skill/session schema and Markdown templates.

**Primary Dependencies**: Strands Agents, AWS Bedrock AgentCore, existing `common` session/Slack/GitHub packages, YAML parser already used by the session loader, and the repository-scoped GitHub App transport. No STRIDEr runtime dependency or new service.

**Storage**: AgentCore Memory conversation/session record; frozen Markdown in Slack attachments; approved tree in GitHub. No new datastore. Retain existing bounded conversation lifetime and avoid logging participant or artifact content.

**Testing**: pytest via Pipenv, fake model and GitHub stand-in, deployed AgentCore session player, live Slack, and first real approved GitHub publication.

**Target Platform**: Linux arm64 AgentCore runtime image; existing AWS Slack handlers and GitHub App integration.

**Project Type**: Existing Python conversational service; extension to skill/schema, renderer, and optional publisher, not a new service/API.

**Performance Goals**: Preserve the player’s 100-second per-turn structural ceiling and existing GitHub call/publication budgets (10/45 seconds, serial writes); no new latency SLO. Measure multi-attachment delivery in the live Slack check.

**Constraints**: One participant-named repo per session, fixed paths, no default-branch writes or merges, no publication without revision-bound approval, no partial PR set, no automatic retry. Discussion must work without GitHub access. Keep Slack attachment format and shared non-HLD behavior compatible.

**Scale/Scope**: Ten stages by design (nine template stages plus final review), nine Markdown artifacts per revision, up to one catalog artifact per publication, one pending request per session. Covers two user stories, FR-001–010 and SC-001–003.

## Constitution Check

- **Before research: PASS (no configured gates).** `.specify/memory/constitution.md` is an unratified placeholder template. Its example comments are not project requirements. Feature requirements and existing integration/test patterns are the design inputs.
- **After design: PASS (no configured gates).** The design has no new service, API, datastore, persona redesign or governance exception. It preserves the shared confirmation and human review rules with HLD-specific constraints. No unjustified violations to track. This is a planning gate, not an assertion that runtime validation has passed.

## Project Structure

### Documentation (this feature)

```text
specs/002-hld-session/
├── spec.md and templates/     # Existing authoritative inputs
├── plan.md
├── research.md
├── data-model.md
├── contracts/
│   ├── slack-session.md
│   └── github-publication.md
└── quickstart.md
```

### Source and test touchpoints (implementation phase)

```text
src/agent/
├── loader.py, prompt.py, main.py   # Loader/turn integration as needed
├── skills/hld/                     # New skill, schema, provenance, stage refs, templates
├── publish.py, publishing.py       # HLD adapter and approval lifecycle
└── publishing.md                   # HLD-specific rules, shared defaults retained
src/common/common/
├── session/                        # Opt-in set schema, record, renderer and tools
└── github/                         # App transport and new batch publication path
src/handlers/AnswerSlackMessage/    # Validate existing multiple-file delivery and error behavior
scripts/play_session.py             # Add opt-in set checks; retain legacy checks
data/sessions/hld.yaml              # New scripted HLD fixture
tests/unit/
├── session/                        # Record, render, finish and approval coverage
├── support/fake_github.py           # Batch objects/refs, head state and failure injection
└── test_skills.py, test_play_session.py, test_publish*.py
```

**Structure decision**: Use the existing extension seams. HLD’s exact artifact profile cannot be expressed by current single-document `session.yaml` or one-file publisher, so add opt-in support rather than changing legacy defaults, copying a second session engine, or replacing the Slack API. Update the guided-session/GitHub handbook in implementation where HLD differs from the legacy defaults.

## Phase 0: Research

[research.md](research.md) records six decisions, their rationale and alternatives. Runtime packaging, deterministic rendering, repository/approval binding, guarded batch exposure and catalog behavior have working choices; no unresolved technical-context markers. Validate GitHub branch protection/API behavior, provider budgets, and real Slack delivery before claiming readiness.

## Phase 1: Design and verification handoff

| Slice | Implementation boundary | Acceptance evidence |
|---|---|---|
| Session (FR-001–004) | Load the packaged skill and template profile; store section entries, status and confirmer attribution; render deterministic drafts and finished snapshots through shared tools. | Unit coverage and three fresh scripted runs, checking all nine previews and each transcript (SC-001); live Slack (SC-002). |
| Permission and destinations (FR-005, 008, 009) | Bind the target; separate finish from approval; gate approval on persisted Slack confirmation of all nine uploads for the exact frozen revision. On failure, re-share that frozen set and seek fresh approval only after complete delivery. Clear old requests on correction, repeat the public warning for each revised set, and survey/collect every conflict before writing. | Model/tool and stand-in tests cover the worker-to-approval handoff after a middle upload fails and the same set is re-shared, plus stale/replayed turns, objections, public and group rules, alternate targets, revised delivery, and same-design evidence. |
| Publication and catalog (FR-006, 007, 010) | Verify the planned complete tree then expose it atomically on the app branch; open/update a PR, link an already-current compatible PR without writing, report no change when default matches, or reconcile and report a failure without a second attempt. Select by repository name when the root catalog has multiple Components; include the optional catalog in the same approved change when eligible. Leave an unrelated destination catalog untouched, publish the Markdown, and explain the omission. | Stand-in verifies byte identity at the head and no partial exposure after injected failures; first real GitHub PR uses a real-change fixture, verifies zero Git object/ref/PR writes before approval via a complete request trace or equivalent provider evidence (otherwise the write-gate check stays outstanding), compares all nine approved Slack files (SC-003), and verifies that the derived catalog entry is included in the same PR. GitHub stand-in tests cover omission for ineligible or ambiguous sources and protection of unrelated destination catalogs; no additional live omission or conflict run is required (DC36). |

The [data model](data-model.md), [Slack contract](contracts/slack-session.md) and [GitHub contract](contracts/github-publication.md) define the boundaries. Use the [quickstart](quickstart.md) for execution and evidence. Phase 2 task generation and implementation are out of this step.
