# Stage: scope

File: `01-scope-and-requirements.md`: the "why" behind what is being built.

## Sections

- `scope`: what is in scope and what is not.
- `goals`: the goals of the software and what success looks like.
- `constraints`: constraints on building it, and the assumptions being made.
- `requirements`: requirements in general, at a high level. This does not replace a
  product requirements document; it helps align product and development.
- `functional`: how the software should work.
- `non_functional`: requirements outside what it does, such as CI/CD and observability.

## Questions to ask, one at a time

- What is in scope, and what is deliberately left out?
- What are the goals, and how will you know it succeeded?
- What constrains how you build it: time, people, platforms, rules?
- What are you assuming that, if wrong, would change the design?
- What must it do? What must be true of it besides what it does?

Keep requirements high level. When the talk goes into detail, say that detail belongs in
feature documents and ask for the requirement itself.
