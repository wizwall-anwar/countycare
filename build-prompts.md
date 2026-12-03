# CountyCare — Claude Code Master Prompts

Paste one per session. Each is self-contained. Claude Code has
autonomy; it should pause only on real forks.

---

## Prompt 1 — Kickoff (0–1h)

```
/brainstorming

Read CLAUDE.md in the repo root (create it from the content in the
claude.ai Project if it doesn't exist yet — I'll paste it on request).

Starting block 1 of 9: kickoff.

Goals:
1. Activate /architecture-decision-record and create
   docs/adr/0001-architecture-and-stack.md. Document why Django,
   Postgres, Render, server-rendered, Django admin for IT role.
   Include rejected alternatives (Flask, FastAPI, Rails, SPA,
   Fly.io, Railway) with trade-offs for each.
2. Scaffold a Django 5 project named `countycare` with one app
   named `core`. Python 3.12 venv, requirements.txt pinned.
3. Configure PostgreSQL via DATABASE_URL (dj-database-url + psycopg).
   SQLite fallback for local dev.
4. Add render.yaml for one-click deploy (web + Postgres). Don't
   deploy yet.
5. Initial git commit.

You have full autonomy. If you hit a fork I'd care about (framework
substructure, auth library, directory convention), use /brainstorming
and ask me. Otherwise pick the boring defensible option.

End this block by:
- Running `python manage.py runserver`, confirming the default page loads
- Showing me the ADR, the file tree, and the git log
- Telling me what block 2 (data model + audit log) will do
```

---

## Prompt 2 — Data model + audit log (1–3h)

```
Read CLAUDE.md and docs/adr/0001. Starting block 2 of 9.

Design and implement the schema in `core`:
- User: extend AbstractUser with `role` ('caseworker','supervisor',
  'admin') and `unit` FK
- Unit: name, supervisor FK
- Client: name, DOB, address, phone, SSN last 4, primary language,
  household size, created_at, created_by
- Case: client FK, assigned_to FK, status enum (open/pending/closed),
  opened_at, closed_at, case_type
- CaseNote: case FK, author FK, body, created_at — IMMUTABLE
- AuditLog: actor FK, action, model_name, object_id, changes JSON,
  timestamp, ip

Non-negotiable: audit log via post_save/post_delete signals registered
at app ready, firing on every write to Client/Case/CaseNote/User. Not a
mixin anyone can forget.

Write migrations. Write tests proving:
- Audit row created when a Client is saved
- CaseNote.save() raises if pk exists and body changed (immutability)

Use /brainstorming if you hit a schema fork (e.g., should supervisors
see all units or just their own — my call is own unit only, confirm
the enforcement layer with me).

End: run tests, show migration SQL, commit.
```

---

## Prompt 3 — Auth + roles (3–5h)

```
Read CLAUDE.md, docs/adr/0001, current models. Starting block 3 of 9.

Build:
- Login / logout using Django built-in auth (custom template, plain
  HTML is fine — styling comes in block 7)
- Role decorators: @caseworker_required, @supervisor_required,
  @admin_required (check request.user.role)
- Middleware enforcing login on every view except /login and /healthz
- `/` route redirects by role: caseworker→/cases, supervisor→
  /dashboard, admin→/admin
- Tests: unauthed user gets 302 to login; caseworker hitting
  /dashboard gets 403

Management command `seed_users` creates one user per role for demo.
Passwords `demo1234` for now (rotated in block 8 before deploy — note
it in the README).

Hook user_logged_in / user_logged_out signals so auth events hit the
audit log too.

End: run tests, log in as each role in the browser, commit.
```

---

## Prompt 4 — Client intake (5–7h)

```
Read CLAUDE.md and current state. Starting block 4 of 9.

Build:
- /clients/new — Django ModelForm, all Client fields
- Validation: DOB in the past, SSN last 4 is exactly 4 digits,
  household size >= 1
- On submit: create Client + auto-open a Case assigned to the current
  caseworker (status=open), flash success, redirect to /cases
- Only caseworkers can access
- Template extends base.html with a nav bar (role badge + logout)

Verify the audit log captures BOTH the Client and the Case creation —
one user action, two audit rows.

Tests: form validation, permission denial for non-caseworkers, both
audit rows present.

End: intake a test client in the browser, show me the audit rows,
commit.
```

---

## Prompt 5 — Case list + detail + notes (7–9h)

