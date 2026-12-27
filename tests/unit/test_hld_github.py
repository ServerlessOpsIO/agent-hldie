"""Contract tests for publishing an HLD to GitHub: specs/002-hld-session/contracts/github-publication.md.

GitHub is the stand-in in tests/unit/support/fake_github.py. Nothing here uses the network.
The plan is read without writing; the whole set is exposed on the app's branch in one ref
update; no pull request ever shows part of a set; a failure is reconciled by reading only.
"""

import pytest

import hld_example as hx
import publish
from common.github import hld as gh
from common.github.app import Failed
from fake_github import Clock, FakeGitHub, app_for, blob_sha

REPO = "shortener"
NAMES = list(hx.PROFILE.names)
PATHS = [f"docs/hld/{name}" for name in NAMES]
SOURCE_CATALOG = """\
apiVersion: backstage.io/v1alpha1
kind: Component
metadata:
  name: shortener
  annotations:
    github.com/project-slug: ExampleOrg/shortener
spec:
  type: service
  lifecycle: production
  owner: group:platform
  system: links
"""


@pytest.fixture
def hub():
    github = FakeGitHub()
    github.add(REPO)
    yield github
    github.check()


@pytest.fixture
def app(hub):
    return app_for(hub, Clock())


@pytest.fixture
def record():
    return hx.finished_record()


def approved(record):
    return {f"docs/hld/{f['name']}": f["markdown"] for f in record.current_revision()["files"]}


def plan(app, record, evidence=()):
    return publish.hld_plan(app.open(REPO), record, record.current_revision(), list(evidence))


def carry_out(app, record, found):
    return publish.hld_carry_out(app.open(REPO), found, record, record.current_revision(), "HLDie")


def head(hub, branch=gh.BRANCH):
    return hub.repos[REPO].files(branch)


def no_partial_set_was_ever_visible(hub, *complete_sets):
    """At every write, each open pull request's head held one whole approved set, never a mix."""
    allowed = [tuple(files.get(path) for path in PATHS) for files in complete_sets]
    for step in hub.ledger:
        for number, files in step["heads"].items():
            assert tuple(files.get(path) for path in PATHS) in allowed, (step["call"], number)


def assert_whole_set_at_head(hub, record):
    files = head(hub)
    for path, markdown in approved(record).items():
        assert files[path] == markdown, path


def writes_to_the_default_branch(hub):
    return [w for w in hub.writes() if "refs/heads/main" in w[1] or "/merge" in w[1]]


# --- reading: the plan, before any write --------------------------------------


def test_the_plan_is_made_by_reading_only(app, hub, record):
    found = plan(app, record)
    assert hub.writes() == []
    assert found.blocked == [] and found.repository == "ExampleOrg/shortener"
    assert sorted(found.files) == sorted(PATHS)
    assert found.catalog_text is None and "catalog-info.yaml" in found.catalog_omitted


def test_the_plan_is_pinned_to_exact_commits_and_has_a_fingerprint(app, hub, record):
    first, second = plan(app, record), plan(app, record)
    assert first.survey.base_sha == hub.repos[REPO].head("main")
    assert first.fingerprint == second.fingerprint
    hub.push(REPO, "main", {"src/app.py": "print(1)\n"})
    assert plan(app, record).fingerprint != first.fingerprint


def test_an_unknown_overwrite_blocks_the_whole_set_and_every_conflict_is_reported(app, hub, record):
    hub.push(REPO, "main", {PATHS[1]: "# Someone else's scope\n", PATHS[4]: "# Someone else's security\n"})
    found = plan(app, record)
    assert found.blocked == [PATHS[1], PATHS[4]]
    with pytest.raises(Failed):
        carry_out(app, record, found)
    assert hub.writes() == []


def test_a_participant_s_statement_covers_the_files_it_was_made_about_without_a_link(app, hub, record):
    hub.push(REPO, "main", {PATHS[1]: "# An earlier scope\n", PATHS[4]: "# An earlier security\n"})
    first = plan(app, record)
    evidence = publish.same_design_evidence(first, hx.ANA, 7, "m7", "Those are our earlier HLD files.")
    assert evidence["paths"] == {PATHS[1]: blob_sha("# An earlier scope\n"),
                                 PATHS[4]: blob_sha("# An earlier security\n")}
    assert plan(app, record, [evidence]).blocked == []

    hub.push(REPO, "main", {PATHS[4]: "# Changed again since the statement\n"})
    assert plan(app, record, [evidence]).blocked == [PATHS[4]]


def test_matching_bytes_are_not_an_overwrite(app, hub, record):
    hub.push(REPO, "main", {PATHS[0]: approved(record)[PATHS[0]]})
    assert plan(app, record).blocked == []


