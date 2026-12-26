-- Kathayantra — Migration 004: Private Storage Bucket & Policies
-- Configures the private `recordings` bucket and scoped storage.objects policies.
-- Object path layout: {user_id}/{recording_id}/{filename}
-- No public access and no authenticated UPDATE (immutable original audio).
-- Backend service_role handles signed upload/download URLs and post-delete cleanup.
--
-- Rollback (manual):
--   DROP POLICY IF EXISTS recordings_storage_select_own ON storage.objects;
--   DROP POLICY IF EXISTS recordings_storage_insert_own ON storage.objects;
--   DROP POLICY IF EXISTS recordings_storage_delete_own ON storage.objects;
--   (Do NOT delete the bucket if it contains objects.)

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
  'recordings',
  'recordings',
  false,
  52428800, -- 50 MiB (matches MAX_UPLOAD_SIZE_MB=50)
  ARRAY[
    'audio/mpeg',
    'audio/mp3',
    'audio/wav',
    'audio/x-wav',
    'audio/wave',
    'audio/mp4',
    'audio/x-m4a',
    'audio/m4a',
    'audio/aac'
  ]
)
ON CONFLICT (id) DO UPDATE
SET
  public = false,
  file_size_limit = EXCLUDED.file_size_limit,
  allowed_mime_types = EXCLUDED.allowed_mime_types;

CREATE POLICY recordings_storage_select_own
  ON storage.objects
  FOR SELECT
  TO authenticated
  USING (
    bucket_id = 'recordings'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    AND array_length(storage.foldername(name), 1) = 2
    AND EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.user_id = (SELECT auth.uid())
        AND r.storage_path = storage.objects.name
    )
  );

CREATE POLICY recordings_storage_insert_own
  ON storage.objects
  FOR INSERT
  TO authenticated
  WITH CHECK (
    bucket_id = 'recordings'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    AND array_length(storage.foldername(name), 1) = 2
    AND EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.user_id = (SELECT auth.uid())
        AND r.storage_path = storage.objects.name
    )
  );

CREATE POLICY recordings_storage_delete_own
  ON storage.objects
  FOR DELETE
  TO authenticated
  USING (
    bucket_id = 'recordings'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    AND array_length(storage.foldername(name), 1) = 2
    AND EXISTS (
      SELECT 1
      FROM public.recordings r
      WHERE r.user_id = (SELECT auth.uid())
        AND r.storage_path = storage.objects.name
    )
  );
