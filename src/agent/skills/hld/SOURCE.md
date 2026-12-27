# Source

Written for HLDie in this repository, for spec 002 (Guided HLD Session).

## The templates

`templates/` holds the nine HLD templates pasted by the author into
`specs/002-hld-session/templates/`. They are authoritative for the files an HLD
session produces, the headings of each file, their order, and the guidance under
each heading. They are copied here unchanged, byte for byte, so that the agent's
image carries them and nothing is fetched at run time. `tests/unit/test_skills.py`
fails when the two copies differ.

The numeric prefix of each file name gives the order of the files and of the
session's stages. `session.yaml` maps every heading to a stable section key; the
skill does not start when a template and that mapping disagree.

To change a template, change the author's copy under `specs/` first, copy it here,
update `session.yaml` if a heading changed, and raise `artifacts.version`.

## The rest

`SKILL.md`, `session.yaml` and `references/` were written here from the author's
guidance in the templates. The shared rules of a session are in
`src/common/common/session/guide.md`. STRIDEr informed the session and publishing
checks; nothing of it is copied or needed at run time.

Licence: MIT (see LICENSE at the root of this repository).
