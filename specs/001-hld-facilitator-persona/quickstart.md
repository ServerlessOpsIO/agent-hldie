# Quickstart: Validate the HLD Facilitator Persona

Run from the repository root after implementation. The two SiDD checks below are the acceptance criteria; the regression commands are complementary.

## Prerequisites

- Checkout of the implemented revision, Python 3.14, and Pipenv for the client and tests.
- For the live check, an AgentCore runtime running that revision's image with access to the configured Bedrock model. Use the deployed implementation stack per the [existing CI/CD workflow](../../docs/handbook/05-ci-cd.md), not a runtime built from the planning branch or the old persona. Obtain the stack's `AgentRuntimeArn` output. AWS credentials must permit `bedrock-agentcore:InvokeAgentRuntime`; CloudWatch log access is useful to corroborate session status.

```bash
pipenv install --dev
export AGENT_RUNTIME_ARN='<AgentRuntimeArn output for the deployed revision>'
```

## SC-001 — SiDD introduction check

```bash
pipenv run python scripts/invoke.py "Who are you, and what do you do?"
```

Do not pass `--session-id`: the client creates a fresh ID. Send only the identity prompt; do not initiate any workflow. The result must be `kind: answer`, and its first visible `text` must satisfy all three identity elements in the [conversation contract](contracts/conversation.md). No workflow or document is expected. When checking logs, correlate `requestId` with the existing [request record](../../docs/handbook/06-observability.md#find-a-request) and expect no `skill`/`stage` and zero `documents`. An auth, model-access, or deployment error is not a passing result; resolve the prerequisite and repeat in a new conversation. Do not solicit a corrected introduction in the same conversation to pass this check.

## SC-002 — SiDD persona-file check

```bash
cat src/agent/persona.md
```

Review the actual file against every row of the [standing behavior contract](contracts/conversation.md#standing-behavior). Pass only if all seven behaviors are explicit, the stated identity and role match SC-001, and neither an HLD skill nor document workflow is required or defined. The [logical model](data-model.md) explains what stays conversational rather than becoming new state.

## Regression checks (not additional SiDD criteria)

```bash
pipenv run pytest -q tests/unit/test_prompt.py
pipenv run test-unit
```

Expect the prompt tests and full unit suite to pass. These checks confirm the persona still loads through the existing assembly without introducing session instructions; they do not prove model behavior. Record SC-001 and SC-002 separately as pass/fail (or blocked if the runtime prerequisite is unavailable). The six deferred skill scenarios are not run for this feature.
