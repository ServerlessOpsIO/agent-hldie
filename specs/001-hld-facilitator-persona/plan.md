# Implementation Plan: HLD Facilitator Persona

**Branch**: `feature/001-hld-facilitator-persona` | **Date**: 2026-12-05 | **Spec**: [spec.md](spec.md)

**Input**: `specs/001-hld-facilitator-persona/spec.md`

## Summary

Make HLDie a standing AI facilitator for high-level design discussions, not a general assistant, threat-model facilitator, or author of a design document. Update the existing `src/agent/persona.md` and reuse the current prompt assembly and deployment. Verify with the two SiDD checks: a fresh-conversation introduction (SC-001) and review of the persona file (SC-002).

## Technical Context

**Language/Version**: Markdown persona loaded by the existing Python 3.14 agent.

**Primary Dependencies**: Existing Strands Agents SDK and Amazon Bedrock AgentCore Runtime with a configured Bedrock model; pytest/Pipenv for regression checks. No added dependencies; STRIDEr is not a runtime dependency.

**Storage**: Persona is versioned Markdown bundled in the agent image. Existing AgentCore memory is unchanged; no schema, state, or migration is added.

**Testing**: SiDD introduction through the deployed invocation CLI and semantic persona-file review; existing prompt and unit tests for regression coverage.

**Target Platform**: Existing Linux arm64 AgentCore runtime. Existing Slack and direct runtime invocation surfaces are unchanged.

**Project Type**: Conversational engineering agent.

**Performance Goals**: Brief, direct first reply. No new latency or throughput target, model call, or tool required by the design.

**Constraints**: Standing guidance must apply with or without an active workflow. Preserve the persona heading used as the agent name, existing message metadata guidance, prompt composition, and tool boundaries. No HLD skill, stage logic, or document-production workflow changes.

**Scale/Scope**: One production persona file and, only if deliberate rewording breaks existing assertions, corresponding phrase assertions in `tests/unit/test_prompt.py`. Eight behavior requirements plus one persona-definition requirement; two acceptance checks.

## Constitution Check

*Gate before Phase 0:* Pass. `.specify/memory/constitution.md` is an unfilled template with no ratified principles or enforceable gates. Spec scope and the existing prompt/runtime boundaries still apply. No exceptions required.

*Gate after Phase 1:* Pass. The logical model adds no persisted state; the conversation contract adds no wire or tool changes; the quickstart uses the existing runtime and limits acceptance to the two specified checks. No constitution exception or scope expansion was identified.

## Project Structure

### Documentation (this feature)

```text
specs/001-hld-facilitator-persona/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── contracts/
│   └── conversation.md
├── quickstart.md
├── hld-skill-candidate-tests.md  # Existing; separate feature, not persona acceptance
└── tasks.md                     # Future Phase 2 output; not created in planning
```

### Source Code (repository root)

```text
src/agent/
├── persona.md            # Planned production edit
├── prompt.py             # Existing persona loader and prompt composition; unchanged
├── main.py               # Existing runtime invocation; unchanged
├── Dockerfile            # Existing image packaging; unchanged
└── skills/               # No HLD skill added
scripts/
└── invoke.py             # Existing live validation client; unchanged
tests/unit/
└── test_prompt.py        # Existing regression coverage; adjust phrase assertions only if needed
```

**Structure Decision**: Keep behavior in the single standing persona, not in the Python prompt builder or optional session skill. Prefer preserving the existing tested wording where it still fits. Do not add a transport, storage component, acceptance harness, or document output.

## Phase 0 — Research

See [research.md](research.md) for repository evidence, decisions, and alternatives. No open technical clarification.

## Phase 1 — Design & Contracts

- [Data model](data-model.md): logical conversation concepts only, no new runtime entities or persistence.
- [Conversation contract](contracts/conversation.md): behavioral change on existing user surfaces; no wire-format change.
- [Quickstart](quickstart.md): both SiDD checks and separate regression commands.
- The [six candidate scenarios](hld-skill-candidate-tests.md) remain deferred to the separate HLD skill spec and are not additional persona gates.

## Complexity Tracking

Not applicable; no constitution violation or additional runtime component.
