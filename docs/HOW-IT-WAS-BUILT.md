# How CountyCare was built, and why

A walkthrough of every piece: what it is, how it works, why I chose it over the alternatives, and what to say about
it out loud. Read it top to bottom once; after that, each section stands alone. Code references are file paths in
this repo.

Contents: 1 Big picture · 2 Stack · 3 Layout · 4 Data model · 5 Audit log · 6 Login and roles · 7 Who sees which case ·
8 Intake, cases and notes · 9 Supervisor dashboard · 10 IT-admin back office · 11 Look and feel · 12 Demo data ·
13 Tests · 14 Deploy · 15 Problems we hit · 16 Known gaps · 17 Glossary

---

## 1. The big picture

**What it is:** a Django web app. A browser asks for a page, Django runs Python code that reads or writes a database,
and sends back finished HTML. No JavaScript application is involved.

**One request, end to end** (a caseworker opens `/cases/35/`):

1. The browser sends the request over HTTPS to Render, where **gunicorn** (a production Python web server) hands it to Django.
2. **Middleware** runs first, in order: security headers, static files (WhiteNoise), the session (who is this?), CSRF protection, then two of mine: `AuditContextMiddleware` (remembers the user and IP for the audit log) and Django's `LoginRequiredMiddleware` (anyone not logged in is sent to the login page).
3. **URL routing** (`core/urls.py`) picks the view function.
4. The **view** (`core/views.py`) checks the role, then asks the database for the case through `Case.objects.for_user(user)`, which only returns cases this person may see.
5. The **ORM** (Django's database layer) turns that into SQL, runs it on PostgreSQL, and returns Python objects.
6. A **template** (`core/templates/`) turns the objects into HTML.
7. If the request *wrote* anything, a **signal** fires on the save and records an audit row.

The project's thesis is that steps 2, 4 and 7 (login, visibility, audit) are *structural*: they are built into the
framework's seams, not remembered case by case in each view.

## 2. The stack, and why

| Choice | Why | What I rejected |
|---|---|---|
| **Python 3.12 + Django 5.2 LTS** | My strongest language. Django ships auth, sessions, CSRF, permissions, ORM, migrations, forms and an admin. This app is mostly permissions plus relational data, so the batteries are exactly what is needed. LTS means security fixes for years. | Flask (everything is a separate library to wire and defend), FastAPI (an API framework; implies a separate front end), Rails (not my strongest language) |
| **Server-rendered pages** | How real internal government tools look and behave. No build pipeline, no API contract, and no client-side auth to get wrong: permissions are checked once, on the server. | A React single-page app (more code, a second place to get authorization wrong). It is the planned *next* step, on top of this. |
| **PostgreSQL in production, SQLite locally** | The audit log and reporting want a real relational database with constraints. One `DATABASE_URL` setting switches between them, so local work is zero-config. | SQLite in production (no managed backups, weaker constraints) |
| **Render** | A committed `render.yaml` describes the web service *and* the database, so the deploy is reproducible and reviewable, not click-ops. Free tier, deploys on every push to GitHub. | Fly.io and Railway (more infrastructure concepts, or no committed blueprint) |
| **Django admin for the IT role** | CRUD over users and units for free, with a role gate on top. Effort goes to the caseworker and supervisor screens instead. | A hand-built admin UI |
| **Pico.css (CDN)** | Makes plain HTML look like forms and tables with zero build step and almost no custom CSS. | Bootstrap/Tailwind (more setup than the brief wanted) |

Supporting libraries: **dj-database-url** (reads `DATABASE_URL`), **psycopg 3** (the Postgres driver), **WhiteNoise**
(serves CSS/JS from the app, so no separate static host), **gunicorn** (production web server), **Faker** (fake demo data).
Every dependency is pinned in `requirements.txt` so builds are repeatable.

Why Python is pinned to **3.12** and not the newest: Django 5.2 officially supports 3.10 to 3.13, and 3.14 risked missing
prebuilt packages. `render.yaml` pins the same version so local and production agree.

## 3. Project layout

```
countycare/            project config: settings.py, urls.py, wsgi.py
core/                  the one app: everything the product does
  models.py            the schema
  signals.py           audit-log signal handlers
  middleware.py        AuditContext (actor + IP), QueryCount (dev tool)
  decorators.py        @caseworker_required, @supervisor_required, @admin_required
  views.py urls.py forms.py
  admin.py adminsite.py   the IT back office and its role gate
  templates/           base.html (nav), pages, login
  management/commands/ seed_users, seed_demo
  test_*.py            78 tests
docs/adr/              architecture decision records (the "why" file per big decision)
render.yaml            the deploy blueprint
```

One app on purpose: it is a vertical slice, and splitting into many apps would add ceremony without adding clarity.

## 4. The data model (`core/models.py`)

Six tables, normalized (each fact lives in one place):

- **User**: Django's built-in user plus `role` (caseworker / supervisor / admin) and `unit`. Extending the user model on day one matters because swapping it later is painful.
- **Unit**: a team, with a supervisor.
- **Client**: a person receiving services (name, date of birth, address, phone, SSN last four, language, household size).
- **Case**: opened for a client, assigned to a caseworker, with a status (open / pending / closed), `opened_at`, `closed_at`, and a type (CalFresh, Medi-Cal, ...).
- **CaseNote**: a note on a case, with its author. **Immutable.**
- **AuditLog**: who did what to which record, when, from where.

Decisions worth explaining:

- **A case's unit is not stored.** It is derived from the assigned caseworker's unit. Storing it too would create two facts that could disagree. (Section 7.)
- **Foreign key deletion rules are deliberate.** A client cannot be deleted while it has cases (`PROTECT`); deleting a user would blank their cases' assignee (`SET_NULL`), which would hide those cases from everyone, so the admin offers no user deletion at all. Accounts are deactivated instead.
- **SSN is stored as the last four digits only**, validated to four digits, and shown masked (`***-**-4237`). The least sensitive version that still serves the use case.
- **Notes are immutable**: `CaseNote.save()` raises an error if an existing note's text changes. A correction is a new note. That is how real case files work.
- **Indexes:** the audit table is indexed on model and object id, because "show me everything that happened to this record" is its main question.

## 5. The audit log (`core/signals.py`, `core/middleware.py`)

**Requirement:** every write to client data must be recorded, with who did it.

**How it works:**

1. When the app starts, `CoreConfig.ready()` calls `signals.register()`, which attaches handlers to Django's `post_save` and `post_delete` signals for User, Unit, Client, Case and CaseNote.
2. Any time any code saves or deletes one of those, the handler runs and writes an `AuditLog` row with the action (`create`, `update`, `delete`), model, object id, a snapshot of the field values, and the IP.
3. A signal handler has no access to the web request, so who did it? `AuditContextMiddleware` stores the logged-in user and IP in **thread-local storage** (a per-request slot) at the start of each request, and the handler reads it. After the request, it clears the slot.
4. Logins and logouts are logged through Django's `user_logged_in` / `user_logged_out` signals.
5. Status changes get an extra, purpose-written `status_change` row (`{"from": "open", "to": "pending"}`), written in the same database transaction as the change itself.
6. Passwords are excluded from snapshots. A save that only updates `last_login` is skipped (the login row already covers it).

**Why signals and not a mixin or per-view code:** a mixin or a line in each view is something a developer can forget on the
next model or the next code path. A signal on the model fires no matter who calls `save()`: a view, the admin, a script.
"Cannot be forgotten" was the stated requirement.

**Honest limits (say these before being asked):**
- Bulk operations (`QuerySet.update()`, `bulk_create()`, raw SQL) skip signals. The code avoids bulk writes on client data; the demo seeder uses one on purpose to backdate timestamps.
- Failed login attempts are not logged yet.
- Append-only is enforced by the app (nothing in the UI edits or deletes audit rows, and the admin view is read-only even for superusers), not by the database. The hardening step is to revoke `UPDATE`/`DELETE` on the table for the app's database role.
- The `changes` snapshot holds client details (it is a full copy, not a diff). That is why the admin screen hides it.

## 6. Login and roles (`settings.py`, `core/decorators.py`, `core/views.py`)

- **Everything requires login by default.** Django 5.1+ ships `LoginRequiredMiddleware`; only pages explicitly marked `@login_not_required` (the login page, `/healthz`) are public. The safe default means a *new* page is private unless someone opts it out.
- **One login page for all roles.** Django admin has its own login page, which would have been a second door. `/admin/login/` redirects to the single login page.
- **After login you land where your role works:** caseworker to the caseload, supervisor to the dashboard, admin to the back office (`ROLE_HOME` in `views.py`).
- **Role decorators** (`@caseworker_required` etc.) return **403** on a mismatch. They check the role exactly, so the admin is not accidentally allowed into caseworker pages.
- **Logout is a POST** with a CSRF token, not a link, so another website cannot log you out by embedding an image.
- **Production hardening** is switched on whenever `DEBUG` is off: HTTPS redirect, secure cookies, and the app refuses to start with the placeholder `SECRET_KEY`.

## 7. Who sees which case (`CaseQuerySet.for_user`, ADR 0002)

This is the heart of the permission model, in about ten lines:

- **Caseworker:** cases assigned to them.
- **Supervisor:** cases whose assignee is in the supervisor's unit.
- **Admin, or a supervisor with no unit:** nothing. The default is *no access*.

Every view that touches cases goes through `for_user()`. Having a single function means there is one place to audit,
one place to change, and one place a test can hammer.

**The trap we hit:** filtering on `unit_id = NULL` in SQL does not mean "no unit"; in Django it matches every record that
*has* no unit. A supervisor without a unit would have seen every unit-less caseworker. Every unit-based query guards against it
(`if user.unit_id is None: return none()`), with tests.

**404 vs 403:** a case that does not exist is 404; one that exists but is not yours is 403. That leaks the existence of
an id, which is acceptable for sequential internal ids, and it is easier to debug. (Switching to 404-for-both is a one-line change if policy prefers it.)

**Known consequence:** unassigned cases are invisible to everyone, so intake always assigns the case to its creator. Reassigning a caseworker
to another unit takes their cases with them; the audit log keeps the history.

## 8. Intake, cases and notes (`core/views.py`, `core/forms.py`)

- **Caseload** (`/cases/`): your cases, newest first, with a status filter. The filter value is validated against the allowed statuses; unknown values are ignored.
- **Case detail:** case facts, the client's details (SSN masked), notes oldest to newest, a note form and a status form. Supervisors reach it too, for cases in their unit.
- **Add note / change status:** POST-only views (`@require_POST`), so they cannot be triggered by following a link. Changing status goes through `Case.change_status()`, which sets or clears `closed_at` and writes the audit row in one transaction.
- **Intake** (`/clients/new/`): a Django `ModelForm` validates input on the server (date of birth not in the future, SSN exactly four digits, household size positive). On save, the client **and** their first case are created in one transaction: both or neither, so a client can never exist that nobody can see.
- **Why forms, not hand validation:** Django forms escape output (stopping script injection), validate types, and render errors, so there is less code that can be wrong.

## 9. Supervisor dashboard (`dashboard` view)

**Requirement:** see at a glance which caseworkers are drowning.

- One row per caseworker in the supervisor's unit: open, pending, closed in the last 30 days, and the age of the oldest open case.
- **One query builds the whole table.** Counts and the oldest date are computed by the database with conditional aggregates (`Count(..., filter=...)`, `Min(...)`) instead of looping in Python and asking the database once per caseworker (the classic "N+1" problem).
- A test adds eight more caseworkers and sixteen more cases and asserts the query count does not change. A small dev-only middleware (`QueryCountMiddleware`) logs `GET /dashboard/ -> 5 queries`.
- **"Overloaded"** means more than `CASELOAD_OVERLOAD_THRESHOLD` (10) open cases; pending cases do not count. It is a setting, not a magic number.
- The unit totals come from `for_user()`, so they follow the same visibility rule as everything else. Click a name for that person's open cases, oldest first (403 for anyone outside the unit).

## 10. IT-admin back office (`core/admin.py`, `core/adminsite.py`)

- **Gate:** the admin site is a custom `AdminSite` that lets in only `role == 'admin'`, not Django's `is_staff` / `is_superuser` flags. Other roles get 403, even a caseworker who was wrongly flagged as superuser. The `itadmin` demo account has neither flag.
- **Registered:** Users, Units, and the Audit log. **Not registered:** Client, Case, CaseNote. This follows ADR 0002: IT manages accounts; it does not read client records. (The build prompt said "register all models"; I flagged the conflict and you chose the ADR.)
- **Users:** editable role, unit and active status. Deletion is disabled (it would hide the user's cases). The staff/superuser/groups fields are removed from the form because access is decided by role alone.
- **Units:** the supervisor dropdown offers only supervisors. Units are audited because their supervisor decides who sees which cases.
- **Audit log:** view-only for everyone, superusers included; the `changes` snapshot is hidden because it contains client details. Searchable by actor and object id, filterable by action and model.
- **Django's own admin history** (`LogEntry`) also records admin edits; it is separate from, and in addition to, our audit log.

## 11. Look and feel

Pico.css is loaded from a CDN in `base.html`: plain HTML elements (tables, forms, buttons) get a clean default style,
so about five lines of custom CSS cover what is left (nav layout, the role badge, the red overloaded row). The nav shows
your username, a role badge and a log-out button. The honest summary: it is functional and tidy, not designed. That is the job
the planned React front end would take on, with Django continuing as the permission and data layer.

## 12. Demo data (`seed_users`, `seed_demo`)

- `seed_users` creates the three demo logins with per-role passwords. It is safe to re-run.
- `seed_demo` loads 30 fictional clients, 50 cases, 200 notes, with a fixed Faker seed so the data is **identical every run**: a demo should be reproducible. It deletes old client data first through the ORM (so even clearing is audited), and backdates dates so the cases look like months of history.
- The workload is deliberately uneven, so the dashboard has something to flag.
- Audit rows from the seed are attributed to the caseworker who "made" each record (`acting_as()` helper), so the audit log reads like real activity.
- `--if-empty` makes it safe to run on every deploy: it does nothing if data already exists. Render's free plan has no shell, so the build command runs the seeds.
- Phone numbers use the reserved 555-01xx range and all names are generated: no real person's data anywhere.

## 13. Tests

78 tests, about 45 seconds. They are written to prove the *claims*, not just the happy path:

| File | Proves |
|---|---|
| `tests.py` | audit rows are created on save; notes cannot be edited |
| `test_auth.py` | login required everywhere, roles land correctly, login/logout are audited, 403 on wrong roles |
| `test_intake.py` | validation rules; client and case created together |
| `test_cases.py` | visibility per role, 403 vs 404, note and status flow |
| `test_dashboard.py` | counts, overload boundary (exactly 10 is not flagged), unit-less supervisor fails closed, constant query count |
| `test_admin.py` | non-admins get 403, client models not in admin, audit log read-only, PII not shown |
| `test_seed.py` | deterministic, idempotent, correct shape |

Practices: tests create users without passwords and use `force_login`, because real password hashing is deliberately slow and
made the suite crawl; the seed tests use a fast hasher for the same reason.

## 14. Deploy (Render)

- **`render.yaml`** declares a web service (Python) and a Postgres database. Render reads it from GitHub and creates both; the database URL is injected as `DATABASE_URL`, and a random `SECRET_KEY` is generated.
- **Build command:** install dependencies, collect static files, run migrations, seed the logins, seed the demo data if the database is empty.
- **Start command:** `gunicorn countycare.wsgi:application`.
- **WhiteNoise** serves the (hashed, compressed) static files from the same process.
- **Secrets stay out of the repo:** the secret key comes from the environment. The demo passwords *are* in the repo, on purpose: it is a public demo with fictional data.
- **Free-tier limits** (from ADR 0001): the web service sleeps when idle (slow first request), and the free Postgres database is time-limited (30 days at the time of writing). Fine for an interview demo, not for production.
- Every push to GitHub's `main` redeploys the site.

## 15. Problems we hit (each is a small story)

1. **Python 3.14 was the only version installed.** Django 5.2 does not officially support it. Installed 3.12 and pinned it. *Lesson: pin the runtime, and match local to production.*
2. **A stray invisible character (BOM) in `requirements.txt`** from a Windows tool. A check caught it; it was stripped. *Lesson: tooling on Windows can quietly change file encoding.*
3. **The admin had its own login page**, a second door that bypassed the single login. Fixed with a redirect, and a test. *Lesson: frameworks ship convenient defaults that conflict with your security model; read them.*
4. **Logout audit rows were named `SimpleLazyObject`**, a Django wrapper around the user, instead of `User`. Fixed by using the model's own metadata name. *Lesson: never trust `type(x).__name__` on a framework proxy.*
5. **SQLite does not enforce column length; Postgres does.** An audit action name would have been rejected in production only. Widened the column in a migration before deploy. *Lesson: develop on the database you deploy to, or test the differences.*
6. **The `unit = NULL` trap** (section 7): a query that silently matched the wrong people. *Lesson: NULL is not a value; write the guard and test it.*
7. **The test suite got slow** because each test hashed several passwords. *Lesson: slow tests stop being run; fix the cause, not the symptom.*
8. **Admin pages failed in tests** because the production static-file storage needs a build step the test run does not do. Tests swap the storage. *Lesson: tests should not depend on build artifacts.*
9. **Two app configurations in one module** made Django refuse to start. Moved the admin config into its own module. *Lesson: read the error; the fix was structural, not clever.*

## 16. Known gaps (and what I would do)

| Gap | Fix |
|---|---|
| Audit log append-only by convention, not by the database | Revoke `UPDATE`/`DELETE` for the app's DB role; consider a hash chain |
| Failed logins not audited; bulk writes bypass signals | Log login failures through `user_login_failed`; forbid bulk writes on audited models |
| Audit `changes` stores full snapshots (PII at rest) | Store field-level diffs; encrypt or redact sensitive fields |
| No document upload (in the original vision) | Object storage with per-case access through `for_user()`, virus scanning |
| Supervisors can write notes and statuses | Confirm the policy; a one-line change if they should be read-only |
| `Client.for_user()` from ADR 0002 not built (no client list screen yet) | Add when search is added |
| Whether caseworkers see unit-mates' cases (ADR 0002 open question) | Decide with the business owner; default is no |
| No pagination or search | Add with the React front end |
| Free-tier hosting limits | A paid plan or a managed database for anything real |

## 17. Glossary

- **ADR**: architecture decision record. A short file saying what was decided, why, and what was rejected.
- **CSRF**: an attack where another site makes your browser submit a request to this one. Django blocks it with a per-session token on every form.
- **Middleware**: code that wraps every request and response (login checks, security headers).
- **Migration**: a versioned script that changes the database structure; they are the history of the schema.
- **N+1 query**: running one query per row instead of one query for all rows; the usual cause of slow pages.
- **ORM**: lets Python code read and write the database without hand-written SQL.
- **QuerySet**: a lazy, chainable database query (`Case.objects.filter(...)`); nothing runs until you read it.
- **Signal**: a hook Django fires when something happens (a model is saved), letting other code react.
- **Least privilege**: each role gets the minimum access its job needs.
- **403 vs 404**: 403 means "I know what you asked for, but no"; 404 means "no such thing".
- **Vertical slice**: a thin but complete path through every layer (UI, logic, data, deploy), rather than one layer built fully.
