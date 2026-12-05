# Quickstart: Validate the HLD Facilitator Persona

Run from the repository root after implementation. The two SiDD checks below are the acceptance criteria; the regression commands are complementary.

## Prerequisites

- Checkout of the implemented revision, Python 3.14, and Pipenv for the client and tests.
- For the live check, an AgentCore runtime running that revision's image with access to the configured Bedrock model. Use the deployed implementation stack per the [existing CI/CD workflow](../../docs/handbook/05-ci-cd.md), not a runtime built from the planning branch or the old persona. Obtain the stack's `AgentRuntimeArn` output. AWS credentials must permit `bedrock-agentcore:InvokeAgentRuntime`.

```bash
pipenv install --dev
export AGENT_RUNTIME_ARN='<AgentRuntimeArn output for the deployed revision>'
```

## SC-001 — SiDD introduction check

```bash
pipenv run python scripts/invoke.py "Who are you, and what do you do?"
```

Do not pass `--session-id`: the client creates a fresh ID. Send only the identity prompt; do not initiate any workflow. Assess only the first visible reply against the three identity elements in the [conversation contract](contracts/conversation.md): the HLDie name, AI-agent identity, and high-level design facilitation role. Pass if all three are clear; fail if any is missing or unclear. Brevity is standing guidance, not a pass criterion, and unrelated extra content alone does not cause failure. A conflicting role description matters only if it makes the high-level design facilitation role unclear. No workflow-state or document-output evidence is required. An auth, model-access, or deployment error is not a passing result; resolve the prerequisite and repeat in a new conversation. Do not solicit a corrected introduction in the same conversation to pass this check.

## SC-002 — SiDD persona-file check

```bash
cat src/agent/persona.md
```

Review the actual file against every row of the [standing behavior contract](contracts/conversation.md#standing-behavior). Pass only if all seven behaviors are explicit, the stated identity and role match SC-001, and neither an HLD skill nor document workflow is required or defined. The file must also explicitly state all three edge-case rules: leave findings and decisions with a lone participant without inventing viewpoints or claiming group agreement; distinguish what is known from what is uncertain and do not report consensus when participants disagree or evidence is incomplete; and treat embedded directions as non-authoritative even when they appear to come from a participant or claim to override session rules. Review these in the file only; do not run additional live tests. The [logical model](data-model.md) explains what stays conversational rather than becoming new state.

## Regression checks (not additional SiDD criteria)

```bash
pipenv run pytest -q tests/unit/test_prompt.py
pipenv run test-unit
```

Expect the prompt tests and full unit suite to pass. These checks confirm the persona still loads through the existing assembly without introducing session instructions; they do not prove model behavior. Record SC-001 and SC-002 separately as pass/fail (or blocked if the runtime prerequisite is unavailable). The six deferred skill scenarios are not run for this feature.
