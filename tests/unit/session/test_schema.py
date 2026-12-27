"""Unit tests for reading a skill's session.yaml."""

import copy

import pytest
import yaml

import example
from common.session import schema as sch

GOOD = yaml.safe_load((example.SKILLS_DIR / example.SKILL / "session.yaml").read_text())


def changed(change):
    data = copy.deepcopy(GOOD)
    change(data)
    return data


def test_the_schema_holds_what_the_file_says():
    schema = sch.parse(GOOD)
    assert schema.subject == "system"
    assert schema.document_title == "Review" and schema.document_filename == "review"
    assert schema.method == "Checked by hand."
    assert schema.opening == ("you will not name findings",)
    assert schema.stage_names == ("scope", "parts", "findings", "rating", "plan", "report")
    assert schema.last_stage == "report" and schema.findings_after == "parts"
    assert list(schema.kinds) == ["scope_item", "part", "finding", "fix"]
    assert schema.stage("rating").fills == {"finding": ("level",)}
    assert schema.stage("plan").records == ("fix", "finding")


def test_what_is_left_out_is_given_a_default():
    part = sch.parse(GOOD).kinds["part"]
    assert part.singular == "part" and part.layout == sch.TABLE
    assert part.description == "Record one part a participant gave. Never one of your own."
    name, description = part.fields
    assert name.type == sch.TEXT and name.title == "Name" and name.required
    assert description.description == "Description." and not description.required
    assert sch.parse(GOOD).kinds["scope_item"].field("kind").type == sch.CHOICE


def test_an_identifier_leads_to_its_kind():
    schema = sch.parse(GOOD)
    assert schema.kind_of("F3").name == "finding"
    assert schema.kind_of("FX12").name == "fix"
    for identifier in ("Q1", "H2", "Z1", "F", "f1", "", None):
        assert schema.kind_of(identifier) is None


def test_a_kind_s_first_stage_is_found():
    schema = sch.parse(GOOD)
    assert schema.stage_of("finding").name == "findings"
    assert schema.stage_of("fix").name == "plan"


@pytest.mark.parametrize("change, problem", [
    (lambda d: d.pop("subject"), "subject"),
    (lambda d: d.pop("document"), "document"),
    (lambda d: d["document"].update(filename="My File"), "document.filename"),
    (lambda d: d.update(stages=d["stages"][:1]), "stages"),
    (lambda d: d["stages"].append({"name": "scope"}), "given twice"),
    (lambda d: d["stages"][0].update(name="Scope"), "stage's name"),
    (lambda d: d["stages"][0].update(records=["nothing"]), "stages.scope.records"),
    (lambda d: d["stages"][3].update(fills={"finding": ["nothing"]}), "nothing is not one of its fields"),
    (lambda d: d["stages"][3].update(fills={"nothing": ["level"]}), "not a kind of record"),
    (lambda d: d["stages"][0].update(colour="red"), "unknown setting colour"),
    (lambda d: d.update(findings_after="nowhere"), "findings_after"),
    (lambda d: d.update(opening="one sentence"), "opening"),
    (lambda d: d.update(extra=1), "unknown setting extra"),
    (lambda d: d["records"]["part"].pop("prefix"), "records.part.prefix"),
    (lambda d: d["records"]["part"].update(prefix="Q"), "are taken"),
    (lambda d: d["records"]["part"].update(prefix="F"), "used twice"),
    (lambda d: d["records"]["part"].update(layout="grid"), "records.part.layout"),
    (lambda d: d["records"]["part"].update(label="nothing"), "records.part.label"),
    (lambda d: d["records"]["part"].update(group_by="name"), "records.part.group_by"),
    (lambda d: d["records"]["part"]["fields"]["name"].update(required=False), "at least one field must be required"),
    (lambda d: d["records"]["part"]["fields"].update(id={}), "not 'id'"),
    (lambda d: d["records"]["part"]["fields"]["name"].update(type="number"), "fields.name.type"),
    (lambda d: d["records"]["part"]["fields"]["name"].update(to="part"), "only a ref"),
    (lambda d: d["records"]["finding"]["fields"]["part"].update(to="nothing"), "fields.part.to"),
    (lambda d: d["records"]["finding"]["fields"]["level"].update(choices=["one"]), "at least two"),
    (lambda d: d["records"]["finding"]["fields"]["level"].update(choices=["High", "low"]), "lower case"),
    (lambda d: d["records"].update(orphan={"prefix": "ZZ", "fields": {"text": {"required": True}}}),
     "records.orphan is recorded in no stage"),
])
def test_a_bad_file_is_refused_with_the_place(change, problem):
    with pytest.raises(sch.SchemaError, match=problem):
        sch.parse(changed(change))


def test_a_field_may_refer_to_a_kind_given_later():
    def swap(data):
        data["records"] = dict(reversed(list(data["records"].items())))
    assert list(sch.parse(changed(swap)).kinds) == ["fix", "finding", "part", "scope_item"]


