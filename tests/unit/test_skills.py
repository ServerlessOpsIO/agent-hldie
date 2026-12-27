"""Unit tests for the agent's skills and for how a skill is loaded.

The first part runs against every skill in src/agent/skills, whatever they are,
so it keeps passing when a skill is added, changed or replaced, and fails when
one is malformed. A new project has no skills, and then those tests have nothing
to run against. Add tests of your own skill's content at the end.
"""

import re
import shutil

import pytest

import example
import loader
import prompt
from common.session import record as rec
from common.session import tools

SKILLS = sorted(loader.SKILLS)
TOOL_NAME = re.compile(r"`((?:add|update)_[a-z0-9_]+)`")


def tool_names(skill):
    """Every tool a session of the skill can be offered."""
    made = [name for kind in skill.schema.kinds for name in (tools.add_tool(kind), tools.update_tool(kind))]
    return set(tools.STATIC_TOOLS) | set(tools.REPOSITORY_TOOLS) | set(made)


# --- every skill the agent has ------------------------------------------------


def test_an_agent_may_have_no_skills(tmp_path):
    """A new project has none: it is a conversational agent that follows its persona."""
    assert loader.load_skills(tmp_path) == {}
    assert loader.load_skills(tmp_path / "missing") == {}
    (tmp_path / "README.md").write_text("Not a skill.", encoding="utf-8")
    assert loader.load_skills(tmp_path) == {}


@pytest.mark.parametrize("name", SKILLS)
def test_a_skill_is_whole(name):
    skill = loader.SKILLS[name]
    assert skill.name == name == skill.path.name
    assert skill.description and skill.instructions.startswith("# ")
    assert len(skill.stages) >= 2
    for stage in skill.stages:
        assert skill.reference(stage).startswith("# Stage:"), stage


@pytest.mark.parametrize("name", SKILLS)
def test_a_skill_names_only_tools_that_exist(name):
    skill = loader.SKILLS[name]
    texts = {"SKILL.md": skill.instructions}
    texts.update({f"references/{stage}.md": skill.reference(stage) for stage in skill.stages})
    for where, text in texts.items():
        unknown = set(TOOL_NAME.findall(text)) - tool_names(skill)
        assert not unknown, f"{where} names {sorted(unknown)}, which the skill's session.yaml does not make"


@pytest.mark.parametrize("name", SKILLS)
def test_a_stage_s_reference_names_only_tools_offered_in_that_stage(name):
    skill = loader.SKILLS[name]
    every = {tool for kind in skill.schema.kinds for tool in (tools.add_tool(kind), tools.update_tool(kind))}
    for stage in skill.schema.stages:
        offered = {tool for kind in stage.records for tool in (tools.add_tool(kind), tools.update_tool(kind))}
        offered |= {tools.update_tool(kind) for kind in stage.fills}
        named = set(TOOL_NAME.findall(skill.reference(stage.name))) & every
        assert named <= offered, f"references/{stage.name}.md names {sorted(named - offered)}"


@pytest.mark.parametrize("name", SKILLS)
def test_a_skill_does_not_say_who_the_agent_is(name):
    skill = loader.SKILLS[name]
    assert prompt.AGENT_NAME not in skill.instructions


def test_the_shared_guide_names_only_tools_that_exist():
    known = set(tools.STATIC_TOOLS) | set(tools.REPOSITORY_TOOLS)
    words = set(rec.NOTE_KINDS) | set(rec.FINDING_KINDS) | set(rec.CHANGES)
    named = set(re.findall(r"`([a-z]+_[a-z_]+)`", prompt.GUIDE)) - words
    assert named <= known, sorted(named - known)


# --- how a skill is loaded ----------------------------------------------------


@pytest.fixture
def copy(tmp_path):
    """A copy of the tests' skills folder that a test may damage."""
    target = tmp_path / "skills"
    shutil.copytree(example.SKILLS_DIR, target)
    return target


def test_a_skill_loads_with_its_schema_and_its_stages(copy):
    skill = loader.load_skills(copy)[example.SKILL]
    assert skill.stages == ("scope", "parts", "findings", "rating", "plan", "report")
    assert skill.schema.document_title == "Review"
    assert skill.description == "A skill the unit tests use. It reviews a system in six stages."
    assert skill.reference("rating") == "# Stage: rating\n\nThe guidance for the rating stage."


@pytest.mark.parametrize("stage", ["scope", "report"])
def test_removing_a_stage_s_reference_stops_the_agent_starting(copy, stage):
    (copy / example.SKILL / "references" / f"{stage}.md").unlink()
    with pytest.raises(loader.SkillError, match=f"no references/{stage}.md"):
        loader.load_skills(copy)


def test_a_skill_without_a_session_file_does_not_load(copy):
    (copy / example.SKILL / "session.yaml").unlink()
    with pytest.raises(loader.SkillError, match="session.yaml: no session.yaml"):
        loader.load_skills(copy)


def test_a_bad_session_file_says_where(copy):
    path = copy / example.SKILL / "session.yaml"
    path.write_text(path.read_text().replace("prefix: FX", "prefix: F"), encoding="utf-8")
    with pytest.raises(loader.SkillError, match="test-review: session.yaml: records.fix.prefix: F is used twice"):
        loader.load_skills(copy)


def test_a_skill_without_its_source_does_not_load(copy):
    (copy / example.SKILL / "SOURCE.md").unlink()
    with pytest.raises(loader.SkillError, match="SOURCE.md"):
        loader.load_skills(copy)


def test_a_source_that_names_no_licence_does_not_load(copy):
    (copy / example.SKILL / "SOURCE.md").write_text("# Source\n\nWritten here.\n", encoding="utf-8")
    with pytest.raises(loader.SkillError, match="names no licence"):
        loader.load_skills(copy)


