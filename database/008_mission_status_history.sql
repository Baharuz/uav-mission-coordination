BEGIN;

CREATE TABLE public.mission_status_history (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  mission_id bigint NOT NULL REFERENCES public.missions(id) ON DELETE CASCADE,
  old_status text NOT NULL,
  new_status text NOT NULL,
  changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  CHECK (old_status <> new_status)
);

CREATE INDEX mission_status_history_mission_idx
  ON public.mission_status_history (mission_id, id);

CREATE FUNCTION public.record_mission_status_change()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
  INSERT INTO public.mission_status_history (mission_id, old_status, new_status)
  VALUES (NEW.id, OLD.status, NEW.status);
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION public.record_mission_status_change() FROM PUBLIC;
GRANT SELECT ON public.mission_status_history TO uav_app;

CREATE TRIGGER mission_status_history_after_update
AFTER UPDATE ON public.missions
FOR EACH ROW
WHEN (OLD.status IS DISTINCT FROM NEW.status)
EXECUTE FUNCTION public.record_mission_status_change();

COMMIT;
