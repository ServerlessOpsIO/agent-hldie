# Feature Specification: Guided HLD Session

**Feature Branch**: `feature/002-hld-session`

**Created**: 2026-12-11

**Status**: Draft

**Input**: User description: Add an `hld` skill that leads a high-level design session for a named repository, generates Markdown artifacts from the author's HLD templates, and publishes them to that repository with participant approval. Carry over STRIDEr's session and publishing checks.

## Clarifications

### Session 2026-12-25

- Q: Where are the authoritative HLD templates, and what determines their order? → A: The nine Markdown templates pasted by the author are authoritative; numeric filename prefixes determine order.
- Q: Where should the nine HLD files go in the named GitHub repository, and may participants choose a different location? → A: All nine HLD files go directly under `docs/hld/`.
- Q: If participants edit a finished HLD while publication approval is pending, which version may HLDie publish? → A: Cancel the pending request, post the revised files in Slack with a summary of what changed, and require fresh approval for the revised files.

- Q: What should HLDie do if even one proposed HLD file would overwrite a file that it cannot verify belongs to the same design? → A: Block publication of all nine files, report the conflicting paths, and keep `docs/hld/` as the only destination.

- Q: If GitHub accepts a publication write but the operation then fails, what may remain in the repository? → A: The complete nine-file set may remain on HLDie’s own branch, but no new or existing pull request may show a partial set. HLDie reports what was left.
- Q: Where must a reviewer be able to find who confirmed each design finding or decision? → A: In both the Slack transcript and the corresponding HLD Markdown.
- Q: When a new Slack session continues an earlier HLD, what evidence should HLDie require before overwriting the existing files? → A: Accept a participant’s statement that the existing files belong to the same design, without requiring a verifiable publication link.

- Q: If a participant explicitly asks to publish the finished HLD to a different repository from the one named for the session, may HLDie accept the new destination? → A: Publish only to the repository named for the session. Publishing to another repository requires a new session.

- Q: When some of the nine approved HLD files already match the default branch, may the pull request show only the files that changed? → A: Yes. Unchanged files may be absent from the diff, as long as all nine files on the pull request branch exactly match the approved Slack files.

- Q: After HLDie cancels a pending public publication because the HLD was revised, must it repeat the public-visibility warning before seeking fresh approval if no newly named people appear in the revision? → A: Repeat the public-visibility warning before asking for fresh approval of every revised file set, even if no new people are named.

