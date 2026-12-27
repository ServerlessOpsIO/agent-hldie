# Stage: performance

File: `06-performance.md`: how the system will meet performance needs without
over-engineering.

## Sections

- `performance`: performance as a whole.
- `traffic`: expected traffic and usage: steady or spiky, and the latency, throughput and
  concurrency targets.
- `scaling`: how it scales to meet demand: horizontal or vertical, on triggers or on a schedule.
- `caching`: any caching, how freshness is judged and how stale data is invalidated.

## Questions to ask, one at a time

- How much traffic do you expect, and is it steady or spiky?
- What latency and throughput does it need?
- How will it scale when demand grows?
- Will anything be cached? How do you know when a cached value is stale?

Numbers come from the participants. When they have none, record that as open.
