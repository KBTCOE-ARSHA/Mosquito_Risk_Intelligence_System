# Ubuntu persistent storage pilot

This is a private backend foundation, separate from WebODM. The `/lunchbox` dashboard page reads KBTCOE's registered survey and device observations from it. Overview retains demo statistics; Sites & Map defaults to an aerial findings catalog with explicit demo mode. Device-scoped LunchBox ingestion is implemented and tested with simulations; no physical LunchBox, operational aerial field workflow, chatbot, per-user accounts or public production upload service is deployed in this pilot. See [the LunchBox contract and setup](LUNCHBOX_INTEGRATION.md).

Scope clarification, 26 October 2026: the incoming [ARSHA deployment stack](../deploy/DEPLOYMENT.md) is separate and runs Chatbot/Ollama/Caddy with its own SQLite/vector/evidence storage. React now embeds/links its UI, but that does not deploy it on this Ubuntu pilot or share staff identity. Vite dev/preview sends `/api/*` to `STORAGE_API_TARGET` (default loopback `8091`), while Chatbot routes now go through the optional main-backend adapter using backend `CHATBOT_BASE_URL` (default `8000`). The existing deployment has not received that adapter; see [service setup and failure containment](CHATBOT_SERVICE.md). The ARSHA Caddy `/api/*` handler currently goes to Chatbot and has no private pilot connection. No deployment, aerial migration/import or change to WebODM is performed by this routing integration.

## Server layout

| Purpose | Server location |
| --- | --- |
| Source and deployment | `/home/kbtcoe/mosquito-surveillance` |
| PostgreSQL/PostGIS database on NVMe-backed root filesystem | `/home/kbtcoe/mosquito-surveillance/postgres` |
| HDD evidence files | `/data/Arsha_Project/mosquito-surveillance/evidence` |
| HDD backup snapshots | `/data/Arsha_Project/mosquito-surveillance/backups` |
| Protected credentials | `/home/kbtcoe/mosquito-surveillance/deploy/ubuntu/.env` |

Docker project: `mosquito-storage-pilot`. The database has no published host port. The API is published only on Ubuntu loopback at `127.0.0.1:8091`. No existing WebODM containers or database are reused. Images and container build layers also consume SSD space in Docker's existing root directory.

## Executed validation — 21 October 2026

Validated on `kbt-server`: authenticated survey/site creation, evidence upload and exact-byte download; rejection of unauthenticated requests, invalid coordinates, invalid image content and uploads above 25 MiB; exclusion of synthetic records from normal listings; retained records/files after restarting both pilot containers; coordinated database/file backup and isolated restore with verified checksums, record relationships and audit history. Existing WebODM containers retained their uptime. Available disk space after initial deployment was approximately 33 GiB on root and 816 GiB on `/data`.

Initial verified backup: `/data/Arsha_Project/mosquito-surveillance/backups/20261021T012701Z`. This is a manual validation snapshot, not a scheduled or external backup.

After the KBTCOE/LunchBox addition, all 398 survey assets were matched by SHA-256; device isolation, parallel retry deduplication, image acknowledgements, zero/failure distinction, closed-deployment delayed uploads, credential revocation and offline outbox recovery passed against the real API. The 26-test frontend suite, lint and build were checked; the real Ubuntu API was also read through the local frontend on desktop/mobile. The post-integration backup `/data/Arsha_Project/mosquito-surveillance/backups/20261021T021053Z` restored successfully with the LunchBox image/checksum and unreviewed/test flags intact. Synthetic device credentials were revoked after testing. No real ground observations were created.

## Access from Windows

