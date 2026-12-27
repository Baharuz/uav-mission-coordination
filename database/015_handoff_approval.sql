BEGIN;

ALTER TABLE mission_handoff_history
  ADD COLUMN IF NOT EXISTS approved_at timestamptz;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT FROM pg_constraint
    WHERE conrelid = 'mission_handoff_history'::regclass
      AND conname = 'mission_handoff_approval_time_check'
  ) THEN
    ALTER TABLE mission_handoff_history
      ADD CONSTRAINT mission_handoff_approval_time_check CHECK (
        approved_at IS NULL OR (
          outcome = 'accepted' AND accepted_at IS NOT NULL
          AND lease_expires_at IS NOT NULL
          AND approved_at >= accepted_at AND approved_at < lease_expires_at
        )
      );
  END IF;
END;
$$;

COMMIT;
