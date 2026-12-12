-- Run in Supabase SQL Editor for Multi-Tenant RLS + Audit Logs
CREATE TABLE IF NOT EXISTS public.audit_logs (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tenant_id TEXT NOT NULL DEFAULT 'public',
  action TEXT NOT NULL,
  target TEXT,
  status TEXT DEFAULT 'OK',
  ts BIGINT NOT NULL
);
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ledger ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'public';
ALTER TABLE public.ledger ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "public_read_ledger" ON public.ledger;
CREATE POLICY "public_read_ledger" ON public.ledger FOR SELECT USING (tenant_id = 'public');
DROP POLICY IF EXISTS "service_all_audit" ON public.audit_logs;
CREATE POLICY "service_all_audit" ON public.audit_logs FOR ALL USING (auth.role() = 'service_role');
NOTIFY pgrst, 'reload schema';
