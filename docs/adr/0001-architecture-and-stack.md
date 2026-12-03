# 1. Architecture and stack

- Status: Accepted
- Date: 2026-12-03
- Deciders: Project author (interview evidence for Tehama County IS Analyst I/II)

## Context

CountyCare is a working case-management vertical slice for a county Social Services
department, built as interview evidence. It must be **real, live, and defensible**:
a URL the interviewer can click, code they can read on public GitHub, and design
decisions I can explain out loud.

The constraints that actually drive the stack choice:

- **One developer, short timeline.** Ship a working slice, not a platform.
- **Client data.** Role-based access and an append-only audit log on every write
  are the point of the project, not a nice-to-have.
- **Relational, reportable data.** Clients, cases, notes, documents, audit events —
  a normalized schema with real foreign keys and supervisor reporting.
- **Government line-of-business feel.** Server-rendered pages match how these
  internal tools actually look and behave; no SPA theater.
- **Must deploy live, cheaply, with little ops.** Managed Postgres and a push-to-deploy
  host, driven from a committed config file.

## Decision

Build CountyCare as a **server-rendered Django 5.2 LTS application on Python 3.12**,
backed by **PostgreSQL** in production (**SQLite** for local dev via `DATABASE_URL`),
deployed to **Render** through a committed `render.yaml` blueprint, with the
**Django admin** serving as the IT-admin role's back office. A single app, `core`,
holds the domain.

### Why Django

- **Batteries included for exactly this problem.** Auth, groups/permissions,
  sessions, CSRF, the ORM, migrations, forms, and the admin ship in the box. The
  three features that matter most here — real auth, server-side permission
  enforcement, and a relational schema with migrations — are first-party, not
  bolted on. Less code I have to write and defend.
- **The ORM and migrations** give me the normalized schema and a clean history of
  how it evolved — useful to show and to talk through.
- **Mature, conservative, well-documented.** "Boring" is a feature for government
  LOB software and for code someone else has to read and trust.
- **Python** is my strongest language, so I move fastest and explain best in it.

### Why PostgreSQL (prod) + SQLite (local)

- Production-realistic. The audit log and supervisor reporting want a real
  relational database with proper constraints and indexing.
- `dj-database-url` reads a single `DATABASE_URL`, so the same settings run on
  Postgres in production and fall back to SQLite locally with zero config. Fast
  local loop, realistic deploy — no divergence in application code.

### Why server-rendered (not an SPA)

- Matches how real internal government tools look and behave.
- No separate frontend build, no API-contract overhead, no client-side auth story
  to get wrong. Permissions are enforced once, server-side, where the data is.
- One deployable, one codebase, one developer — the simplest thing that is honestly
  representative of the role.

### Why the Django admin for the IT-admin role

- The project already needs three roles; the IT-admin role needs CRUD over users
  and reference data. The admin provides that for free, with per-model permissions
  that map onto the role system — exactly the "IT configures, caseworkers use"
  split a county would expect.
- It is scaffolding for the admin role, not the caseworker UI: caseworkers and
  supervisors get purpose-built server-rendered pages. This keeps effort on the
  parts that demonstrate application development.

### Why Render

- Managed Postgres **and** the web service from one committed `render.yaml`, so the
  deploy is reproducible and reviewable in the repo — not click-ops.
- Push-to-deploy from GitHub with almost no infrastructure to run or explain.
- A free tier sufficient for a clickable interview demo.

## Consequences

- **Positive:** minimal custom code for auth/permissions/admin; one language and one
  framework to defend; a committed, reproducible deploy; a realistic prod database.
- **Trade-offs / risks:**
  - Django is heavier than a micro-framework; justified here by the built-ins we
    actually use, but it is more surface area than a tiny app strictly needs.
  - Server-rendered pages mean any rich interactivity later costs more than in an
    SPA. Acceptable — none is in scope.
  - Render's free tier spins down on idle (cold starts) and its free Postgres is
    time-limited; fine for a demo, not for production longevity.
  - The Django admin is powerful and easy to over-expose; the IT-admin role must be
    scoped deliberately so it does not become a backdoor around the audit log.
    (The audit log covers the app's own write paths; admin-side edits are a known
    gap to address when the admin surface is locked down.)

## Rejected alternatives

### Flask (Python micro-framework)
- **For:** minimal, unopinionated, I assemble only what I need.
- **Against:** auth, admin, ORM, migrations, and forms are all third-party and must
  be wired together and defended individually. That is *more* code and more
  decisions for a data-heavy, permissioned CRUD app — the opposite of the
  batteries Django already ships. Rejected: Django removes work here, not adds it.

### FastAPI (Python async API framework)
- **For:** excellent for JSON APIs, async, and auto-generated OpenAPI docs.
- **Against:** it is an API framework, not a server-rendered app framework. Choosing
  it implies a separate SPA/frontend and a client-side auth story — exactly the
  complexity we are avoiding. Its async strengths buy nothing for a low-traffic
  internal CRUD tool. Rejected: solves a problem this project does not have.

### Ruby on Rails
- **For:** the closest like-for-like to Django — server-rendered, convention-driven,
  great built-ins, a real admin story via gems.
- **Against:** Ruby is not my strongest language, so I ship slower and explain less
  convincingly. No decisive technical advantage over Django for this project.
  Rejected on developer fluency and defensibility, not capability.

### Single-page app (React/Vue + separate API)
- **For:** rich client interactivity; clean API/UI separation.
- **Against:** a build pipeline, a second codebase, an API contract, and client-side
  auth/permission handling — none of which this internal LOB tool needs, and all of
  which add places to get authorization wrong. Rejected: cost without benefit for a
  server-rendered-appropriate problem.

### Fly.io (hosting)
- **For:** strong developer platform, global regions, Postgres offering.
- **Against:** more infra concepts to configure and reason about (machines, volumes,
  regions) than a single-developer demo warrants, and a weaker push-to-deploy /
  one-file-blueprint story than Render for this use case. Rejected: more ops surface
  than the task needs.

### Railway (hosting)
- **For:** very smooth DX, managed Postgres, quick deploys.
- **Against:** no committed, reviewable blueprint equivalent to `render.yaml` that is
  as central to its model; its free/usage tier is less predictable for a long-lived
  demo URL. Rejected: Render's committed-blueprint reproducibility and free tier fit
  "clickable interview evidence" better.

## Notes

- Python pinned to **3.12** (Django 5.2 LTS supports 3.10–3.13; 3.14 is not yet
  officially supported and risks wheel gaps). `PYTHON_VERSION` is pinned in
  `render.yaml` so local and production agree.
