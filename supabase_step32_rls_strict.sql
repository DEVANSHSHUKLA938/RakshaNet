-- Step 32: Strict Supabase RLS (anon = SELECT only, service_role = full write)
ALTER TABLE public.ledger ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
  pol RECORD;
BEGIN
  FOR pol IN
    SELECT policyname
    FROM pg_policies
    WHERE schemaname = 'public' AND tablename = 'ledger'
  LOOP
    EXECUTE format('DROP POLICY IF EXISTS %I ON public.ledger;', pol.policyname);
  END LOOP;
END $$;

REVOKE INSERT, UPDATE, DELETE ON public.ledger FROM anon, authenticated;
GRANT SELECT ON public.ledger TO anon, authenticated;
GRANT ALL ON public.ledger TO service_role;

CREATE POLICY "ledger_anon_read_only"
  ON public.ledger
  FOR SELECT
  TO anon, authenticated
  USING (true);

CREATE POLICY "ledger_service_role_all"
  ON public.ledger
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);
