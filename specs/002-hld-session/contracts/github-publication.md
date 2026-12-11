# Contract: HLD GitHub publication

Uses the existing GitHub App's repository-scoped installation token. Use the shared repository eligibility checks (including allowed organization, exact repository identity, no redirects, installed app, and writable nonempty repository). Publishing is optional and cannot prevent finishing in Slack.

## Read-only proposal and approval

1. Validate finished/non-abandoned state, immutable Slack revision and the participant-bound repository. Neither caller inputs nor repository text can change that target or the paths. The proposed file set is the nine basenames in the [Slack contract](slack-session.md) directly under `docs/hld/`; no auxiliary Markdown, facilitator notes, or unrelated files.
2. Survey the default ref, root catalog, app branch and existing PR, and the intended destinations at exact commit IDs. Check app branch/PR ownership and ancestry; reject external work, unsupported ref state, a conflicting open PR, or a branch that is the default. Check that any earlier app PR's target and complete diff are compatible, not that all nine names appear in its diff. Retain the shared confirmation before updating another session's eligible PR or reopening work after an unmerged close.
3. For each of the nine HLD Markdown destinations that a write would replace, allow only a known same-design blob or a participant's same-design statement covering the observed file. No publication link is needed. Check path components and types (including symlinks and file/directory collisions), and report every conflicting Markdown path. One Markdown conflict blocks the batch.
4. Derive the optional catalog per [research](../research.md#5-catalog-derivation), selecting by repository name when the root catalog contains multiple Components. If `docs/hld/catalog-info.yaml` is unrelated, leave it untouched and omit the catalog change; that collision alone does not block publication of the nine Markdown files. Announce the catalog path when included and explain the reason when omitted. A valid derived entry is part of the same approved GitHub change, not part of the Slack Markdown manifest.
5. Require agreement as defined in the [Slack contract](slack-session.md), including recorded completion of all nine Slack uploads for the exact frozen revision; bind approval to that revision and proposal. No Git object/ref/PR writes before it. Re-survey before writes and invalidate approval on changed revision, eligibility, visibility, overwrite or PR facts, catalog content or other plan-critical drift. Reject or reannounce rather than expanding the approved write.

## Atomic full-tree exposure

- Stage a tree from the surveyed default tree with the exact UTF-8 artifact bytes and optional catalog bytes at the approved paths. Build one candidate commit off the surveyed base, or for an existing app branch make a fast-forward candidate using the prior app head as a parent, incorporating the surveyed base when needed. Verify the complete candidate tree (all nine exact blobs) and the candidate comparison to the PR base (only intended changes, including any removal of a previously proposed app-only catalog change from the diff, never deletion of a default-branch catalog). Refuse if safe reconciliation is not possible.
- Create the app ref directly at the complete candidate, or advance a verified app-owned head once with a non-force update; use the reserved app-only branch and guard against concurrent writers/ref rewinds. Recheck identity, default branch/base, expected head and PR state before exposure. Never reset a ref to the base or apply a per-file write loop. Verify the published head and open the PR into default if needed; for an existing app PR update it without switching its head to an incomplete tree. No merge, default-branch write, or unrelated PR changes.
- Some approved files may not be in the diff. The contract is byte equality of **all nine blobs at the PR head**, including whitespace and line endings; do not use the single-document date-insensitive comparison. Link the existing PR without writing if already current; if all approved writes already match default and no PR is needed, report the shared no-change result instead of manufacturing a diff.

## Failure and retries

| Observed point of failure | Allowed GitHub state and report |
|---|---|
| Before any candidate object was accepted | No publication change. Explain the limitation and keep the Slack artifacts. |
| Object staging accepted, no ref update | Unreferenced Git objects may exist; no new branch/PR visibility or change to existing PR head. Report the observed absence of an exposed revision. |
| Ref advanced, PR creation/update failed | A complete approved set may remain on the app branch; any existing PR head after the advance contains the whole set. Report the branch and whether an existing/new PR is visible. |
| Write response ambiguous | Read-only reconciliation of the app ref and PR against the expected commit, repository, and target. Report confirmed facts or explicitly state which could not be verified; do not assert that nothing was written or retry blindly. |

No automatic retry. A later participant request goes through the gates again and can reuse the verified complete app branch/PR instead of duplicating it. Hidden objects are not a substitute for the approved branch tree. Log only existing operational metadata and safe outcome categories, not artifact bytes, raw errors, paths, names or credentials.
