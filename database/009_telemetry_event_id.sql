BEGIN;

-- Direct PX4 writers and existing history may omit an AMQP event identifier.
ALTER TABLE public.telemetry ADD COLUMN event_id uuid UNIQUE;

COMMIT;
