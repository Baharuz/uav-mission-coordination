BEGIN;

-- Legacy and direct PX4 writers can omit the AMQP event identifier.
ALTER TABLE public.telemetry ADD COLUMN IF NOT EXISTS event_id uuid;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.telemetry'::regclass
      AND conname = 'telemetry_event_id_key'
      AND contype = 'u'
  ) THEN
    ALTER TABLE public.telemetry ADD CONSTRAINT telemetry_event_id_key UNIQUE (event_id);
  END IF;
END;
$$;

COMMIT;