@pytest.mark.parametrize("obstacle", [
    {"docs": "a file where the folder is\n"},
    {"docs/hld": "a file where the folder is\n"},
])
def test_a_file_where_a_folder_must_be_blocks_every_path(app, hub, record, obstacle):
    hub.push(REPO, "main", obstacle)
    assert plan(app, record).blocked == PATHS


def test_a_link_or_a_folder_at_a_path_blocks_it(app, hub, record):
    hub.repos[REPO].modes[PATHS[2]] = "120000"
    hub.push(REPO, "main", {PATHS[2]: "../../elsewhere.md", PATHS[3] + "/inside.md": "a folder\n"})
    assert plan(app, record).blocked == [PATHS[2], PATHS[3]]


def test_a_branch_of_the_app_s_name_holding_someone_else_s_work_is_refused(app, hub, record):
    hub.push(REPO, gh.BRANCH, {"notes.md": "mine\n"}, author="a-person")
    with pytest.raises(Failed) as refused:
        plan(app, record)
    assert refused.value.reason == "branch_not_mine" and hub.writes() == []


def test_a_person_s_pull_request_from_the_app_s_branch_is_refused(app, hub, record):
    hub.push(REPO, gh.BRANCH, {"notes.md": "mine\n"}, author=hub.bot, verified=True)
    hub.open_pull(REPO, gh.BRANCH, user="a-person")
    with pytest.raises(Failed) as refused:
        plan(app, record)
    assert refused.value.reason == "branch_not_mine"


# --- writing: one complete tree, one ref update, then the pull request --------------


def test_a_new_pull_request_holds_all_nine_files_exactly_and_an_unchanged_one_is_absent_from_the_diff(
        app, hub, record):
    hub.push(REPO, "main", {PATHS[0]: approved(record)[PATHS[0]]})
    result = carry_out(app, record, plan(app, record))
    assert result.outcome == gh.OPENED and result.url.endswith("/pull/1")
    assert_whole_set_at_head(hub, record)
    [pull] = hub.open_pulls(REPO)
    assert pull["head"] == gh.BRANCH and pull["base"] == "main" and pull["user"] == hub.bot
    diff = sorted(p for p in set(head(hub)) | set(hub.repos[REPO].files("main"))
                  if head(hub).get(p) != hub.repos[REPO].files("main").get(p))
    assert diff == PATHS[1:]  # 00-index.md is already on the default branch, byte for byte
    assert writes_to_the_default_branch(hub) == []
    no_partial_set_was_ever_visible(hub, approved(record))


def test_the_writes_are_one_tree_one_commit_one_ref_and_one_pull_request(app, hub, record):
    carry_out(app, record, plan(app, record))
    assert [method + " " + path.split("/repos/ExampleOrg/shortener")[1] for method, path in hub.writes()] == [
        "POST /git/trees", "POST /git/commits", "POST /git/refs", "POST /pulls"]


def test_only_the_approved_paths_change(app, hub, record):
    hub.push(REPO, "main", {"src/app.py": "print(1)\n", "docs/other.md": "# Other\n"})
    carry_out(app, record, plan(app, record))
    main, branch = hub.repos[REPO].files("main"), head(hub)
    assert {p for p in set(main) | set(branch) if main.get(p) != branch.get(p)} == set(PATHS)


def test_an_open_pull_request_of_the_app_is_advanced_once_to_the_whole_new_set(app, hub, record):
    carry_out(app, record, plan(app, record))
    old = approved(record)
    record.next_turn()
    record.update_entry("E1", text="Links are far too long to share.")
    from common.session import render
    record.freeze_revision(render.artifact_files(record, "HLDie"), "E1 reworded.")
    hub.ledger.clear()
    result = carry_out(app, record, plan(app, record))
    assert result.outcome == gh.UPDATED and len(hub.open_pulls(REPO)) == 1
    assert_whole_set_at_head(hub, record)
    calls = [method + " " + path.split("/repos/ExampleOrg/shortener")[1] for method, path in hub.writes()]
    assert calls[-3:] == ["POST /git/trees", "POST /git/commits", "PATCH /git/refs/heads/docs/hld"]
    no_partial_set_was_ever_visible(hub, old, approved(record))


def test_an_existing_pull_request_already_holding_the_set_is_linked_without_writing(app, hub, record):
    carry_out(app, record, plan(app, record))
    written = len(hub.writes())
    result = carry_out(app, record, plan(app, record))
    assert result.outcome == gh.CURRENT and result.number == 1 and len(hub.writes()) == written


