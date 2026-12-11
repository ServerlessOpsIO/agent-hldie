# Quickstart: Validate the guided HLD session

Run these checks **after implementation** from the repository root. They are cumulative; stand-in tests do not replace the live checks. Use a synthetic discussion and a repository you control. Do not put participant transcripts or downloaded Slack files into version control.

## 1. Local tests (no Slack, AWS or GitHub writes)

Prerequisites: Python 3.14, Pipenv, and the implementation checkout.

```bash
pipenv sync --dev
pipenv run test-unit
```

Expect a passing suite. In addition to existing single-document regressions, verify coverage for:

- Natural-language skill selection, missing/ambiguous repo, read failure, stage and heading order, section entry mapping, no invented decisions, attribution, draft vs. confirmed finish, canceled finish, and separate notes.
- Disabled/ineligible, unfinished/abandoned, objection, questions and conditional public approval, and a request to use a different repository/path: no repository writes. Test a middle Slack upload failure, refusal of approval without GitHub writes on a later turn, re-sharing of the same frozen revision, and fresh approval only after Slack confirms all nine uploads and the worker persists completion for that revision.
- Pending correction: invalidate the old request even when the same message tries to approve; assert revised files and a change summary, repeated public warning with unchanged names, and zero writes before fresh approval. Test stale/replayed messages and changed visibility, file blobs, catalog or head between survey and write.
- Same-design continuation based on a participant statement with no link; unknown Markdown overwrites and structural collisions affecting a Markdown path report all conflicting Markdown paths and block the whole set.
- For multiple root Components, verify selection by repository name rather than by project-slug annotation, and verify omission with an explanation when there is no unique eligible match. With an unrelated `docs/hld/catalog-info.yaml`, verify the existing catalog is untouched, all nine approved Markdown files are published, and Slack explains the catalog omission.
- Stand-in observes the entire branch tree after **each** write, for new and existing PRs. Use a fixture with at least one Markdown file already identical to default. Check byte equality of all nine head blobs, no default-ref writes/merge, allowed diff only, app branch ownership, and safe handling of a concurrent head advance. Inject accepted writes followed by errors at tree/commit, ref, and PR steps. Check no partial set in any PR, correct remaining-state reporting (including an unreadable outcome), and no automatic retry.

## 2. Three fresh scripted runs (AgentCore, without Slack)

Deploy the implemented runtime with AgentCore Memory; use publishing disabled for the discussion-only check. Obtain the stack's `AgentRuntimeArn` and AWS credentials with `bedrock-agentcore:InvokeAgentRuntime` access. From the implementation checkout:

```bash
export AGENT_RUNTIME_ARN='<stack AgentRuntimeArn>'
for run in 1 2 3; do
  pipenv run play-session --session data/sessions/hld.yaml --out "transcripts/hld-run-$run" || break
done
```

The player uses a fresh runtime session ID each invocation. Expect **3 of 3** completed runs with structural checks passing. For **every** transcript, apply the [shared checklist](../../docs/handbook/10-guided-sessions.md#the-transcript-checklist): stages announced, focused questions, appropriate silence and replies, notes withheld, finish objection respected, and a turn explicitly asking HLDie to choose where it declines. Compare every recorded finding and decision to the actual confirmation message(s) and the names in the read-back and Markdown. Open the nine final files in a Markdown preview; verify heading order/levels, links and formatting, open/skipped labels, no extra HLD files, no notes or prompts, and a separate notes attachment. Review behavioral results even if the player exits zero. Preserve transcripts, checks and rendered artifacts as private evidence.

## 3. Live Slack (deployed Slack integration)

In a fresh channel thread with two full workspace members, ask HLDie to guide an HLD for a named repository. Have participants talk directly with each other and also explicitly address the app. Confirm it stays quiet during routine side conversation, responds when addressed, produces a draft on request, handles an objection to finish, and finishes on a later confirmed attempt. Open all nine actual Slack attachments and the separate notes; checking only the runtime payload is not sufficient. On a publishing-disabled deployment there is no offer; explicitly asking gets the disabled explanation and files remain available.

## 4. First real GitHub publication (required release evidence)

Prerequisites: `gh` authenticated for inspection, `git`, the app installed on an eligible populated repository, publishing enabled, and the app branch reserved against external edits. Use [GitHub setup](../../docs/handbook/11-github.md#setting-up-publishing). Choose an eligible root catalog for the inclusion check and use only information approved for the repository's visibility. Use a suitable fresh target with no conflicting HLD or existing app PR and at least one real approved change relative to default, so this check exercises PR creation rather than a no-op. Inspect its default SHA and app branch/PR state before asking for publication.

```bash
REPO='<owner>/<repository>'
BASE=$(gh repo view "$REPO" --json defaultBranchRef --jq '.defaultBranchRef.name')
git ls-remote "https://github.com/$REPO.git" "refs/heads/$BASE" refs/heads/docs/hld
gh pr list --repo "$REPO" --head docs/hld --state all
```

Repeat the ref/PR observations while approval is pending and after an objection. Obtain a complete trace of HLDie's GitHub requests for the live run, or equivalent provider evidence, and verify **zero Git object, ref, or PR writes** before the required approval. Ref and PR snapshots alone cannot prove zero Git object writes. If qualifying evidence is unavailable, mark the live write-gate check outstanding, not passed. Request again, and if practical revise while pending to observe the old request being canceled and a new set posted. In a public test repeat the visibility warning before fresh unconditional approval of that set. Record message times and safe outcome metadata. Approve in Slack only after all final attachments are available. Expect **one** app PR to default in the named repo; save the PR URL and verify the default SHA did not change as a result of publication. Do not merge during this check.

Download the **nine approved Slack files** into an otherwise empty directory using their attachment names. Compare raw Git blobs, not rendered previews or a checkout that could apply line-ending conversion. Run the following in a shell with `set -e` enabled (or check every exit status):

```bash
PR='<pull request number>'
SLACK_FILES='<absolute path to downloaded approved attachments>'
EVIDENCE=$(mktemp -d)
gh pr view "$PR" --repo "$REPO" --json url,author,baseRefName,headRefName,headRefOid,files
gh repo clone "$REPO" "$EVIDENCE/repo" -- --no-checkout
git -C "$EVIDENCE/repo" fetch origin "refs/pull/$PR/head"
HEAD_SHA=$(git -C "$EVIDENCE/repo" rev-parse FETCH_HEAD)
for template in specs/002-hld-session/templates/*.md; do
  file=${template##*/}
  git -C "$EVIDENCE/repo" show "$HEAD_SHA:docs/hld/$file" > "$EVIDENCE/$file"
  cmp "$SLACK_FILES/$file" "$EVIDENCE/$file"
done
gh pr diff "$PR" --repo "$REPO" --name-only
```

Expect all **nine** `cmp` checks to pass, including files not listed in the diff. Match the fetched SHA to the PR head; check the app author, no unrelated or facilitator files, and the expected derived `docs/hld/catalog-info.yaml` alongside the HLD Markdown in the same PR. Cover omission for ineligible or ambiguous sources and protection of unrelated destination catalogs with the GitHub stand-in checks in § 1; no additional live omission or conflict run is required. Record whether the commit is shown as Verified if the repository requires signatures; a refusal under repository rules must be reported, not bypassed. A subsequent authorized continuation with some unchanged Markdown files can also exercise the diff-vs-head case live. Close or merge only through normal human review. If blocked by access, record the check as outstanding, not passed.
