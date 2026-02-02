# Research: Knowledge Graph UI

**Feature**: `003-kg-ui`
**Date**: 2026-02-01

## Decision 1: Server-Rendered Templates (not SPA)

**Decision**: Use Jinja2 server-rendered templates with HTMX for interactivity, matching the existing UI pattern.

**Rationale**: The project already uses this stack for all UI pages (dashboard, KB search, research room, experiments, pipeline). Adding a JS framework (React, Vue) would introduce build tooling and a separate dependency chain. HTMX provides sufficient interactivity for search/filter without a full SPA.

**Alternatives considered**:
- React SPA with API calls: Would require build system (Vite/webpack), separate deployment, CORS config. Overkill for read-only data display.
- Vanilla JS fetch calls: Works but loses the HTMX pattern consistency with existing pages.

## Decision 2: Direct Backend Service Calls (not API proxying)

**Decision**: UI route handlers call backend services (KGService, GapDetector, Database) directly, not via HTTP to the REST API.

**Rationale**: This is the existing pattern in `routes.py` — all route handlers create service instances and call them directly. Proxying through the REST API would add unnecessary latency and complexity for same-process calls.

**Alternatives considered**:
- HTMX calls directly to REST API endpoints: Would work for JSON responses but requires client-side rendering logic. The existing UI uses server-rendered HTML partials.
- Separate API gateway: Over-engineering for a single-process application.

## Decision 3: Reuse Existing CSS Design System

**Decision**: Extend the existing `styles.css` with new badge colors for node types and relation types. No new CSS framework.

**Rationale**: The existing CSS covers all needed components (cards, tables, badges, forms, grids, progress bars). Only need to add ~15 new badge color rules for KG-specific types.

**Alternatives considered**:
- Tailwind CSS: Would require build step, conflicts with existing hand-written CSS.
- Separate KG stylesheet: Unnecessary fragmentation. The existing single-file CSS is under 130 lines.

## Decision 4: Gap Finder Uses GET with Query Parameters

**Decision**: The gap finder page uses GET requests with `?topic=...` query parameter, not POST forms.

**Rationale**: GET allows bookmarkable/shareable URLs for gap searches. The backend `GapDetector.find_gaps()` is a read-only query. The REST API uses POST but the UI can call the service directly with GET semantics.

**Alternatives considered**:
- POST form: Would prevent bookmarking results. Not appropriate for a search/query operation.
