BEGIN;
SELECT pg_advisory_xact_lock(7310421);
CREATE TABLE IF NOT EXISTS aerial_staff (
    id uuid PRIMARY KEY, name text NOT NULL, role text NOT NULL CHECK(role IN ('officer','field_worker')),
    token_hash text NOT NULL UNIQUE, revoked_at timestamptz, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS aerial_findings (
    id text PRIMARY KEY, catalog jsonb NOT NULL, provenance jsonb NOT NULL,
    package_sha256 text NOT NULL, imported_at timestamptz NOT NULL DEFAULT now(),
    site_id uuid REFERENCES sites(id)
);
CREATE TABLE IF NOT EXISTS aerial_cases (
    site_id uuid PRIMARY KEY REFERENCES sites(id), revision integer NOT NULL DEFAULT 0,
    state text NOT NULL DEFAULT 'Potential' CHECK(state IN (
      'Potential','UnderReview','NeedsVerification','LowPriority','Rejected','VerificationAssigned',
      'EvidenceRecorded','Verified','Inconclusive','InterventionPlanned','InterventionInProgress',
      'InterventionCompleted','FollowUpDue','Reassessed','Monitoring','NeedsFurtherAction')),
    assignee_id uuid REFERENCES aerial_staff(id), due_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS aerial_events (
    id uuid PRIMARY KEY, site_id uuid NOT NULL REFERENCES aerial_cases(site_id),
    revision integer NOT NULL, action text NOT NULL, actor text NOT NULL,
    payload jsonb NOT NULL, payload_sha256 text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(site_id,revision)
);
CREATE TABLE IF NOT EXISTS aerial_attachments (
    id uuid PRIMARY KEY, site_id uuid NOT NULL REFERENCES aerial_cases(site_id),
    storage_key text NOT NULL UNIQUE, sha256 text NOT NULL, media_type text NOT NULL,
    size_bytes bigint NOT NULL, actor text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT,INSERT ON aerial_attachments TO mosquito_api;
GRANT SELECT,INSERT ON aerial_staff,aerial_findings,aerial_cases,aerial_events TO mosquito_api;
GRANT UPDATE(revoked_at) ON aerial_staff TO mosquito_api;
GRANT UPDATE(site_id) ON aerial_findings TO mosquito_api;
GRANT UPDATE(revision,state,assignee_id,due_at,updated_at) ON aerial_cases TO mosquito_api;
INSERT INTO schema_migrations(version) VALUES ('003_aerial_workflow') ON CONFLICT DO NOTHING;
COMMIT;
