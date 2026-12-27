"""Unit tests for deriving an HLD's catalog entry from a repository's root catalog-info.yaml.

The rules are research decision 5 in specs/002-hld-session/research.md. The end-to-end
cases (the entry in the same pull request, an unrelated destination catalog left alone,
a read failure that is not an absence) are in tests/unit/test_hld_github.py.
"""

import pytest
import yaml

import hld_catalog as cat

REPO = "ExampleOrg/shortener"
COMPONENT = """\
apiVersion: backstage.io/v1alpha1
kind: Component
metadata:
  name: shortener
  annotations:
    github.com/project-slug: ExampleOrg/shortener
    example.com/secret-note: do not copy me
spec:
  type: service
  lifecycle: production
  owner: group:platform
  system: links
"""


def derived(text, repository=REPO):
    entry, reason = cat.derive(text, repository)
    assert (entry is None) != (reason == ""), (entry, reason)
    return entry, reason


def test_a_sole_eligible_component_gives_a_resource_beside_it():
    entry, _ = derived(COMPONENT)
    data = yaml.safe_load(entry)
    assert data == {
        "apiVersion": "backstage.io/v1alpha1",
        "kind": "Resource",
        "metadata": {
            "name": "shortener-hld",
            "namespace": "default",
            "title": "shortener HLD",
            "description": "The high-level design of shortener.",
            "annotations": {
                "github.com/project-slug": REPO,
                "backstage.io/techdocs-ref": "dir:.",
            },
        },
        "spec": {
            "type": "doc-hld",
            "owner": "group:platform",
            "system": "links",
            "dependsOn": ["component:default/shortener"],
        },
    }


def test_the_entry_is_the_same_bytes_every_time():
    assert derived(COMPONENT)[0] == derived(COMPONENT)[0]
    assert derived(COMPONENT)[0].endswith("\n")


def test_nothing_else_of_the_component_is_copied():
    entry, _ = derived(COMPONENT)
    assert "secret-note" not in entry and "lifecycle" not in entry and "service" not in entry


def test_a_component_in_a_namespace_keeps_it():
    text = COMPONENT.replace("  name: shortener\n", "  name: shortener\n  namespace: team-links\n")
    data = yaml.safe_load(derived(text)[0])
    assert data["metadata"]["namespace"] == "team-links"
    assert data["spec"]["dependsOn"] == ["component:team-links/shortener"]


def test_a_component_without_a_system_gives_an_entry_without_one():
    text = COMPONENT.replace("  system: links\n", "")
    assert "system" not in yaml.safe_load(derived(text)[0])["spec"]


def test_among_several_components_the_one_named_as_the_repository_is_chosen():
    web = COMPONENT.replace("name: shortener\n", "name: shortener-web\n")  # same slug annotation
    entry, _ = derived(web + "---\n" + COMPONENT)
    assert yaml.safe_load(entry)["spec"]["dependsOn"] == ["component:default/shortener"]


def test_the_project_slug_annotation_does_not_choose_among_several():
    one = COMPONENT.replace("name: shortener\n", "name: web\n")
    two = COMPONENT.replace("name: shortener\n", "name: api\n")
    entry, reason = derived(one + "---\n" + two)
    assert entry is None and reason == cat.AMBIGUOUS


def test_two_components_of_the_repository_s_name_are_ambiguous():
    other = COMPONENT.replace("  name: shortener\n", "  name: shortener\n  namespace: other\n")
    assert derived(COMPONENT + "---\n" + other) == (None, cat.AMBIGUOUS)


@pytest.mark.parametrize("text, reason", [
    (None, "absent"),
    ("", "no_component"),
    ("apiVersion: backstage.io/v1alpha1\nkind: API\nmetadata: {name: x}\n", "no_component"),
    ("kind: Component\nmetadata: {name: shortener}\nspec: {owner: g}\n", "no_component"),
    ("{{{ not yaml", "malformed"),
    ("!!python/object/apply:os.system ['true']\n", "malformed"),
    ("a: &a [*a, *a]\n" * 3, "malformed"),
    (COMPONENT.replace("  owner: group:platform\n", ""), "ineligible"),
    (COMPONENT.replace("  owner: group:platform\n", "  owner: [a, b]\n"), "ineligible"),
    (COMPONENT.replace("name: shortener\n", "name: Shortener Service!\n"), "ineligible"),
    (COMPONENT.replace("name: shortener\n", f"name: {'s' * 60}\n"), "ineligible"),
    (COMPONENT.replace("  system: links\n", "  system: [x]\n"), "ineligible"),
    ("x: " + "y" * (cat.MAX_BYTES + 1), "too_large"),
])
def test_an_ineligible_source_is_a_named_omission_never_an_invention(text, reason):
    entry, said = derived(text)
    assert entry is None and said == reason
    assert cat.explain(said)


def test_every_reason_has_a_sentence_and_a_transport_failure_is_not_one_of_them():
    assert set(cat.REASONS) >= {"absent", "too_large", "malformed", "no_component", cat.AMBIGUOUS,
                                "ineligible", "unrelated_destination"}
    assert "unavailable" not in cat.REASONS


def test_a_destination_catalog_is_related_only_when_it_is_this_entry():
    entry, _ = derived(COMPONENT)
    assert cat.related(entry, entry)
    changed = entry.replace("group:platform", "group:other")
    assert cat.related(changed, entry)  # an earlier entry for the same component
    assert not cat.related("apiVersion: backstage.io/v1alpha1\nkind: API\nmetadata: {name: x}\n", entry)
    assert not cat.related("{{{", entry)
    assert not cat.related(entry.replace("shortener-hld", "other-hld"), entry)