**27 October deployed session update:** the LunchBox page exchanges the operator token for an eight-hour read-only browser session. The matching API update, including `backend/operator_session.py`, is deployed; no migration was needed. Sessions are process-local and end when the single API worker restarts. See [browser-session contract and transport requirements](LUNCHBOX_INTEGRATION.md#browser-session-contract). The following token retrieval remains applicable for initial sign-in and bearer-authenticated API tools.

Keep an SSH tunnel open in PowerShell:

```powershell
ssh -N -L 8091:127.0.0.1:8091 kbt-server
```

Open [API documentation](http://127.0.0.1:8091/docs) or [health status](http://127.0.0.1:8091/health). If local port 8091 is occupied, use `-L 18091:127.0.0.1:8091`, open port 18091 locally and set `STORAGE_API_TARGET=http://127.0.0.1:18091` in `frontend/.env.local` before restarting Vite.

To view the pilot operator token privately on your own terminal:

```powershell
ssh kbt-server "sed -n 's/^OPERATOR_TOKEN=//p' ~/mosquito-surveillance/deploy/ubuntu/.env"
```

Use **Authorize** in the API docs or connect through `/lunchbox` in the local frontend and enter that token. Do not send it in chat, commit it, or add it to a Vite environment variable: Vite variables are included in browser assets. This is a shared operator credential suitable only for a private pilot. Operator actions are attributed to `pilot-operator`; device ingestion records the device ID. Device-specific credentials and isolation now exist; individual officer accounts and permissions remain required before operational use.

## API scope

### Browser-session deployment — 27 October 2026

Authorized deployment updated only `app.py` authorization/session wiring, the new `operator_session.py` and the Docker copy instruction in the private pilot. The server's existing source was used as the patch base, excluding unrelated local aerial/Chatbot imports and dependency changes. The deployed image adds the two Python files on top of the exact previous API image; no dependency installation or Python/base-image upgrade is in the final image. Only `docker compose up -d --no-deps --no-build --wait --wait-timeout 60 api` was used for cutover. No database migration, compose/environment change, device provisioning, observation/evidence creation or WebODM operation was performed.

Release artifacts are under `/home/kbtcoe/mosquito-surveillance/releases/lunchbox-session-20261027-01/`: `backend-before/`, `backend-staged/`, the deployment `Dockerfile.session`, candidate validation/cutover scripts, before/after image IDs and the pre-cutover container inventory. These preserve source/image rollback material, not a new database or evidence backup.

| Artifact | Recorded value |
| --- | --- |
| Previous image / rollback tag | `sha256:3a0c22bcbd53987ff52b2c9c3b999c8ee4ae4947293f385ed4b09687b00d60a7` / `mosquito-storage-pilot-api:rollback-lunchbox-session-20261027-01` |
| Deployed image / release tag | `sha256:1d70d3be43cc11205b4258f47714ace6e1e914edbeef70b787e46d0b32a25d1e` / `mosquito-storage-pilot-api:lunchbox-session-20261027-01` |
| Deployed `app.py` SHA-256 | `3c2a3b9c19286dbda83b65f9d0047ebf97e5a171d8a0e62757a7c9abedbc2f92` |
| Deployed `operator_session.py` SHA-256 | `9cc41b63b966139927ca1b71bcb34593859ea98fc48278f9f80809b9194914fd` |

Fresh checks: isolated candidate imports/routes, form protection, cookie flags, read-only authorization and revocation passed before cutover; the running API is healthy and its source matches the staged files. Live browser checks through the user's `localhost:5175` frontend passed sign-in, real inventory reads, navigation/reload restore, storage exclusion, cookie flags, denial of generic site access, desktop/mobile layout, sign-out and rejection of a revoked-cookie replay. The database and all five pre-existing WebODM container IDs remained unchanged. The verification session was signed out at the end. No fresh persistence/restore or source-imagery checks were run.

For rollback, restore `app.py` and `Dockerfile` from `backend-before/`, retag the preserved rollback image as `mosquito-storage-pilot-api:latest`, and recreate only `api` with `--no-deps --no-build`. The additional session module can remain unused. The release's cutover script includes this image/source rollback automatically if startup/health fails.

### Storage endpoints

- `POST /surveys`: name, source (`Drone`, `Field`, `LunchBox`, `Test`), optional timezone-qualified capture time and `is_test`.
- `GET /surveys`: newest surveys, hiding tests by default.
- `POST /sites`: label, latitude, longitude, `is_test`; creates a `Potential` site.
- `GET /sites`: newest sites, hiding tests by default.
- `GET /sites/{id}`: site and linked evidence metadata.
- `POST /evidence`: send **raw image bytes** as the request body, with `site_id`, `survey_id`, `filename` and `note` query parameters. It is not a multipart form endpoint.
- `GET /evidence/{id}/file`: authenticated download.

Uploads are limited to 25 MiB and 50 million pixels, allowing JPEG, PNG and TIFF image formats after content checks. This is an evidence-image endpoint, not a bulk GeoTIFF, tiled-survey, point-cloud or raw-drone ingestion pipeline. It does not promise geospatial validation, virus scanning or AI analysis. The original client filename is metadata; generated UUIDs determine storage paths. The backend retains SHA-256, file size and an audit event. Human review and site-state transitions are future work.

The synthetic storage check is marked `is_test=true` on its survey and site, has source `Test`, and does not represent a real observation. To view it, request `/sites?include_test=true`. The real college survey is registered separately by checksum-verified references to the existing imagery; this image-upload endpoint does not import it.

## Operations

On Ubuntu:

```sh
cd ~/mosquito-surveillance/deploy/ubuntu
docker compose ps
docker compose logs --tail=50 api
python3 smoke.py --verify-only
```

`python3 smoke.py` creates a **new** synthetic validation record and checks unauthenticated access, coordinate validation, normal-list exclusion, valid/invalid image upload, upload-size rejection, exact download bytes and evidence linkage. Use `--verify-only` for routine checks without adding records.

The initial SQL and migrations run when PostgreSQL's data directory is empty. Existing deployments apply additive migrations with `python3 migrate.py`; editing `schema.sql` alone does not migrate an existing database. The API role can read/insert application records and has narrowly scoped update rights for device revocation and deployment closure; it cannot administer the database. Dependencies are recorded in `backend/requirements.lock.txt`; the Dockerfile installs that lock. Record image digests before an upgrade.

## Backup and isolated restore check

Run on Ubuntu from the deployment directory:

```sh
sh backup.sh
python3 verify-restore.py /data/Arsha_Project/mosquito-surveillance/backups/TIMESTAMP
```

`backup.sh` briefly stops **only the pilot API**, dumps PostgreSQL, archives evidence, writes SHA-256 manifests and restarts the API on exit. This snapshot strategy assumes the API is the only evidence/database writer. It must be revised before adding device ingestion workers or other writers. Run it only while the pilot API is intended to be running.

`verify-restore.py` validates the manifest, restores the dump to a uniquely named temporary database in the pilot database container, extracts evidence to a temporary HDD directory, checks the synthetic record, its linked site/survey, audit history and exact file checksum, then removes those temporary restore resources. It does not replace the live database or evidence.

These snapshots are on the same HDD as the evidence. **External backups and scheduled backup retention are not configured.** Copy snapshots and a separately protected copy of configuration/source to a different physical device or remote host. The `.env` contains secrets and must be backed up securely, outside public file storage. Disk monitoring and backup scheduling are required before real operational data intake.

For disaster recovery, deploy the same source/image versions to a clean destination, recreate roles/configuration, restore the database dump into a new empty database, restore the evidence archive into its matching directory, verify checksums/linkage, then switch the API to that recovered pair. Never restore over the only live copy.

## Next integration steps

1. Add individual user authentication and complete live-data integration beyond the new `/lunchbox` page.
2. Extend the real survey registry with controlled bulk import, asset delivery and source-imagery backups.
3. Provision the actual LunchBox, its measured deployment location, model contract, network access and supervised outbox service.
4. Add assignments, review decisions, intervention/follow-up records and state-transition validation.
5. Add approved documents and permission-aware retrieval for chatbot answers, with live operational queries routed through the backend.