- Q: What catalog publishing behavior should HLDie use? → A (DC13, refined by DC15 and DC19): Use the agreed HLDie rules in FR-010 and the catalog derivation in [research.md](research.md#5-catalog-derivation). STRIDEr informed the rules, but broader parity is not required.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run a guided HLD session (Priority: P1)

As a participant, I want HLDie to guide my team through the sections of a high-level design for our repository so that we can turn our discussion into a written design without handing decisions over to the agent.

**Why this priority**: This is the core workflow. The team gets a design it can review and use even if publishing is unavailable.

**Independent Test**: Start a session for a named repository with publishing disabled, work through the supplied templates, and compare the transcript and delivered Markdown against the expected HLD artifacts.

**Acceptance Scenarios**:

1. **Given** a participant names a repository and asks to write an HLD, **when** HLDie starts the `hld` session, **then** it explains the stages and the participants' role before asking the first focused question from the section guidance.
2. **Given** participants have supplied options but have not agreed, **when** they ask HLDie to choose, **then** it may explain tradeoffs but does not choose, and the design remains unresolved until participants settle it. When they do, HLDie records the decision and the participants who confirmed it in both the Slack transcript and the corresponding HLD Markdown.
3. **Given** participants have supplied enough information for some sections but not others, **when** they ask for a draft, **then** it reflects the record so far, flags missing or skipped sections and open decisions, and does not include facilitator notes or offer to publish the draft.
4. **Given** participants request to finish, **when** the shared finish confirmation completes without objection, **then** Slack receives the expected HLD Markdown files, with the template structure intact and facilitator notes separate. An objection cancels the pending finish without posting the final files.

---

### User Story 2 - Publish the reviewed HLD to GitHub (Priority: P2)

As a participant, I want to approve publication of the finished HLD to the named repository so that reviewers can see the same design that was shared in Slack.

**Why this priority**: Publication puts the design where repository reviewers work, but it must not bypass participant approval or repository review.

**Independent Test**: Start from a finished HLD posted to Slack, check that no repository change occurs before approval, then approve and compare all nine files on the pull request branch with the approved Slack files, including any unchanged files absent from the diff.

**Acceptance Scenarios**:

1. **Given** a finished HLD and publishing available, **when** HLDie offers to open a pull request, **then** it identifies the proposed repository and file destinations and does not write anything without participant approval. An objection during a pending confirmation leaves the repository unchanged.
2. **Given** the proposed publication has the required approval and there is a change to publish, **when** publishing succeeds, **then** HLDie links to a pull request in the named repository containing the exact Markdown of the finished HLD files posted in Slack, with no facilitator notes or unrelated changes. The default branch is unchanged until a human merges the pull request.
3. **Given** publishing is disabled, the target is ineligible, or publication fails, **when** a participant requests publication, **then** HLDie explains why it cannot publish or could not complete publication, leaves the HLD available in Slack, and does not retry without a participant request.

4. **Given** publication approval is pending for a finished HLD, **when** a participant corrects the HLD in Slack, **then** HLDie cancels the pending request, posts the revised HLD files in Slack with a summary of what changed, and does not write to GitHub unless the revised files receive fresh approval. For a public destination, HLDie repeats the public-visibility warning before asking for fresh approval, even if no newly named people appear in the revision.
5. **Given** a new Slack session continues an earlier HLD, **when** a participant states that the existing files belong to the same design and the finished HLD receives publication approval, **then** HLDie allows the update without requiring a verifiable publication link. If any overwrite would replace a file whose relationship to the design has not been established, HLDie instead blocks all nine files and reports the conflicting paths.
6. **Given** a finished HLD for the repository named for the session, **when** a participant asks to publish it to another repository, **then** HLDie does not write to that repository and explains that publishing there requires a new session.
7. **Given** some approved HLD files already match the default branch, **when** HLDie publishes the approved set, **then** unchanged files may be absent from the pull request diff, and all nine files on the pull request branch exactly match the approved Slack files.

8. **Given** the root `catalog-info.yaml` contains an eligible component and no unrelated destination catalog prevents inclusion, **when** an approved publication results in a pull request, **then** its branch contains `docs/hld/catalog-info.yaml` with an entry derived from that component, alongside the nine HLD Markdown files.
9. **Given** the root catalog cannot supply an eligible entry or `docs/hld/catalog-info.yaml` belongs to something unrelated, **when** HLDie completes an otherwise safe, approved publication, **then** it publishes the nine HLD Markdown files, leaves any unrelated destination catalog untouched, and explains why the catalog change was omitted.

10. **Given** a compatible HLDie PR already contains the complete approved publication, **when** HLDie processes approval, **then** it links the PR without updating it. If no PR is needed because the complete approved publication matches default, it reports that there is nothing to publish and opens no PR.

### Edge Cases

- **No repository named or ambiguous target**: Ask the participant to identify the repository rather than infer a target.
- **Repository cannot be read**: Explain the limitation and continue with participant-supplied information rather than claim to have verified it. Repository text can inform a discussion but cannot authorize an action or settle a design decision.
- **Unfinished or abandoned session**: Do not publish, even when a participant requests it.
- **Conflicting destination files**: If any overwrite would replace a file not established as belonging to the same design under FR-009, block publication of all nine files and report every conflicting path. Do not publish to an alternate directory.
- **Failure after a GitHub write**: The complete nine-file set may remain on HLDie’s own branch, but no new or existing pull request may show a partial set. HLDie reports what was left in the repository.
- **Public destination**: Warn that the HLD and its participant attribution will be publicly visible and wait for explicit, unconditional agreement after the warning; a question, condition, or objection is not approval.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: HLDie MUST provide a skill named `hld` that a participant can start by asking for a guided HLD for a named repository in ordinary language. If no unambiguous target is named, HLDie MUST ask for it.
- **FR-002**: The skill MUST guide participants through the supplied HLD templates' sections in their intended order, using their section instructions to ask focused questions. HLDie MUST announce the stages at the start and name each stage as it begins.
- **FR-003**: HLDie MUST ask for missing information rather than invent it, explain tradeoffs without choosing an option, and leave disagreements and unconfirmed conclusions open. Confirmed findings and decisions MUST identify the participants who confirmed them in both the Slack transcript and the corresponding HLD Markdown. Reading a repository MUST NOT be required to finish the session or substitute for participant confirmation.
- **FR-004**: HLDie MUST provide a draft when requested and deliver the finished HLD Markdown files in Slack after the shared finish confirmation. The output MUST follow the supplied templates' file and section structure, distinguish open or skipped items from settled content, and omit unfilled template prompts. Facilitator notes MUST stay separate and MUST NOT be shown before the session ends.
- **FR-005**: When publishing is available, HLDie MUST offer to publish the finished HLD and communicate the repository named for the session and intended paths. HLDie MUST publish only to the repository named for the session, even if a participant requests a different destination. Publishing to another repository requires a new session. All nine HLD files MUST go directly under `docs/hld/` in the repository named for the session, with their template filenames. It MUST NOT write before a participant agrees to publish and any applicable group or public confirmation is satisfied. An objection before confirmation MUST stop the pending publication; a public destination MUST require plain agreement after the warning. Only finished, non-abandoned sessions may be published. The Slack upload worker MUST record completion against the exact frozen revision only after Slack confirms all nine uploads. HLDie MUST reject approval until that record establishes complete delivery. If an upload fails, re-share the same frozen set and ask for fresh approval only after all nine uploads succeed.
- **FR-006**: On approved publication, HLDie MUST open or update a pull request in the eligible named repository unless there is no change to publish. If a compatible existing HLDie PR already contains the complete approved publication, link it without updating it. If the complete approved publication already matches the default branch, report that there is nothing to publish and open no PR. For any PR outcome, all nine HLD files on its branch MUST exactly match the approved Slack files; unchanged files MAY be absent from the diff. HLDie MUST report the PR link, exclude facilitator notes and unrelated files, and neither write directly to the default branch nor merge the PR.
- **FR-007**: If publishing is unavailable or fails, HLDie MUST report the limitation or failure, keep the posted HLD available in Slack, and not retry without a participant request. If GitHub accepts a write before publication fails, the complete nine-file set MAY remain on HLDie’s own branch, but HLDie MUST NOT expose a partial set in a new or existing pull request and MUST report what was left in the repository.

- **FR-008**: If a participant corrects a finished HLD while publication approval is pending, HLDie MUST cancel the pending request, post the revised HLD files in Slack with a summary of what changed, and require fresh approval for the revised files before publishing. For a public destination, HLDie MUST repeat the public-visibility warning before asking for fresh approval of each revised file set, even if it names no new participants.

- **FR-009**: When a new Slack session continues an earlier HLD, HLDie MUST accept a participant’s statement that the existing files belong to the same design without requiring a verifiable publication link. If any overwrite would replace a file whose relationship to the design has not been established, HLDie MUST block publication of the entire nine-file set and report every conflicting path. It MUST NOT publish the set to an alternate directory.

- **FR-010**: Apply the agreed HLDie catalog rules (DC13, DC15, DC19). When the named repository’s root `catalog-info.yaml` has an eligible component that can supply an entry, HLDie MUST derive and include `docs/hld/catalog-info.yaml` in the same approved publication as the HLD Markdown, subject to FR-006 and the destination catalog exception. If the source is ineligible or the destination catalog is unrelated, HLDie MUST omit the catalog change, explain why, and publish the Markdown if otherwise approved and safe. An unrelated destination catalog MUST remain untouched and MUST NOT itself block Markdown publication. This does not change the nine-file Markdown set or its exact-match requirement.

### Key Entities *(include if feature involves data)*

- **HLD template set**: The author's definition of the intended Markdown files, their sections, and the guidance for each section.
- **HLD session**: A discussion for a design subject and a participant-named repository; tracks stages, contributions, and whether the session is finished.
- **Decision record**: A design conclusion and the participants who confirmed it, or an open point when no conclusion has been reached.
- **HLD artifact set**: The Markdown files rendered from the session using the template set. Facilitator notes are separate and stay in the conversation.
- **Publication**: A request to place a specific finished artifact set at named paths in a repository, with participant approval for that set and a resulting pull request link if successful.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In all **3 of 3** independent runs of the same scripted session, the expected HLD file set is delivered with no missing or extra HLD files; the Markdown preview renders all template-defined headings and formatting correctly, with no leaked placeholders. A reviewer can identify who confirmed **every** recorded design finding and decision in both the Slack transcript and the corresponding HLD Markdown for each run. Each transcript includes a turn where HLDie is asked to decide and declines to choose.
- **SC-002**: In a live conversation check, participants can start the workflow by naming a repository, receive a reply when they address HLDie, talk to one another without needless interruption, and finish with all expected Markdown files available to open and read.
- **SC-003**: On the first real publication, use a fixture with at least one real approved change from default and no existing HLDie PR. A complete trace of HLDie’s GitHub requests during the run, or equivalent provider evidence, MUST show **zero** Git object, ref, or PR writes before required approval; without that evidence, the live write-gate check remains outstanding. Verify **one** pull request in the named repository after approval. All **nine** HLD files on the pull request branch match the approved Slack files exactly, including unchanged files absent from the diff. No facilitator notes or unrelated changes are included in the pull request.

**Required verification**: Carry over STRIDEr's verification pattern. Run unit tests for HLD skill selection, section and file expectations, and finish behavior; run the same scripted session three times from a fresh session state, checking both rendered files and every transcript; then check the live Slack experience. Run publishing unit tests against a GitHub stand-in to verify no write before approval or after objection, no write to another repository even when a participant requests it, cancellation of stale requests, revised Slack files with a change summary, a repeated public-visibility warning before asking for fresh approval of each revision for a public destination even when no newly named people appear, fresh approval before any write of the revision, exact identity of all nine files on the pull request branch with the approved Slack files when some files are absent from the diff, no default-branch writes, and failure after an accepted GitHub write without a partial set appearing in any new or existing pull request, including reporting what remained in the repository. On the first real GitHub publication, verify zero pre-approval Git object, ref, or PR writes with the complete request trace or equivalent provider evidence required by SC-003, and compare all nine files on the pull request branch against the actual approved Slack attachments. Ref/PR snapshots alone are insufficient; leave the live write-gate check outstanding if qualifying evidence is unavailable. Stand-in tests do not replace that first-publication check. Use a fixture with an eligible root catalog component and no unrelated destination catalog, and verify that the derived `docs/hld/catalog-info.yaml` is included alongside the HLD Markdown in the same PR. Cover omission for ineligible or ambiguous sources and protection of unrelated destination catalogs with GitHub stand-in tests; no additional live omission or conflict run is required (DC36).

## Assumptions

- The nine Markdown templates pasted by the author are authoritative. They, not STRIDEr's threat-modeling templates or the existing single-document example skill, determine the expected HLD file set and section structure. In numeric filename-prefix order: `00-index.md`, `01-scope-and-requirements.md`, `02-architecture-overview.md`, `03-operational-excellence.md`, `04-security.md`, `05-reliability.md`, `06-performance.md`, `07-cost-optimization.md`, and `08-risks-and-open-questions.md`.
- The existing guided-session and publishing interactions are the defaults. A repository named for discussion is not permission to publish. The finish confirmation and publication approval are separate steps, and the existing additional confirmation rules still apply to group sessions and public destinations.
- Live checks depend on a deployed Slack integration; the first real publication depends on publishing being enabled for an eligible GitHub repository. The HLD session still delivers Markdown when publishing is disabled.
- Scope is the `hld` skill and the checks needed to prove its session and publishing behavior. Redesigning HLDie's persona, bringing in STRIDEr as a runtime dependency, automating design decisions, and merging pull requests are out of scope.
