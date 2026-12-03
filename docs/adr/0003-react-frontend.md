# 3. React front end for the caseworker UI

- Status: Accepted
- Date: 2026-12-03

## Context

CountyCare works, but the caseworker and supervisor screens are plain server-rendered
forms and tables. As interview evidence it should look like a real, professional
government tool that a non-technical official could operate: honest colors, familiar
layout, and none of the "AI-generated" sheen. The request is to add React for polish
while keeping everything runnable and demonstrable from a single machine.

ADR 0001 deliberately rejected a single-page app and chose server-rendered pages so
that server-side permission enforcement and the audit log stay in one place. Any
front-end work must not undo that.

A plain fact drives the shape of this: polish comes mostly from the design system and
styling, not from React. React's job here is to make a few interactions feel smooth so
the app reads as modern, not to take over the UI.

## Decision

Add React as a **progressive-enhancement layer on top of the existing Django pages**,
styled with the **U.S. Web Design System (USWDS)**. Django keeps rendering pages and
owns routing, login, `for_user()` enforcement, and the audit log. React mounts only
where interactivity earns its place.

### Visual language: USWDS

- The U.S. Web Design System is the federal standard: real colors, typography, spacing,
  and accessible-by-default components. It is what makes the app read as genuinely
  governmental rather than invented, and it is citable out loud ("built to USWDS
  standards, Section 508 accessibility").
- One USWDS stylesheet styles every page, Django-rendered and React alike, so the app
  is visually consistent.
- Includes the recognizable official-government-site banner, an agency header, and
  USWDS buttons, forms, tables and alerts.

### Where React is used

- **Caseload (`/cases/`):** a React table with instant search, status filter, and
  column sort. The Django view serializes only the `for_user()` results into the page
  as JSON; React renders that. No new API, no new authorization surface.
- **Case detail (`/cases/<pk>/`):** add a note and change status without a full page
  reload, by POSTing to the existing Django views (which gain a JSON response) with the
  CSRF token. Enforcement and audit stay in those views.
- Everything else (login, intake, dashboard, Django admin) is USWDS-styled but stays
  server-rendered.

### Build and integration

- **Vite + React 18.** Source under `frontend/`; built assets output into `core/static/`.
- Served by WhiteNoise exactly like today. The **built bundle is committed**, so Render
  needs no Node and the deploy is unchanged. Rebuild locally (`npm run build`) when the
  front end changes.
- Node.js is the one new local prerequisite; it is installed on the dev machine.
- No Django REST Framework, no React Router, no client-side auth.

## Consequences

- **Positive:** a polished, accessible, recognizably-government UI; the server-side
  enforcement and audit story is unchanged and in fact strengthened ("React renders
  only what the server authorized"); one server to run and demo at the desk; the Render
  deploy is essentially untouched.
- **Trade-offs:** a mixed codebase (Django templates plus React islands) rather than one
  pure style; a Node/Vite toolchain enters local development; the built bundle is
  committed to the repo, a deliberate choice to keep the deploy Node-free at this scale.
- Two existing view actions (`case_detail`'s note and status endpoints) gain a JSON
  response path; behavior and permissions are otherwise unchanged. The existing tests
  must stay green, plus a few light component tests.

## Rejected alternatives

- **Full React SPA + Django REST API.** Closest to a "pure React app", but a near-total
  UI rewrite, a new API layer and auth story, two dev servers, more to break in a live
  demo, and it argues against ADR 0001. Rejected: large cost and demo risk for no extra
  polish.
- **CSS only, no React.** The cheapest route to a polished look, but it drops React,
  which is wanted in the stack. Rejected on that basis.
- **California state design system.** On-theme for a California county, but newer and
  less complete than USWDS, with weaker component and accessibility tooling. Rejected
  for completeness and safety.
