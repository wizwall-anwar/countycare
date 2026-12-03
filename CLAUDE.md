# CountyCare — Project Vision

A working case management webapp for a county Social Services department. Built as interview evidence for Tehama County Information Systems Analyst I/II (Dec 3 2026). It needs to be real, live, and defensible — not a toy.

## The problem it solves

County caseworkers juggle dozens of client cases across spreadsheets, paper files, and legacy systems. They can't see their caseload at a glance, case notes get lost, documents live in email, and there's no audit trail for who touched a client record. Supervisors have no way to spot caseloads that are drowning until something falls through.

## What CountyCare is

A single webapp a caseworker signs into and uses to run their day. Intake a new client, open a case, add notes, upload documents, update status. Supervisors see their whole unit. Everything that touches a client record gets logged.

## Who uses it

Caseworkers, supervisors, and IT admins — three roles with real differences in what they can see and do. Least privilege matters because this is client data.

## Why these choices

- **Python + a lightweight web framework**: ships fastest, matches my strongest language.
- **Server-rendered pages**: no SPA build complexity, more like a real government LOB app.
- **Postgres**: production-realistic; audit log and reporting need a real relational DB.
- **Public GitHub + live deploy**: the interviewer can click a URL. Code they can read.

## What matters more than features

- A clean normalized schema I can defend.
- Role-based access actually enforced server-side.
- An append-only audit log on every write to client data.
- A README that explains design decisions, not just how to run it.

## What's out of scope

Real benefits eligibility, state-system integration (CalSAWS), notifications, mobile, OCR. This is a vertical slice, not a product.

## Interview framing

> "I built CountyCare to show the application-development side of this role in the Social Services context. It's a working vertical slice — intake, case dashboard, notes, documents, supervisor reports — with role-based auth and an audit log on every client-data write. Live at [URL], code on GitHub. Design decisions documented in the README."

---

## Stack (locked in ADR 0001)

- **Django 5.2 LTS** on **Python 3.12**, server-rendered templates.
- **PostgreSQL** in production (via `DATABASE_URL`); SQLite fallback for local dev.
- **Render** for hosting (web service + managed Postgres), one-click via `render.yaml`.
- **Django admin** as the IT-admin role's back office.
- One app: `core`.

See [docs/adr/0001-architecture-and-stack.md](docs/adr/0001-architecture-and-stack.md) for the reasoning and rejected alternatives.

## Local dev

```bash
py -3.12 -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

No `DATABASE_URL` set → SQLite. Set `DATABASE_URL` to a Postgres URL to use Postgres locally.
