-- Run as the database owner on an isolated seeded database after 009.
\set ON_ERROR_STOP on
SET ROLE uav_app;

BEGIN;
INSERT INTO missions(name, created_by)
SELECT 'Transaction procedure demo', id FROM users WHERE email = 'admin@example.test'
RETURNING id AS demo_mission_id \gset
SELECT id AS demo_drone_id, battery_percent AS original_battery FROM drones WHERE serial_number = 'UAV-002' \gset
SELECT id AS demo_operator_id FROM users WHERE email = 'pilot@example.test' \gset
CALL assign_drone(:demo_mission_id, :demo_drone_id, :demo_operator_id);
COMMIT;

SELECT EXISTS (
  SELECT 1 FROM mission_assignments
  WHERE mission_id = :demo_mission_id AND drone_id = :demo_drone_id
    AND operator_id = :demo_operator_id
) AS committed_assignment \gset
\if :committed_assignment
  \echo COMMIT: committed assignment is visible.
\else
  \echo COMMIT verification failed.
  SELECT 1 / 0;
\endif

-- A valid update creates history. A later CHECK violation aborts both changes.
BEGIN;
UPDATE missions SET status = 'active', started_at = now() WHERE id = :demo_mission_id;
SELECT count(*) AS history_before_error
FROM mission_status_history WHERE mission_id = :demo_mission_id \gset
\set ON_ERROR_STOP off
UPDATE drones SET battery_percent = 101 WHERE id = :demo_drone_id;
\set failure_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK;

SELECT :'failure_state' = '23514'
  AND :history_before_error = 2
  AND (SELECT status = 'planned' AND started_at IS NULL FROM missions WHERE id = :demo_mission_id)
  AND (SELECT battery_percent = :original_battery FROM drones WHERE id = :demo_drone_id)
  AND (SELECT count(*) = 1 AND bool_and(previous_status IS NULL AND new_status = 'planned')
       FROM mission_status_history WHERE mission_id = :demo_mission_id)
  AS rollback_confirmed \gset
\if :rollback_confirmed
  \echo ROLLBACK: SQLSTATE 23514; mission, battery and newly inserted history were rolled back.
\else
  \echo ROLLBACK verification failed.
  SELECT 1 / 0;
\endif

BEGIN;
UPDATE missions SET status = 'active', started_at = now() WHERE id = :demo_mission_id;
UPDATE missions SET status = status WHERE id = :demo_mission_id;
UPDATE drones SET status = 'active' WHERE id = :demo_drone_id;
CALL complete_mission(:demo_mission_id);
COMMIT;

SELECT (SELECT status = 'completed' AND completed_at IS NOT NULL FROM missions WHERE id = :demo_mission_id)
  AND (SELECT status = 'idle' FROM drones WHERE id = :demo_drone_id)
  AND (SELECT array_agg(coalesce(previous_status, 'initial') || ' -> ' || new_status ORDER BY id)
       FROM mission_status_history WHERE mission_id = :demo_mission_id)
       = ARRAY['initial -> planned', 'planned -> active', 'active -> completed'] AS completion_confirmed \gset
\if :completion_confirmed
  \echo PROCEDURE: mission completed, assigned drone idle, initial history entry and exactly two transitions.
\else
  \echo Procedure or trigger verification failed.
  SELECT 1 / 0;
\endif

SELECT previous_status, new_status, changed_at
FROM mission_status_history WHERE mission_id = :demo_mission_id ORDER BY id;
RESET ROLE;
