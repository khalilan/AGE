# Workflow Policy

## Task lifecycle
queued -> assigned -> in_progress -> handoff_submitted -> review -> completed

Alternative terminal states: blocked, rejected, cancelled.

## Handoff contract
- One task has one accountable owner.
- Each agent writes a separate handoff file.
- Never overwrite another agent's handoff.
- Every handoff includes evidence, limitations, open questions, and a completion check.
- Failed validation returns the handoff to its owner.

## Stop conditions
Stop the workflow when instrument identity is ambiguous, material data is stale or unverifiable, source conflicts are unresolved, or a requested action exceeds read-only scope.