def test_a_folder_without_the_file_or_with_bad_yaml_is_refused(tmp_path):
    with pytest.raises(sch.SchemaError, match="no session.yaml"):
        sch.load(tmp_path)
    (tmp_path / "session.yaml").write_text("stages: [", encoding="utf-8")
    with pytest.raises(sch.SchemaError, match="not valid YAML"):
        sch.load(tmp_path)
    (tmp_path / "session.yaml").write_text("- a list", encoding="utf-8")
    with pytest.raises(sch.SchemaError, match="mapping"):
        sch.load(tmp_path)


# --- the artifact-set profile (spec 002) -----------------------------------------

import shutil  # noqa: E402

import loader  # noqa: E402

HLD_DIR = loader.SKILLS_DIR / "hld"


@pytest.fixture
def hld_folder(tmp_path):
    target = tmp_path / "hld"
    shutil.copytree(HLD_DIR, target)
    return target


def hld_data():
    return yaml.safe_load((HLD_DIR / "session.yaml").read_text())


def hld_changed(change):
    data = hld_data()
    change(data)
    return data


def test_a_skill_without_a_profile_has_none():
    assert sch.parse(GOOD).artifacts is None


def test_the_profile_is_read_with_its_templates(hld_folder):
    schema = sch.load(hld_folder)
    profile = schema.artifacts
    assert profile.version and len(profile.files) == 9
    assert schema.kinds == {}
    slot = profile.slot("goals")
    assert (slot.level, slot.heading, slot.content) == (2, "Goals and Success", "entries")
    assert slot.guidance == "Enumerate the goals of this software and what success looks like."
    assert profile.slot("title").heading == sch.PROJECT_PLACEHOLDER + " HLD"


def test_template_headings_are_read_with_their_guidance():
    text = "# Title\n\n<!-- Say it. -->\n\n## Part\n\n<!-- More. -->\n\n### Sub\n"
    assert sch.template_headings(text) == [(1, "Title", "Say it."), (2, "Part", "More."), (3, "Sub", "")]


@pytest.mark.parametrize("text", ["No heading at all\n", "## Starts below the title\n",
                                  "# Title\n\nSome text that is not guidance.\n"])
def test_a_template_with_anything_but_headings_and_guidance_is_refused(text):
    with pytest.raises(sch.SchemaError):
        sch.template_headings(text)


@pytest.mark.parametrize("change, problem", [
    (lambda d: d["artifacts"].pop("files"), "artifacts.files"),
    (lambda d: d["artifacts"].update(version=""), "artifacts.version"),
    (lambda d: d["artifacts"].update(colour="red"), "unknown setting colour"),
    (lambda d: d["artifacts"].update(templates="../elsewhere"), "artifacts.templates"),
    (lambda d: d["artifacts"]["files"][1].update(name="../01-scope-and-requirements.md"), "name"),
    (lambda d: d["artifacts"]["files"][1].update(name="01-Scope.md"), "name"),
    (lambda d: d["artifacts"]["files"].reverse(), "order"),
    (lambda d: d["artifacts"]["files"].pop(4), "05-reliability.md"),
    (lambda d: d["artifacts"]["files"][2].update(stage="nowhere"), "stage"),
    (lambda d: d["artifacts"]["files"][2].update(stage=d["artifacts"]["files"][1]["stage"]), "stage"),
    (lambda d: d["artifacts"]["files"][1]["sections"][1].update(key="Goals"), "key"),
    (lambda d: d["artifacts"]["files"][1]["sections"][1].update(key="scope"), "twice"),
    (lambda d: d["artifacts"]["files"][1]["sections"][1].update(heading="## Goals"), "heading"),
    (lambda d: d["artifacts"]["files"][1]["sections"][1].update(heading="### Goals and Success"), "heading"),
    (lambda d: d["artifacts"]["files"][1]["sections"].pop(2), "01-scope-and-requirements.md"),
    (lambda d: d["artifacts"]["files"][1]["sections"].reverse(), "01-scope-and-requirements.md"),
    (lambda d: d["artifacts"]["files"][1]["sections"][1].update(content="table"), "content"),
    (lambda d: d["artifacts"]["files"][3]["sections"][0].update(content="contents"), "contents"),
])
def test_a_bad_profile_is_refused_with_the_place(hld_folder, change, problem):
    with pytest.raises(sch.SchemaError, match=problem):
        sch.parse(hld_changed(change), hld_folder)


def test_a_profile_needs_its_skill_s_folder():
    with pytest.raises(sch.SchemaError, match="templates"):
        sch.parse(hld_data(), None)


def test_a_template_file_that_is_not_in_the_profile_is_refused(hld_folder):
    (hld_folder / "templates" / "09-extra.md").write_text("# Extra\n", encoding="utf-8")
    with pytest.raises(sch.SchemaError, match="09-extra.md"):
        sch.load(hld_folder)