```
Read CLAUDE.md and current state. Starting block 5 of 9.

Build:
- /cases — my caseload (assigned_to=request.user), ?status= filter,
  sorted by opened_at desc
- /cases/<id> — case detail: client info, status, assigned-to, opened
  date, chronological notes (oldest first), add-note form at bottom
- Add-note POST — creates CaseNote, auto-sets timestamp + author,
  redirects back
- Status-change control (dropdown + button) updates status and writes
  audit row with action='status_change' and changes={'from':...,'to':...}

Access rules (server-side):
- Caseworkers: only their own cases
- Supervisors: any case in their unit
- Else 403

Tests: filter works, non-owner caseworker gets 403, notes immutable
post-save, status change creates audit row.

End: add notes and change a status in the browser, commit.
```

---

## Prompt 6 — Supervisor dashboard (9–11h)

```
Read CLAUDE.md and current state. Starting block 6 of 9.

Build /dashboard (supervisor only):
- Table of every caseworker in the supervisor's unit
- Columns: name, open cases, pending cases, closed last 30 days,
  oldest open case age (days)
- Row highlighted red if open cases > N (N = constant in settings)
- Click row → list of that caseworker's open cases
- Overall unit totals at top

Use annotated ORM queries, not Python loops over querysets. Log the
query count in dev (simple middleware or django-debug-toolbar) — I
want an interview story about query efficiency.

Tests: supervisor sees own unit only; caseload counts correct;
over-N flag triggers at the boundary.

End: show dashboard in browser (build quick fixture if seed isn't
ready), commit.
```

---

## Prompt 7 — Admin + styling (11–13h)

```
Read CLAUDE.md and current state. Starting block 7 of 9.

Admin:
- Register all models with sensible list_display / list_filter /
  search_fields
- AuditLog is read-only (no add/change/delete, even for superuser)
- Restrict /admin/ to role='admin' users

Styling:
- Add Pico.css via CDN in base.html
- Minimal custom CSS only where Pico defaults are wrong
- Nav bar: role badge + logout button
- Forms look like forms, tables look like tables — no further polish

Tests: non-admin user gets 403 on /admin/.

End: tour admin as the admin user, commit.
```

---

## Prompt 8 — Seed + deploy (13–16h)

```
Read CLAUDE.md and current state. Starting block 8 of 9.

Seed:
- Management command `seed_demo`: 1 unit, 1 supervisor, 3 caseworkers,
  1 admin, ~30 clients, ~50 cases (mixed statuses), ~200 notes
- Use Faker with a deterministic seed (reproducible demo)
- Idempotent (clear existing demo data first)

Deploy to Render:
- Verify render.yaml
- Push to GitHub (confirm repo name with me if you haven't)
- Connect Render to the repo
- Run migrations + seed_users + seed_demo on Render
- Verify HTTPS URL works and all three logins function

If Render asks a question only I can answer (payment, region,
account details), pause and ask.

Rotate demo passwords from `demo1234` to something per-role before
deploy. Put the demo creds in the README (block 9).

End: give me the live URL, log in as each role on prod, commit.
```

---

## Prompt 9 — README + rehearsal (16–18h)

```
Read CLAUDE.md and current state. Starting block 9 of 9 — the
interviewer-facing block.

Write README.md at repo root:
1. What this is (2 sentences — interview framing from CLAUDE.md)
2. Live demo URL + three demo logins
3. Screenshots (take 4: caseworker caseload, case detail, supervisor
   dashboard, admin/audit log view)
4. Architecture: one ASCII diagram — request → view → ORM → Postgres,
   plus the audit signal fork
5. Design decisions: link to docs/adr/0001, summarize top 5 trade-offs
   one line each
6. Role matrix (table: role × action → allowed?)
7. Audit log sample: paste 5 real rows from the DB
8. What's out of scope and why (copy from CLAUDE.md with 1-line
   defense each)
9. Local setup (6 commands max)
10. What I'd do with 40 more hours (S3 document upload, full-text
    search, notifications, mobile responsive)

Then write DEMO.md — a 5-minute walkthrough script I can read before
the interview.

Walk the script yourself and tell me where the demo breaks or feels
weak.

End: commit, redeploy, confirm the live site matches the README, give
me the final URL + repo link.
```

---

## If something goes sideways mid-block

```
Pause and tell me:
1. What you were trying to do
2. What broke or what fork you hit
3. The 2–3 options you see
4. Which you'd pick and why

Don't guess on anything that would need undoing.
```
