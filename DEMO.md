# CountyCare: 5-minute demo script

For me to read before the interview. Live site: https://countycare.onrender.com. Logins are in the README.

## Before you start (2 minutes, an hour ahead)

- **Wake the site.** The free host sleeps; the first load can take a minute. Open the login page and wait.
- **Check the database.** Render's free Postgres expires after 30 days. If the login fails, the database is gone; redeploying re-creates it and the build re-seeds it.
- **Two windows.** One normal, one private, so two roles can be logged in at once.
- **Have the repo open** in a tab: `core/signals.py`, `core/models.py` (`for_user`), `docs/adr/0002-access-scoping.md`.

## The 5 minutes

### 0:00 Frame it (20 seconds)

> "CountyCare is a working vertical slice of a Social Services case management system: intake, caseload, notes, a supervisor dashboard, and an audit log on every write to client data. Three roles, enforced on the server."

### 0:20 Caseworker: the day-to-day (90 seconds), window 1, `caseworker`

1. **Caseload.** "Caseworker lands on their own caseload. Only cases assigned to them; I can filter by status."
2. **Open a case.** "Case, client, SSN masked to last four, notes in order."
3. **Add a note.** Type a short note. "Notes are append-only. There is no edit button, and the model refuses a changed body even from code."
4. **Change status** to Pending. "That is one transaction: the status and its audit row commit together or not at all."
5. **New client.** Try SSN `12ab`, then fix it. "Validated server-side. Saving creates the client and opens a case assigned to me, both or neither, so a client can never exist invisible to everyone."

### 1:50 Access control (45 seconds), same window

1. In the address bar, go to `/dashboard/`. **403.** "Role check on the server, not a hidden link."
2. Go to `/admin/`. **403.**
3. Edit the case number in a case URL to one that is not yours. **403.** "Exists but not yours is 403; does not exist is 404. Visibility is one function, `for_user()`, used by every view. Show it in `core/models.py` if they want code."

### 2:35 Supervisor: the unit at a glance (60 seconds), window 2, `supervisor`

1. **Dashboard.** "One row per caseworker in the unit: open, pending, closed in the last 30 days, oldest open case. Rows go red above 10 open cases, which is how a supervisor spots a drowning caseload."
2. **Click a red name.** "Their open cases, oldest first."
3. "The whole table is one database query using conditional aggregates, so it does not slow down as the unit grows. A test proves the query count stays constant."
4. "A supervisor sees only their own unit. A supervisor with no unit sees nothing: it fails closed."

### 3:35 IT admin: least privilege and the audit trail (75 seconds), `itadmin`

1. **Admin home.** "Three things only: Users, Units, Audit logs. There is no Clients page. Per the ADR, IT manages accounts; it has no business reading client records."
2. **Audit logs.** Filter by model: Case. "Every write is here with actor, action, object and IP. The caseworker's note and status change from a minute ago are at the top."
3. **Open a row.** "Read-only: no add, no change, no delete, even for a superuser. The raw before/after snapshot holds client details, so the admin UI hides it."
4. "This is written by Django signals on the model, not by view code, so a new view or the admin itself cannot skip it."

### 4:50 Close (10 seconds)

> "Code and decisions are on GitHub. The README has the role matrix, the ADRs, and what I would do with 40 more hours."

## Questions to expect

- **"Why Django and not X?"** Auth, permissions, ORM, migrations and admin come in the box; this project is mostly permissions and data, so I wrote less code to defend. ADR 0001 lists Flask, FastAPI, Rails and an SPA as rejected, with reasons.
- **"Can the audit log be tampered with?"** Not through the app: no UI or admin path edits it. A database admin could. The next step is revoking `UPDATE`/`DELETE` on that table for the app's database role.
- **"What does the audit log miss?"** Failed logins; and bulk operations such as `QuerySet.update()`, which skip Django signals. I know where those gaps are and avoid bulk writes on client data.
- **"How would you add a React front end?"** Keep Django's views and `for_user()` as the permission layer, expose them as JSON, and let React render. The security model does not move. I chose server-rendered first deliberately: government LOB apps look like this, and there is no client-side auth to get wrong.
- **"Is this production ready?"** It is a vertical slice. Missing for production: SSO, document storage, backups and retention policy, accessibility review, real eligibility logic.

## Where the demo is weak (be honest about these first)

- **It looks plain.** Forms and tables with a light stylesheet. If asked, say the React front end is the planned next step and the permission model is the part under test.
- **Cold start.** If the first page is slow, say it is free hosting.
- **A status change writes two audit rows** (`update` and `status_change`). Intentional (snapshot plus intent), but it looks like a duplicate if you do not explain it.
- **Seeded audit rows share one timestamp** (the moment the data was loaded), while the cases themselves are backdated. Do not scroll far back in the audit log and claim history; stick to the rows you just created.
- **Supervisors can add notes and change status** on their unit's cases. That is a deliberate default, not yet a signed-off policy; be ready to say it is one line to make supervisors read-only.
- **The audit list shows IDs, not names** ("Case 35"). Enough to trace a record, not a friendly report.
- **No search or pagination** on the caseload; fine at demo size.
