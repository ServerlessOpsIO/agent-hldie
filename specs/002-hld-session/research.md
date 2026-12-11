# Research: Guided HLD Session

**Date**: 2026-12-11 | **Branch**: `feature/002-hld-session`

Research used the feature spec, checked-in templates, handbook, and runtime/test code. No separate research-agent tool or STRIDEr source is available in this working copy. The following choices resolve the technical context for planning; provider behavior still has to be validated during implementation.

## 1. Skill packaging and stage order

- **Decision:** Use the existing `SKILL.md`, `session.yaml`, `SOURCE.md`, and stage references. Use nine template-driven stages in numeric order and a final review/finish stage. Package a checked-in copy of the author's templates with the skill (`src/agent/Dockerfile` copies `src/agent/`); keep a parity test against `specs/002-hld-session/templates/`. Use stable section keys, including a document opening/body slot where a template uses a comment directly under its title. Validate the file/section mapping at skill load.
- **Rationale:** The loader and prompt already support stage-specific instructions and 2–12 stages; ten stages fit. The template headings and hierarchy, not the existing record-kind headings, define the output.
- **Alternatives considered:** One stage per heading (exceeds the stage limit); fetching templates at runtime (availability and provenance); copying STRIDEr or the fixture's output structure (wrong document contract).

## 2. Record and renderer

- **Decision:** Extend the existing schema, record, and renderer with an opt-in artifact-set profile; keep current single-document behavior. Map typed entries to file/section keys rather than allocating a kind per heading (the schema limits kinds to 20). Use explicit open/confirmed statuses and validated participant attribution. Use a deterministic renderer for headings, the project title, index links and data; capture exact UTF-8 bytes of each finished revision, and attach those through the existing `documents` array. Keep facilitator notes separate. The tool reads back every confirmed finding/decision with the confirmer names; transcripts verify semantic accuracy.
- **Rationale:** Current `render.py` and session player assume one schema-generated document. `tools.py` and Slack already support multiple attachments; one immutable snapshot avoids day-, attribution-, or repo-read-dependent re-rendering at approval time.
- **Alternatives considered:** Let the model emit entire files (format and fidelity drift); generate a single Markdown document or ZIP (wrong interface); add a second persistence service (unnecessary).

## 3. Repository binding, Slack delivery, and approval

- **Decision:** Bind the HLD session to a canonical, participant-named repository independent of repo reads and installation eligibility. Use the existing finish, group and public interaction rules but bind pending publication to the immutable revision and surveyed destination/overwrite/catalog facts. Use the existing Slack upload transport and surface incomplete delivery; participants must have the complete set before agreeing. Make correction/objection take precedence over approval; every new public revision needs its own warning and subsequent plain agreement. Keep repository text as discussion data only.
- **Rationale:** `publishing.py` currently accepts alternate targets/paths and renders again on publish. Its previous-name public warning cache cannot establish consent to an HLD revision. Slack uploads can individually fail, so a successful runtime reply alone is not evidence of delivery.
- **Alternatives considered:** Treat optional repo reads as binding (fails offline and conflates reading with authority); approve a mutable record (stale approval); add a new Slack command or callback service (not required for review by participants).

## 4. Conflict checks and GitHub batch writes

- **Decision:** Preserve the scoped GitHub App, read-only survey, eligibility/ownership checks and human review. Survey pinned default and applicable app head commits; check all intended paths before writing. Accept a participant's same-design statement for the actual existing files, recording the paths and observed blobs; refuse structural obstacles and unknown overwrites as a whole. Use Git Data REST tree creation with inline UTF-8 content, one commit for the complete set, then one create-ref or non-force fast-forward update on the app's dedicated `docs/hld` branch. Protect that branch namespace against external writes/rewinds and never use it as the default branch. Refuse if ownership or a safe update cannot be established. Revalidate plan-critical GitHub state before writing and before ref exposure; create a PR only after the complete head is verified. Use read-only reconciliation, not repeated writes, after an ambiguous response.
- **Rationale:** `common/github/pulls.py` currently performs a one-file Contents API write, which cannot be looped safely on an open PR. Building Git objects before moving a ref means preparation failures expose no partial revision. Non-force updates built on the surveyed head reject competing advances. The existing transport's 10-second call and 45-second publication budgets, with serial writes, are the defaults; test the added reads within this envelope. The all-files-already-current case retains the shared no-change/no-PR behavior; an unchanged existing PR can be linked without writes.
- **Alternatives considered:** Sequential Contents writes (partial tree); reset then refill an open PR branch (partial and destructive); use GraphQL commit-on-branch for both cases (new branch must exist before committing); direct default-branch changes (forbidden).

## 5. Catalog derivation

- **Decision:** Safely parse bounded root `catalog-info.yaml` at the surveyed default commit. Use a sole root Backstage `Component` if eligible. When there are multiple root `Component` entries, select the unique eligible component whose `metadata.name` matches the target repository name, not the project-slug annotation. If selection does not yield an unambiguous eligible component, omit the catalog and explain why. Require a valid entity name/namespace and owner. Generate a deterministic Backstage `Resource` named `<component-name>-hld` in that namespace, `spec.type: doc-hld`, with owner, optional system, `dependsOn` pointing at the qualified component, repository slug and `backstage.io/techdocs-ref: dir:.`. Use the checked-in catalog resource as the local pattern, not as a source of metadata for other repos. Missing, malformed, unsupported, ambiguous or otherwise ineligible source is a named omission, not an invention. A transport failure that prevents surveying safely is not proof of ineligibility. Include the resulting path or omission in the approval plan. Leave an unrelated destination catalog untouched, publish the nine Markdown files if otherwise approved and safe, and explain why the catalog was omitted.
- **Rationale:** The local code has no STRIDEr catalog implementation. This follows the specified behavior and the repository's Backstage Resource convention without executing YAML instructions, copying arbitrary annotations or relying on another runtime. Add safe YAML parsing checks against the runtime environment already importing `yaml` in the schema loader.
- **Alternatives considered:** Always publish a catalog (invented ownership); copy the root Component verbatim (duplicate identity); skip catalogs entirely (violates FR-010).

## 6. Evidence

- **Decision:** Extend pytest, the GitHub stand-in and the existing session player, exercising Python 3.14 and deployed AgentCore separately. Compare complete branch-tree bytes, not just PR diffs. Collect three fresh scripted runs and review every transcript and Markdown preview, then verify live Slack and the first approved real GitHub publication. See [quickstart](quickstart.md).
- **Rationale:** Fixtures prove structural and negative cases; model judgment, actual Slack delivery, GitHub permissions and provider-side effects require separate observations.
- **Alternatives considered:** Prompt-only tests, a single replay, or treating a fake GitHub test as first real publication evidence (all insufficient).
