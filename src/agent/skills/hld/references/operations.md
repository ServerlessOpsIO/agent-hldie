# Stage: operations

File: `03-operational-excellence.md`: how the team will run, observe, improve and safely
change the system.

## Sections

- `operations`: operational excellence as a whole.
- `development_cycle`: the development cycle, and which environments exist and how each is used.
- `testing`: the testing strategy: which tests, and where they run. Unit tests at least.
- `integration`: how changes are integrated: feature work, merging, the tools used.
- `deployment`: how changes are deployed: when they are ready, the tools, how success is
  confirmed, and how failed or breaking deployments are handled.
- `observability`: how the state of the running system will be observed.
- `logs`: which logs are collected, and how.
- `monitoring`: which monitoring tools, and what they monitor.
- `alerts`: which alerts, on which parts.
- `notifications`: how the team is told of problems.
- `incident_response`: the response to an incident, and how it is reviewed afterwards.

## Questions to ask, one at a time

- Which environments will you have, and what is each for?
- What tests will you write, and where do they run?
- How does a change get from a branch to being merged?
- When is a change ready to deploy, and how do you know a deployment worked?
- What happens when a deployment fails, or succeeds and breaks something?
- What will you log, monitor and alert on, and who gets told?
- When something goes wrong in production, what happens next, and afterwards?
