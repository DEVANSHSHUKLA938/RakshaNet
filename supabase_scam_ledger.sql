-- =============================================================================
-- RakshaNet India 3.0 — Phase 2 (Step 19): Crowdsourced Scam Entity Ledger
-- Author: Devansh Shukla (Solo Architect, RakshaNet India)
-- Budget: ₹0 (Supabase PostgreSQL Free Tier + Strict RLS + DPDP Privacy Hashing)
-- =============================================================================

-- 1. Core Scam Entities Table (Masked + Hashed for DPDP Privacy Compliance)
CREATE TABLE IF NOT EXISTS public.scam_entities (
    id BIGSERIAL PRIMARY KEY,
    entity_type TEXT NOT NULL CHECK (
        entity_type IN ('PHONE', 'UPI', 'BANK_ACCOUNT', 'DOMAIN', 'APK_SHA256')
    ),
    entity_hash TEXT NOT NULL UNIQUE,          -- SHA-256 hex of normalized identifier
    masked_display TEXT NOT NULL,              -- e.g., +91******3210 or ar***@ybl
    scam_category TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (
        scam_category IN (
            'DIGITAL_ARREST',
            'UPI_COLLECT_FRAUD',
            'FAKE_JOB_TASK_SMS',
            'IMPERSONATION_BANK_KYC',
            'INVESTMENT_SCAM',
            'MALICIOUS_APK',
            'PHISHING_DOMAIN',
            'UNKNOWN'
        )
    ),
    report_count INTEGER NOT NULL DEFAULT 0 CHECK (report_count >= 0),
    verified_count INTEGER NOT NULL DEFAULT 0 CHECK (verified_count >= 0),
    status TEXT NOT NULL DEFAULT 'WATCHLIST' CHECK (
        status IN ('WATCHLIST', 'PAN_INDIA_RED_FLAG', 'DISPUTED', 'CLEARED')
    ),
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_scam_entities_hash ON public.scam_entities (entity_hash);
CREATE INDEX IF NOT EXISTS idx_scam_entities_status ON public.scam_entities (status, last_seen_at DESC);

-- 2. Individual Citizen Reports Table (1 Report Per Entity Per Anonymized Reporter)
CREATE TABLE IF NOT EXISTS public.scam_reports (
    id BIGSERIAL PRIMARY KEY,
    entity_id BIGINT NOT NULL REFERENCES public.scam_entities(id) ON DELETE CASCADE,
    reporter_hash TEXT NOT NULL,               -- SHA-256 of reporter ID/IP (anti-spam, zero PII)
    channel TEXT NOT NULL DEFAULT 'WEB' CHECK (
        channel IN ('WHATSAPP', 'TELEGRAM', 'WEB', 'EXTENSION', 'API')
    ),
    evidence_summary TEXT NOT NULL CHECK (char_length(evidence_summary) <= 500),
    verified BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_scam_report_per_reporter UNIQUE (entity_id, reporter_hash)
);

CREATE INDEX IF NOT EXISTS idx_scam_reports_entity ON public.scam_reports (entity_id, created_at DESC);

-- 3. Automatic Pan-India Red Flag Promotion Trigger
--    Rule: 3+ verified reports OR 5+ distinct citizen reports => PAN_INDIA_RED_FLAG
CREATE OR REPLACE FUNCTION public.fn_sync_scam_entity_counts()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_entity_id BIGINT;
    v_total INTEGER;
    v_verified INTEGER;
BEGIN
    v_entity_id := COALESCE(NEW.entity_id, OLD.entity_id);

    SELECT COUNT(*), COUNT(*) FILTER (WHERE verified IS TRUE)
      INTO v_total, v_verified
      FROM public.scam_reports
     WHERE entity_id = v_entity_id;

    UPDATE public.scam_entities
       SET report_count = v_total,
           verified_count = v_verified,
           status = CASE
               WHEN status = 'CLEARED' THEN 'CLEARED'
               WHEN v_verified >= 3 OR v_total >= 5 THEN 'PAN_INDIA_RED_FLAG'
               ELSE 'WATCHLIST'
           END,
           last_seen_at = NOW()
     WHERE id = v_entity_id;

    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_sync_scam_entity_counts ON public.scam_reports;
CREATE TRIGGER trg_sync_scam_entity_counts
AFTER INSERT OR UPDATE OR DELETE ON public.scam_reports
FOR EACH ROW
EXECUTE FUNCTION public.fn_sync_scam_entity_counts();

-- 4. Strict Row-Level Security (OWASP API1 BOLA & DPDP Lock)
ALTER TABLE public.scam_entities ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.scam_reports ENABLE ROW LEVEL SECURITY;

-- Public (anon/authenticated) can ONLY read confirmed PAN_INDIA_RED_FLAG alerts
DROP POLICY IF EXISTS "public_read_confirmed_red_flags" ON public.scam_entities;
CREATE POLICY "public_read_confirmed_red_flags"
    ON public.scam_entities
    FOR SELECT
    TO anon, authenticated
    USING (status = 'PAN_INDIA_RED_FLAG');

-- Backend service_role has full controlled access to scam_entities
DROP POLICY IF EXISTS "service_role_all_scam_entities" ON public.scam_entities;
CREATE POLICY "service_role_all_scam_entities"
    ON public.scam_entities
    FOR ALL
    TO service_role
    USING (TRUE)
    WITH CHECK (TRUE);

-- Raw citizen reports table is strictly locked to service_role only (zero public read/write)
DROP POLICY IF EXISTS "service_role_all_scam_reports" ON public.scam_reports;
CREATE POLICY "service_role_all_scam_reports"
    ON public.scam_reports
    FOR ALL
    TO service_role
    USING (TRUE)
    WITH CHECK (TRUE);

-- 5. Fast Privacy-Safe Hash Lookup RPC for Website Hub / Extension / Bots
CREATE OR REPLACE FUNCTION public.lookup_scam_entity_by_hash(p_hash TEXT)
RETURNS TABLE (
    entity_type TEXT,
    masked_display TEXT,
    scam_category TEXT,
    report_count INTEGER,
    verified_count INTEGER,
    status TEXT,
    last_seen_at TIMESTAMPTZ
)
LANGUAGE sql
STABLE
SECURITY DEFINER
AS $$
    SELECT e.entity_type,
           e.masked_display,
           e.scam_category,
           e.report_count,
           e.verified_count,
           e.status,
           e.last_seen_at
      FROM public.scam_entities e
     WHERE e.entity_hash = p_hash
       AND e.status = 'PAN_INDIA_RED_FLAG'
     LIMIT 1;
$$;
