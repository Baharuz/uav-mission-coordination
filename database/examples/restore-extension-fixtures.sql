-- Only for the fresh, isolated databases in verify-database-profiles.py.
-- 003_seed.sql assigns drone 1 to mission 1. Exercise both handoff outcomes.
BEGIN;
UPDATE telemetry SET north_m=5, east_m=3, down_m=-8, coordinate_frame='LOCAL_NED',
  measurement_timestamp=recorded_at, mission_frame_id='test-grid', mission_north_m=5,
  mission_east_m=3, mission_down_m=-8, horizontal_uncertainty_m=0.25,
  uncertainty_received_at=recorded_at, uncertainty_source='fixture' WHERE id=1;

INSERT INTO mission_handoff_history
  (mission_id, version, previous_owner, new_owner, accepted_at, lease_expires_at,
   approved_at, outcome, error_reason, method, decision_reason, observations)
VALUES
  (1,1,1,2,NULL,NULL,NULL,'failed','timeout','threshold','low battery','{"battery":19}'),
  (1,2,1,2,now(),now()+interval '5 minutes',now(),'accepted',NULL,
   'threshold','retry succeeded','{"battery":18}');

\if :grid
INSERT INTO mission_assignments(mission_id,drone_id,operator_id) VALUES (1,2,2);
INSERT INTO sitl_mission_runs(mission_id,drone_id,altitude_m,mission_frame_id)
VALUES (1,1,8,'test-grid'), (1,2,8,'test-grid');
INSERT INTO sitl_mission_cells(mission_id,cell_row,cell_column,drone_id,visit_order,north_m,east_m)
VALUES (1,1,1,1,1,5,3);
\if :sitl
INSERT INTO sitl_cell_authority(mission_id,cell_row,cell_column,owner_id,version,accepted_at,lease_expires_at)
VALUES (1,1,1,1,1,now(),now()+interval '5 minutes');

DO $$
BEGIN
  IF release_sitl_cell_authority(1,1,1,1,1) <> 'released' THEN
    RAISE EXCEPTION 'Initial owner could not release the cell';
  END IF;
  IF accept_sitl_cell_authority(1,1,1,2,1,now()+interval '1 minute',interval '5 minutes') <> 'accepted' THEN
    RAISE EXCEPTION 'Cell transfer failed';
  END IF;
  IF NOT EXISTS (SELECT FROM sitl_cell_authority WHERE mission_id=1 AND cell_row=1
                 AND cell_column=1 AND owner_id=2 AND version=2) THEN
    RAISE EXCEPTION 'Expected owner 2 and version 2 after transfer';
  END IF;
  IF release_sitl_cell_authority(1,1,1,1,1) <> 'stale_version' THEN
    RAISE EXCEPTION 'Stale owner request was not rejected';
  END IF;
END $$;
INSERT INTO sitl_common_return_event(mission_id,reason) VALUES (1,'Survey complete');
INSERT INTO sitl_return_outcomes(mission_id,drone_id,classification,landed_at,remaining_battery_pct)
VALUES (1,1,'early_return',now(),18), (1,2,'common_return',now(),51);
\endif
UPDATE sitl_mission_runs SET state='landed' WHERE mission_id=1;
CALL complete_mission(1);
\endif
COMMIT;
