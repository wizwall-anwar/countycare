# 2. Access scoping: derived from the assignee's unit

- Status: Accepted
- Date: 2026-12-03

## Context

Three roles see different slices of client data. Supervisors must see their own
unit only. A case needs a unit to be scoped, and the schema (block 2) has none on
`Case`: only `Case.assigned_to` and `User.unit`.

## Decision

A case's unit is **derived from `assigned_to.unit`**. No `Case.unit` column.

Visibility is enforced server-side in one place, a `for_user(user)` queryset
method on `Case` and `Client` that every view and report must use:

- **Caseworker:** cases where `assigned_to == user`.
- **Supervisor:** cases where `assigned_to.unit == user.unit`. A supervisor with
  no unit sees nothing (fail closed).
- **Client** rows are visible only through a visible case.

## Rejected

- **`Case.unit` FK.** Fixes every gap below, but adds a second fact that must
  always agree with the assignee's unit. Declined to keep the schema smaller.
- **Unassigned cases visible to all supervisors.** Leaks client data across units.

## Consequences and known gaps

- **Unassigned cases are invisible** to caseworkers and supervisors. Intake must
  assign a case when it is created (enforced in the intake form, block 3).
- **Deleting a user nulls their cases' assignee** (`SET_NULL`) and hides them.
  Users are deactivated (`is_active=False`), never deleted.
- **A caseworker who changes units takes their cases with them.** Accepted. The
  audit log keeps the history of who held a case and when.

## IT admin sees no client data

The `admin` role manages users, units and roles, and reads the audit log. It sees
no client or case data: `for_user()` returns nothing for it on `Case`, `Client` and
`CaseNote`, and those models are not registered in Django admin. The audit log's
`changes` snapshot holds client fields, so admin audit access must redact it
(decided when the admin is built).

## Open, not yet decided

- Whether caseworkers can see their unit-mates' cases. Default for now: no.