def test_nothing_to_publish_when_the_default_branch_already_holds_the_set(app, hub, record):
    hub.push(REPO, "main", approved(record))
    result = carry_out(app, record, plan(app, record))
    assert result.outcome == gh.NO_CHANGE and result.url is None
    assert hub.writes() == [] and hub.open_pulls(REPO) == []


def test_a_default_branch_that_moved_on_since_the_plan_is_drift_and_nothing_is_written(app, hub, record):
    found = plan(app, record)
    hub.push(REPO, "main", {"src/app.py": "print(2)\n"})
    with pytest.raises(Failed) as stopped:
        carry_out(app, record, found)
    assert stopped.value.reason == "changed" and hub.writes() == []


def test_drift_between_staging_and_exposure_exposes_nothing(app, hub, record):
    found = plan(app, record)
    hub.before("POST /repos/ExampleOrg/shortener/git/commits",
               lambda: hub.push(REPO, "main", {"src/app.py": "print(3)\n"}))
    with pytest.raises(gh.Incomplete) as stopped:
        carry_out(app, record, found)
    assert (stopped.value.branch, stopped.value.pull) == ("unchanged", "none")
    assert gh.BRANCH not in hub.repos[REPO].branches and hub.open_pulls(REPO) == []


def test_a_concurrent_advance_of_the_app_s_branch_is_not_overwritten(app, hub, record):
    carry_out(app, record, plan(app, record))
    old = approved(record)
    record.next_turn()
    record.update_entry("E1", text="Links are far too long.")
    from common.session import render
    record.freeze_revision(render.artifact_files(record, "HLDie"), "E1 reworded.")
    found = plan(app, record)
    before = hub.repos[REPO].head(gh.BRANCH)
    hub.before("PATCH /repos/ExampleOrg/shortener/git/refs",
               lambda: hub.push(REPO, gh.BRANCH, {"late.md": "x\n"}, author=hub.bot, verified=True))
    with pytest.raises(gh.Incomplete) as stopped:
        carry_out(app, record, found)
    assert stopped.value.branch in ("unchanged", "unknown")
    assert hub.repos[REPO].head(gh.BRANCH) != before  # the other writer's commit stands
    assert "late.md" in head(hub)
    no_partial_set_was_ever_visible(hub, old, approved(record))


# --- failures after an accepted write: no partial set, an honest report, no retry ----------


@pytest.mark.parametrize("step, branch, pull", [
    ("POST /repos/ExampleOrg/shortener/git/trees", "unchanged", "none"),
    ("POST /repos/ExampleOrg/shortener/git/commits", "unchanged", "none"),
    ("POST /repos/ExampleOrg/shortener/git/refs", "complete", "none"),
    ("POST /repos/ExampleOrg/shortener/pulls", "complete", "open"),
])
def test_an_accepted_write_whose_answer_is_lost_is_reconciled_by_reading(app, hub, record, step, branch, pull):
    hub.fail(502, on=step, accepted=True)
    with pytest.raises(gh.Incomplete) as stopped:
        carry_out(app, record, plan(app, record))
    assert (stopped.value.branch, stopped.value.pull) == (branch, pull)
    no_partial_set_was_ever_visible(hub, approved(record))
    if branch == "complete":
        assert_whole_set_at_head(hub, record)
    writes = [m + " " + p for m, p in hub.writes()]
    assert len(writes) == len(set(writes))  # nothing was tried twice
    assert writes_to_the_default_branch(hub) == []


def test_a_write_that_times_out_is_reconciled_and_not_repeated(app, hub, record):
    hub.fail(on="POST /repos/ExampleOrg/shortener/git/refs", timeout=True, accepted=True)
    with pytest.raises(gh.Incomplete) as stopped:
        carry_out(app, record, plan(app, record))
    assert stopped.value.branch == "complete" and stopped.value.pull == "none"
    assert [m for m, p in hub.writes() if p.endswith("/git/refs")] == ["POST"]


def test_a_reconciliation_that_cannot_read_says_it_does_not_know(app, hub, record):
    hub.fail(502, on="POST /repos/ExampleOrg/shortener/git/refs", accepted=True)
    hub.before("POST /repos/ExampleOrg/shortener/git/refs",
               lambda: hub.fail(503, on="GET /repos/ExampleOrg/shortener/git/ref/heads/docs/hld"))
    with pytest.raises(gh.Incomplete) as stopped:
        carry_out(app, record, plan(app, record))
    assert stopped.value.branch == "unknown"


