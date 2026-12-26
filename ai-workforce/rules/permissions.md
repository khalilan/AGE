# Permissions Policy

## Prototype permission model

| Role | Read research inputs | Write own handoff | Change AGE production | Execute trades |
|---|---:|---:|---:|---:|
| Orchestrator | Yes | Yes | No | No |
| Research agents | Yes | Yes | No | No |
| Data Auditor | Yes | Yes | No | No |
| Skeptic | Yes | Yes | No | No |
| Risk Manager | Yes | Yes | No | No |
| Reviewer | Yes | Yes | No | No |

## Hard prohibitions
- No write access to production holdings, transactions, Supabase, secrets, API settings, or dashboard code.
- No deletion, migration, overwrite, or automated commit to production.
- No brokerage, exchange, or wallet actions.
- No credential collection or exposure.
- Handoffs and reports may be written only inside this prototype workspace.

A future integration must enforce permissions technically, not merely through prompt instructions.
