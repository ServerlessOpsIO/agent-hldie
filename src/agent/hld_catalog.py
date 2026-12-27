"""The catalog entry published beside an HLD: derived from the repository's own root catalog.

Research decision 5 (specs/002-hld-session/research.md) gives the rules:

- The root catalog-info.yaml is read at the exact default-branch commit the publication
  plan is pinned to, and parsed safely and within bounds: plain YAML only, no tags that
  run anything, no aliases, a limited size and a limited number of documents.
- A sole Backstage Component is used when it is eligible. With several, the one whose
  metadata.name is the repository's name is used, never the one a project-slug
  annotation points at. Anything else is a named omission, never an invention.
- The entry is a Backstage Resource named <component>-hld, in the component's namespace,
  of type doc-hld, with the component's owner and system, depending on the component.
  Nothing else of the component is copied.

A failure to read the root catalog is not handled here: the survey raises it, and it is
never taken for an absent or an ineligible catalog. Nothing here logs.
"""

import re

import yaml

MAX_BYTES = 64 * 1024
MAX_DOCUMENTS = 20
NAME_CHARS = 63
SUFFIX = "-hld"
AMBIGUOUS = "ambiguous"

# Why the catalog entry is left out, as the participants are told it.
REASONS = {
    "absent": "the repository has no catalog-info.yaml at its root to take the entry from",
    "not_a_file": "the repository's root catalog-info.yaml is not a plain file",
    "too_large": "the repository's root catalog-info.yaml is too large to read safely",
    "malformed": "the repository's root catalog-info.yaml could not be read as plain YAML",
    "no_component": "the repository's root catalog-info.yaml has no Backstage Component",
    AMBIGUOUS: "the repository's root catalog-info.yaml has several Components and none is "
               "uniquely named after the repository",
    "ineligible": "the repository's Component lacks a valid name, namespace or owner",
    "unrelated_destination": "docs/hld/catalog-info.yaml already holds something that is not this "
                             "HLD's entry, and it is left as it is",
}

_NAME = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,61}[A-Za-z0-9])?$")
_NAMESPACE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
# An entity reference: [kind:][namespace/]name.
_REFERENCE = re.compile(
    r"^(?:[a-z][a-z0-9-]{0,62}:)?(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?/)?"
    r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,61}[A-Za-z0-9])?$"
)
_SLUG = re.compile(r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$")


def explain(reason):
    """Return the sentence for a reason the entry is left out."""
    return REASONS.get(reason, "the catalog entry could not be derived")


def _documents(text):
    """Return the YAML documents in text, or raise ValueError. No alias, no tag, within bounds."""
    for event in yaml.parse(text, Loader=yaml.SafeLoader):
        if isinstance(event, yaml.AliasEvent):
            raise ValueError("alias")
    documents = list(yaml.safe_load_all(text))
    if len(documents) > MAX_DOCUMENTS:
        raise ValueError("too many documents")
    return [d for d in documents if d is not None]


def _parse(text):
    try:
        return _documents(text)
    except (yaml.YAMLError, ValueError, RecursionError):
        return None


def _components(documents):
    return [d for d in documents
            if isinstance(d, dict) and d.get("kind") == "Component"
            and str(d.get("apiVersion", "")).startswith("backstage.io/")]


def _metadata(entity):
    metadata = entity.get("metadata")
    return metadata if isinstance(metadata, dict) else {}


def _choose(components, repository_name):
    if len(components) == 1:
        return components[0], ""
    named = [c for c in components if _metadata(c).get("name") == repository_name]
    if len(named) == 1:
        return named[0], ""
    return None, AMBIGUOUS


def _eligible(component):
    """Return (name, namespace, owner, system) of an eligible component, or None."""
    metadata = _metadata(component)
    spec = component.get("spec") if isinstance(component.get("spec"), dict) else {}
    name, namespace = metadata.get("name"), metadata.get("namespace", "default")
    owner, system = spec.get("owner"), spec.get("system")
    if not isinstance(name, str) or not _NAME.match(name) or len(name) + len(SUFFIX) > NAME_CHARS:
        return None
    if not isinstance(namespace, str) or not _NAMESPACE.match(namespace):
        return None
    if not isinstance(owner, str) or not _REFERENCE.match(owner):
        return None
    if system is not None and (not isinstance(system, str) or not _REFERENCE.match(system)):
        return None
    return name, namespace, owner, system


def _entry(name, namespace, owner, system, repository):
    lines = [
        "apiVersion: backstage.io/v1alpha1",
        "kind: Resource",
        "metadata:",
        f"  name: {name}{SUFFIX}",
        f"  namespace: {namespace}",
        f"  title: {name} HLD",
        f"  description: The high-level design of {name}.",
        "  annotations:",
        f"    github.com/project-slug: {repository}",
        "    backstage.io/techdocs-ref: dir:.",
        "spec:",
        "  type: doc-hld",
        f"  owner: {owner}",
    ]
    if system:
        lines.append(f"  system: {system}")
    lines += ["  dependsOn:", f"    - component:{namespace}/{name}"]
    return "\n".join(lines) + "\n"


def derive(text, repository):
    """Return (entry, "") with the catalog entry's text, or (None, reason) when it is left out.

    text is the root catalog-info.yaml as read at the pinned commit, or None when the
    survey found none there. repository is owner/name, as bound to the session.
    """
    if text is None:
        return None, "absent"
    if len(text.encode("utf-8")) > MAX_BYTES:
        return None, "too_large"
    if not _SLUG.match(repository or ""):
        return None, "ineligible"
    documents = _parse(text)
    if documents is None:
        return None, "malformed"
    components = _components(documents)
    if not components:
        return None, "no_component"
    component, reason = _choose(components, repository.split("/", 1)[1])
    if component is None:
        return None, reason
    eligible = _eligible(component)
    if eligible is None:
        return None, "ineligible"
    return _entry(*eligible, repository), ""


def related(existing, entry):
    """Say whether a catalog already at the destination is this HLD's entry, perhaps an earlier one.

    It is when it is one Backstage Resource of type doc-hld with the same name and
    namespace. Anything else is unrelated, and is left as it is.
    """
    if existing is None or len((existing or "").encode("utf-8")) > MAX_BYTES:
        return False
    found, wanted = _parse(existing), _parse(entry)
    if not found or len(found) != 1 or not wanted:
        return False
    have, want = found[0], wanted[0]
    if not isinstance(have, dict) or have.get("kind") != "Resource":
        return False
    spec = have.get("spec") if isinstance(have.get("spec"), dict) else {}
    return (spec.get("type") == "doc-hld"
            and _metadata(have).get("name") == _metadata(want).get("name")
            and _metadata(have).get("namespace", "default") == _metadata(want).get("namespace"))