def test_a_failure_before_any_object_was_accepted_changes_nothing(app, hub, record):
    hub.fail(503, on="POST /repos/ExampleOrg/shortener/git/trees")
    with pytest.raises(gh.Incomplete) as stopped:
        carry_out(app, record, plan(app, record))
    assert (stopped.value.branch, stopped.value.pull) == ("unchanged", "none")
    assert gh.BRANCH not in hub.repos[REPO].branches


def test_a_failed_update_never_shows_an_open_pull_request_a_partial_set(app, hub, record):
    carry_out(app, record, plan(app, record))
    old = approved(record)
    from common.session import render
    record.next_turn()
    record.update_entry("E1", text="Links are far too long.")
    record.freeze_revision(render.artifact_files(record, "HLDie"), "E1 reworded.")
    hub.ledger.clear()
    hub.fail(502, on="PATCH /repos/ExampleOrg/shortener/git/refs", accepted=True)
    with pytest.raises(gh.Incomplete) as stopped:
        carry_out(app, record, plan(app, record))
    assert stopped.value.branch == "complete" and stopped.value.pull == "open"
    no_partial_set_was_ever_visible(hub, old, approved(record))
    assert_whole_set_at_head(hub, record)


# --- the catalog entry, in the same change --------------------------------------------


def test_an_eligible_root_component_adds_a_derived_catalog_entry_to_the_same_pull_request(app, hub, record):
    hub.push(REPO, "main", {"catalog-info.yaml": SOURCE_CATALOG})
    found = plan(app, record)
    assert found.catalog_path == "docs/hld/catalog-info.yaml" and found.catalog_text
    carry_out(app, record, found)
    assert head(hub)["docs/hld/catalog-info.yaml"] == found.catalog_text
    assert_whole_set_at_head(hub, record)


def test_an_unrelated_destination_catalog_is_left_alone_and_the_markdown_still_published(app, hub, record):
    unrelated = "apiVersion: backstage.io/v1alpha1\nkind: API\nmetadata:\n  name: something-else\n"
    hub.push(REPO, "main", {"catalog-info.yaml": SOURCE_CATALOG, "docs/hld/catalog-info.yaml": unrelated})
    found = plan(app, record)
    assert found.blocked == [] and found.catalog_text is None
    assert "already holds" in found.catalog_omitted
    carry_out(app, record, found)
    assert head(hub)["docs/hld/catalog-info.yaml"] == unrelated
    assert_whole_set_at_head(hub, record)


def test_a_read_failure_of_the_root_catalog_is_not_taken_for_its_absence(app, hub, record):
    hub.push(REPO, "main", {"catalog-info.yaml": SOURCE_CATALOG})
    hub.fail(503, on="GET /repos/ExampleOrg/shortener/git/blobs/")
    with pytest.raises(Failed) as stopped:
        plan(app, record)
    assert stopped.value.reason == "unavailable"


def test_a_catalog_proposed_earlier_and_now_omitted_leaves_the_diff_without_deleting_the_default_s(
        app, hub, record):
    hub.push(REPO, "main", {"catalog-info.yaml": SOURCE_CATALOG})
    carry_out(app, record, plan(app, record))
    assert "docs/hld/catalog-info.yaml" in head(hub)
    hub.push(REPO, "main", {"catalog-info.yaml": "kind: Component\nmetadata: {}\n"})  # no longer eligible
    from common.session import render
    record.next_turn()
    record.update_entry("E1", text="Links are far too long.")
    record.freeze_revision(render.artifact_files(record, "HLDie"), "E1 reworded.")
    found = plan(app, record)
    assert found.catalog_text is None
    carry_out(app, record, found)
    assert "docs/hld/catalog-info.yaml" not in head(hub)
    assert "catalog-info.yaml" in head(hub)  # the default branch's own catalog is untouched


# --- the time allowed ----------------------------------------------------------------


@pytest.mark.parametrize("seconds_per_call", [2, 3, 4, 6])
def test_a_slow_github_runs_out_of_time_without_exposing_part_of_a_set(hub, record, seconds_per_call):
    clock = Clock()
    app = app_for(hub, clock)
    answer = hub.send

    def slow(*args, **kwargs):
        clock.now += seconds_per_call
        return answer(*args, **kwargs)
    app.send = slow
    try:
        found = plan(app, record)
        carry_out(app, record, found)
    except (Failed, gh.Incomplete):
        pass
    no_partial_set_was_ever_visible(hub, approved(record))
    if gh.BRANCH in hub.repos[REPO].branches:
        assert_whole_set_at_head(hub, record)
    assert writes_to_the_default_branch(hub) == []


def test_writes_are_made_one_at_a_time_a_second_apart(app, hub, record):
    clock = app.clock
    carry_out(app, record, plan(app, record))
    assert clock.slept and all(s <= 1 for s in clock.slept)
