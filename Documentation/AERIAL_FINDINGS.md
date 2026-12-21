# Aerial findings in the shared map

Implementation snapshot: 26 October 2026, Asia/Calcutta.

## User flow

Open **Sites & Map** (`/sites`). The Records selector defaults to **Aerial findings**; **Demo sites** is an explicit alternative. Both use the existing Google map, search toolbar, Layers panel, lower-left list drawer and right-hand detail card. No separate findings route or navigation entry is present.

Findings can be searched by class, area or ID, filtered by class/area/location readiness, selected in the list or through a marker, and restored through `?finding=...`. Pending-location records have no map marker or coordinate chip. The Aerial findings layer can be hidden without losing the selected record. Existing ward and survey controls remain independent.

The card shows classification, capture date, location readiness and relevant limitations. Evidence and follow-up controls are collapsed until requested. Finding-method descriptions and model-confidence claims are absent from this UI. Internal provenance remains retained. Field verification is not inferred from imagery.

## Catalog and private package

- Browser catalog: `frontend/public/data/aerial-findings.json` (relative to repository root).
- Private package: `Aerial_Intelligence/Drone_First_Flight/reviews/map_findings_v1/` (Git-ignored), containing `Inventory.md`, `catalog.json`, `provenance.json` and `previews/`.
- Inventory: **58 class-specific identity groups**, **21 mapped**, **37 awaiting location review**. These combine overlapping releases and are not sums of historical annotation counts. Raw identity groups can still be provisional.
- The builder applies current raw adjudication v3's P013/E053 tank merge and E007 container correction, groups repeated views by class and physical identity, and preserves original records.
- Mapped points use an annotation-envelope midpoint from an orthophoto view without existing quality exclusions. The builder verifies the TIFF CRS and affine against annotation metadata, then transforms EPSG:32643 to WGS84. These are representative points, not accepted footprints. Independent positional accuracy remains unknown.
- Raw-only findings never use camera GPS as an object location. Raw evidence attaches only through matching class/physical identity; unmatched groups remain pending.
- Capture date remains `2026-08-19`; no capture timezone is invented. Dataset/training approval flags are unchanged.

## Preparation and import

`tools/prepare_aerial_findings.py --workspace Aerial_Intelligence/Drone_First_Flight --output <new-private-directory>` requires compatible rasterio/Pillow packages. It refuses to overwrite an existing output directory and does not edit historical releases. Only its sanitized `catalog.json` is suitable for browser publication. Never copy the private package into `frontend/public/`.

`python tools/import_aerial_findings.py <private-package>` validates IDs, catalog/provenance agreement, preview paths and hashes without contacting a database. `--apply` explicitly writes through `DATABASE_URL`, after migration 003. Existing identical records are reused; changed content under an existing ID fails rather than overwriting decisions.

## Backend implementation and limits

`backend/aerial_workflow.py` and `backend/migrations/003_aerial_workflow.sql` contain authenticated evidence reads, site linkage, staff access, assignments, observations, intervention/follow-up actions, attachments and revisioned event history. `AERIAL_PACKAGE_ROOT` must reference the installed private package; `EVIDENCE_ROOT` stores uploaded attachments. Deployment configuration for the package still needs preparation.

The aerial case owns its operational state; the old `sites.status` remains its legacy intake value. API consumers must not substitute that value for the case state. Individual staff credentials are hashed and role/assignment checks apply to case actions; the existing pilot operator retains administration access. This is an implementation proposal pending isolated database integration testing, not an accepted production lifecycle migration.

The frontend's Evidence & follow-up section connects to `/api/aerial`. Credentials and preview object URLs remain in memory and are cleared when the detail component is left. A disconnected/unavailable server does not fabricate evidence or completed workflow actions.

## Remaining completion gates

1. Inspect the pending location groups and resolve defensible positions where possible; preserve holds.
2. Validate backend migrations, permissions, retry/concurrency behavior and attachment persistence against isolated PostGIS. Docker was unavailable during initial work; no server migration/import was performed.
3. Reconcile the case-state contract with the broader site lifecycle before general operational rollout.
4. Prepare/review deployment configuration, private package installation, backup coverage and explicit import output.
5. Run a complete persisted case and a further-action cycle, including real inspection evidence before claiming a real operational pilot.
6. Connect operational Overview/report summaries to persisted cases; the existing Overview is still demo data.

Validation results are recorded separately from these implementation descriptions. Normal frontend checks use blank/invalid Google keys and mocked services; they do not validate backend persistence.

## Executed checks — 26 October 2026

- `npm run typecheck`, `npm run lint`, `npm run build`: passed from `frontend/`.
- `npm test`: 33 normal regression tests passed, covering shared-map finding selection, filtering, location-pending records, invalid catalogs, responsive cards and existing map/LunchBox behavior.
- `npm test -- --config playwright.live.config.ts findings-live.spec.ts --output test-results/live-findings`: one live Google check passed. Verified 21 rendered finding markers, selection into the shared card, independent layer visibility and survey-image loading. Desktop/mobile screenshots were inspected. The overview has overlapping markers; the list and zoom controls remain available for selecting nearby features.
- `python tools/import_aerial_findings.py Aerial_Intelligence/Drone_First_Flight/reviews/map_findings_v1`: validated 58 catalog/provenance identities and preview hashes in dry-run mode; database unchanged.
- Python AST parsing passed for the builder, importer and aerial API module. This is syntax validation, not a backend persistence or authorization test.
- `git diff --check`: passed after removing trailing blank lines.
## Validation — 1 November 2026

Executed from `frontend/`: `npm run typecheck`, `npm run lint`, and `npm run build` passed. `npm test` completed with 57/59 passing: the LunchBox test used the former navigation label (updated and passing on rerun); the unrelated legacy Chatbot-history test failed because its text selector matches both an accessibility announcer and the transcript. `npm test -- overview.spec.ts lunchbox.spec.ts` then passed all 10 tests, covering catalog counts, map-filter reload, invalid/empty catalog retry, desktop/mobile navigation and session retention. Desktop (1440px) and mobile (390px) homepage screenshots were visually reviewed; a squeezed mobile row was corrected and rechecked. `git diff --check` passed. These checks use local fixtures/mocks and do not establish live backend or provider readiness.
