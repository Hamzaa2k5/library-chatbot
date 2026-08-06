# Migration Freeze Policy (Milestone 4 Final)

Freeze effective date: `2026-03-17`

## Policy
- No schema-changing model edits after freeze unless approved as a critical fix.
- Any approved schema change must include:
  1. migration file(s)
  2. rollback note in PR
  3. smoke validation output

## Enforcement
- CI release gate runs:
  - `python manage.py makemigrations --check --dry-run`
- If this command reports model changes, pipeline fails.

## Emergency process
1. Open PR labeled `migration-exception`.
2. Include impact, downtime risk, and rollback plan.
3. Require backend owner approval before merge.
