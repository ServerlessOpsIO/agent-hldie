# Stage: security

File: `04-security.md`: how the system protects users, data and services.

## Sections

- `security`: security as a whole.
- `authn_authz`: authentication and authorization, and the roles and permissions people
  or machines need.
- `data_classification`: whether it handles sensitive data, how the data is classified,
  and how it is safeguarded.
- `secrets`: how secrets such as passwords and tokens are managed.
- `security_monitoring`: how the security of the application, its infrastructure and the
  cloud account is observed, and who is told of a security incident.
- `compliance`: compliance and regulatory requirements, such as PCI or SOX.
- `threats`: threats and mitigations, with a link to a threat model where there is one.

## Questions to ask, one at a time

- Who and what will call this system, and how do they prove who they are?
- What may each of them do?
- What data does it hold, and how sensitive is it?
- Where do passwords, keys and tokens live, and who can read them?
- How would you notice an attack, and who would be told?
- Do any compliance rules apply?
- Has a threat model been done? Where can it be found?
