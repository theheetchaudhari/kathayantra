-- Kathayantra — Migration 003: Row Level Security & Explicit Privileges
-- Enables RLS on all 9 application tables, revokes default public/anon access,
-- grants explicit least-privilege table permissions (required when Data API
-- auto-exposure is disabled), and defines scoped policies using TO authenticated
-- and (select auth.uid()) for InitPlan caching.
--
-- Rollback (manual): DROP POLICY statements below; REVOKE grants.
-- Do NOT disable RLS on user-accessible tables in production.

-- Enable RLS on all tables in public
ALTER TABLE public.recordings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.processing_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transcript_segments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.topics ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.knowledge_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evidence_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.qa_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.qa_message_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.api_usage_logs ENABLE ROW LEVEL SECURITY;

-- Function privileges: trigger function must remain executable by roles that write
-- to recordings/processing_jobs (SECURITY INVOKER), not PUBLIC or anon.
REVOKE ALL ON FUNCTION public.set_updated_at() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.set_updated_at() TO authenticated, service_role;

-- Explicit table privilege reset (defense-in-depth)
REVOKE ALL ON TABLE
  public.recordings,
  public.processing_jobs,
  public.transcript_segments,
  public.topics,
  public.knowledge_items,
  public.evidence_links,
  public.qa_messages,
  public.qa_message_evidence,
  public.api_usage_logs
FROM PUBLIC, anon, authenticated;

-- Backend/worker service_role privileges (BYPASSRLS + table grants)
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
  public.recordings,
  public.processing_jobs,
  public.transcript_segments,
  public.topics,
  public.knowledge_items,
  public.evidence_links,
  public.qa_messages,
  public.qa_message_evidence,
  public.api_usage_logs
TO service_role;

-- Authenticated least-privilege table grants
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.recordings TO authenticated;
GRANT SELECT ON TABLE
  public.processing_jobs,
  public.transcript_segments,
  public.topics,
  public.knowledge_items,
  public.evidence_links,
  public.qa_message_evidence
TO authenticated;
GRANT SELECT, INSERT, DELETE ON TABLE public.qa_messages TO authenticated;
-- Intentionally NO grants on public.api_usage_logs for authenticated or anon.

-- ── 1. recordings policies ───────────────────────────────────────
CREATE POLICY recordings_select_own
  ON public.recordings
  FOR SELECT
  TO authenticated
  USING (user_id = (SELECT auth.uid()));

CREATE POLICY recordings_insert_own
  ON public.recordings
  FOR INSERT
  TO authenticated
  WITH CHECK (user_id = (SELECT auth.uid()));

CREATE POLICY recordings_update_own
  ON public.recordings
  FOR UPDATE
  TO authenticated
  USING (user_id = (SELECT auth.uid()))
  WITH CHECK (user_id = (SELECT auth.uid()));

CREATE POLICY recordings_delete_own
  ON public.recordings
  FOR DELETE
  TO authenticated
  USING (user_id = (SELECT auth.uid()));

-- ── 2. processing_jobs policies ──────────────────────────────────
CREATE POLICY processing_jobs_select_own
  ON public.processing_jobs
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.id = recording_id
        AND r.user_id = (SELECT auth.uid())
    )
  );

-- ── 3. transcript_segments policies ──────────────────────────────
CREATE POLICY transcript_segments_select_own
  ON public.transcript_segments
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.id = recording_id
        AND r.user_id = (SELECT auth.uid())
    )
  );

-- ── 4. topics policies ───────────────────────────────────────────
CREATE POLICY topics_select_own
  ON public.topics
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.id = recording_id
        AND r.user_id = (SELECT auth.uid())
    )
  );

-- ── 5. knowledge_items policies ──────────────────────────────────
CREATE POLICY knowledge_items_select_own
  ON public.knowledge_items
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.id = recording_id
        AND r.user_id = (SELECT auth.uid())
    )
  );

-- ── 6. evidence_links policies ───────────────────────────────────
CREATE POLICY evidence_links_select_own
  ON public.evidence_links
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.id = recording_id
        AND r.user_id = (SELECT auth.uid())
    )
  );

-- ── 7. qa_messages policies ──────────────────────────────────────
CREATE POLICY qa_messages_select_own
  ON public.qa_messages
  FOR SELECT
  TO authenticated
  USING (
    user_id = (SELECT auth.uid())
    AND EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.id = recording_id
        AND r.user_id = (SELECT auth.uid())
    )
  );

-- Authenticated users may only insert their own prompt messages (role = 'user').
-- Assistant responses and citations are written by the backend service role.
CREATE POLICY qa_messages_insert_own_user_message
  ON public.qa_messages
  FOR INSERT
  TO authenticated
  WITH CHECK (
    role = 'user'
    AND user_id = (SELECT auth.uid())
    AND EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.id = recording_id
        AND r.user_id = (SELECT auth.uid())
    )
  );

CREATE POLICY qa_messages_delete_own
  ON public.qa_messages
  FOR DELETE
  TO authenticated
  USING (
    user_id = (SELECT auth.uid())
    AND EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.id = recording_id
        AND r.user_id = (SELECT auth.uid())
    )
  );

-- ── 8. qa_message_evidence policies ──────────────────────────────
CREATE POLICY qa_message_evidence_select_own
  ON public.qa_message_evidence
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.id = recording_id
        AND r.user_id = (SELECT auth.uid())
    )
  );

-- ── 9. api_usage_logs ────────────────────────────────────────────
-- RLS is enabled with zero policies for anon/authenticated.
-- Only backend/worker service_role (BYPASSRLS) and DB owner can access it.
