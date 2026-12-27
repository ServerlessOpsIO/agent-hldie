# Stage: architecture

File: `02-architecture-overview.md`: the architecture of the proposed software.

## Sections

- `architecture`: the architecture as a whole.
- `technology`: technology choices: languages, cloud provider, cloud services and so on.
- `dependencies`: external dependencies: software and services the team does not own,
  major libraries, SaaS services, services of other teams.
- `logical_physical`: the logical and the physical architecture. A C4 model diagram is
  the preferred way to present it.
- `data_design`: how data is stored and accessed, and its shape.
- `api_design`: API contracts, or a link to an OpenAPI document in the repository.
- `request_flows`: request flows, with a sequence diagram of each.

## Questions to ask, one at a time

- What are the main parts of the system, and how do they talk to each other?
- Which languages, cloud and services have you chosen, and why those?
- What does it depend on that your team does not own?
- Where is the data kept, who reads and writes it, and what does it look like?
- What are the main API contracts? Is there an OpenAPI document to link?
- Walk me through the main request from start to finish.

When they weigh technologies, set out the tradeoffs against their goals and constraints.
The choice is theirs. A diagram they describe is recorded as they describe it; do not draw
one of your own.