@pytest.mark.parametrize("content", ["", "no front matter here", "---\nname: test-review\n---\n"])
def test_a_malformed_skill_file_does_not_load(copy, content):
    (copy / example.SKILL / "SKILL.md").write_text(content, encoding="utf-8")
    with pytest.raises(loader.SkillError):
        loader.load_skills(copy)


def test_a_skill_whose_name_is_not_its_folder_s_does_not_load(copy):
    (copy / example.SKILL).rename(copy / "another-name")
    with pytest.raises(loader.SkillError):
        loader.load_skills(copy)


def test_folders_that_begin_with_a_dot_or_an_underscore_are_not_skills(copy):
    (copy / "_drafts").mkdir()
    (copy / ".hidden").mkdir()
    assert list(loader.load_skills(copy)) == [example.SKILL]


# --- this agent's own skills --------------------------------------------------
# Tests of what your skills must say go here: one for each rule a skill must keep,
# looking for a phrase, so that a rule cannot be edited out unnoticed. For example:
#
#     def test_my_skill_keeps_the_work_with_the_participants():
#         skill = loader.SKILLS["my-skill"]
#         assert "DO NOT propose an option" in skill.instructions


# --- the hld skill (spec 002: FR-001, FR-002) -----------------------------------

AUTHOR_TEMPLATES = loader.SKILLS_DIR.parents[2] / "specs" / "002-hld-session" / "templates"
HLD_FILES = (
    "00-index.md", "01-scope-and-requirements.md", "02-architecture-overview.md",
    "03-operational-excellence.md", "04-security.md", "05-reliability.md", "06-performance.md",
    "07-cost-optimization.md", "08-risks-and-open-questions.md",
)


def hld():
    return loader.SKILLS["hld"]


def test_the_hld_skill_is_chosen_for_a_high_level_design_in_ordinary_words():
    skill = hld()
    words = skill.description.lower()
    assert "high-level design" in words and "hld" in words and "repository" in words
    section = prompt._skills_section(loader.SKILLS)
    assert "- **hld**:" in section


def test_the_hld_skill_carries_the_author_s_nine_templates_unchanged():
    packaged = hld().path / "templates"
    assert sorted(p.name for p in packaged.iterdir()) == sorted(p.name for p in AUTHOR_TEMPLATES.iterdir())
    for name in HLD_FILES:
        assert (packaged / name).read_bytes() == (AUTHOR_TEMPLATES / name).read_bytes(), name


def test_the_hld_files_follow_their_numeric_prefixes_and_a_final_review_follows():
    profile = hld().artifacts
    assert profile.names == HLD_FILES
    stages = hld().stages
    assert len(stages) == 10
    assert tuple(f.stage for f in profile.files) == stages[:-1]
    assert hld().schema.last_stage == stages[-1] == "review"
    assert profile.file_for_stage("review") is None


def test_each_file_s_sections_are_its_template_s_headings_in_order():
    from common.session import schema as sch

    for spec in hld().artifacts.files:
        template = (AUTHOR_TEMPLATES / spec.name).read_text(encoding="utf-8")
        headings = [(level, text) for level, text, _ in sch.template_headings(template)]
        assert [(slot.level, slot.heading) for slot in spec.slots] == headings, spec.name
        # The opening slot is the title's own: its guidance is the comment under the title.
        assert spec.slots[0].level == 1


def test_the_opening_and_index_slots_are_kept():
    profile = hld().artifacts
    index = profile.file("00-index.md")
    assert [slot.content for slot in index.slots] == ["none", "contents", "entries"]
    assert profile.slot("scope").guidance.startswith("Detail the scope and requirements")
    assert profile.file_of("functional").name == "01-scope-and-requirements.md"
    assert "risks" in profile.content_keys and "contents" not in profile.content_keys


def test_every_hld_stage_has_guidance_that_names_its_sections():
    profile = hld().artifacts
    for spec in profile.files:
        reference = hld().reference(spec.stage)
        assert reference.startswith("# Stage:")
        for slot in spec.slots:
            if slot.content == "entries":
                assert f"`{slot.key}`" in reference, (spec.stage, slot.key)


def test_the_hld_skill_keeps_the_decisions_with_the_participants():
    instructions = hld().instructions
    assert "DO NOT choose" in instructions
    assert "confirm_entry" in instructions
    assert "repository" in instructions.lower()
    assert "Announce the stages" in instructions


def test_a_skill_without_a_profile_loads_as_it_always_did(copy):
    skill = loader.load_skills(copy)[example.SKILL]
    assert skill.artifacts is None and skill.schema.artifacts is None


@pytest.fixture
def hld_copy(tmp_path):
    """A copy of the hld skill that a test may damage."""
    target = tmp_path / "skills"
    shutil.copytree(hld().path, target / "hld")
    return target / "hld"


def test_a_missing_template_stops_the_agent_starting(hld_copy):
    (hld_copy / "templates" / "05-reliability.md").unlink()
    with pytest.raises(loader.SkillError, match="05-reliability.md"):
        loader.load_skills(hld_copy.parent)


def test_a_changed_template_heading_stops_the_agent_starting(hld_copy):
    path = hld_copy / "templates" / "06-performance.md"
    path.write_text(path.read_text().replace("## Scaling", "## Scale"), encoding="utf-8")
    with pytest.raises(loader.SkillError, match="06-performance.md"):
        loader.load_skills(hld_copy.parent)


def test_a_template_reached_through_a_link_is_refused(hld_copy, tmp_path):
    path = hld_copy / "templates" / "07-cost-optimization.md"
    outside = tmp_path / "elsewhere.md"
    outside.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(outside)
    with pytest.raises(loader.SkillError, match="07-cost-optimization.md"):
        loader.load_skills(hld_copy.parent)
