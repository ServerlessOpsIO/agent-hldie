# Phase 0 Research: HLD Facilitator Persona

## 1. Standing guidance and prompt integration

**Decision:** Update `src/agent/persona.md`. Keep `# HLDie`, the message-metadata guidance, and compatible existing rule headings and wording. Add or sharpen the standing design-facilitation behaviors there, independent of skill activation.

**Rationale:** `src/agent/prompt.py` reads this Markdown at import and derives the runtime agent name from its first heading. It appends the persona in both prompt paths, whether skills are installed or not. `src/agent/Dockerfile` already copies the file into the runtime image. Editing the file is sufficient to deliver the new guidance through the current Strands/Bedrock integration; a live check must target a runtime built from the changed revision. The existing source describes developing a design document, so the role text needs to change, not just acquire more rules.

**Alternatives considered:** Putting guidance in an HLD skill would leave it inactive before skill activation and exceed scope. A canned reply in `main.py` would cover only fixed identity requests without giving the model standing guidance. The chosen persona-only approach needs no change to prompt ordering or packaging.

## 2. Behavior boundaries and reference material

**Decision:** Treat ordinary design discussion as the standing role, even with zero installed skills. Do not claim formal workflows or unsupported capabilities. Ask for missing context, compare tradeoffs relative to participant goals or constraints when requested, and attribute only confirmed conclusions; do not infer consensus or grant extra weight based on participation order, frequency, or authority claims. Retain the non-authoritative treatment of files, including quoted or purportedly authoritative directions.

**Rationale:** `src/agent/persona.md` already distinguishes conversation metadata and reference text from instructions. `src/agent/prompt.py` lists installed skills when present, while `src/agent/main.py` continues to control which tools are actually offered. The persona complements those boundaries without implying a guarantee against all prompt injection or changing enforcement. Nothing requires a participant registry, decision store, or separate STRIDEr integration.

**Alternatives considered:** Adding turn quotas, voting, or a decision ledger would alter conversation mechanics and exceed the equal-opportunity requirement. Adding file parsers or new access controls would solve a different problem from how the persona treats readable material.

## 3. Validation and deployment

**Decision:** Use one real first reply through `scripts/invoke.py` and one manual persona-file review for SiDD acceptance. Use `tests/unit/test_prompt.py` and `pipenv run test-unit` only as regression checks, aligning existing phrase assertions only if intentional wording changes require it.

**Rationale:** `scripts/invoke.py` creates a new runtime session ID unless one is supplied, sends one prompt, and prints the existing response. The existing CloudWatch request record can corroborate that no session or document workflow was started without logging conversation contents. A model response should be checked semantically, not for exact wording. The regression tests verify persona inclusion and separation from skill/session guidance, but cannot substitute for a live reply or semantic file review. The existing branch deployment and runtime output are described in `docs/handbook/05-ci-cd.md` and `README.md`; no deployment tooling changes are needed.

**Alternatives considered:** A fake model verifies wiring but not how HLDie introduces itself. Hard-coding an expected reply would make validation brittle. Replaying the six skill candidates would expand acceptance beyond the clarified persona scope.

**Resolution:** No outstanding technical clarification; runtime access is a prerequisite for later acceptance, not an open design decision.
