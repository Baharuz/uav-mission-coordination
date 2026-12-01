-- Run on a migrated database. All test fixtures roll back.
BEGIN;
DO $$
DECLARE
    operator_id BIGINT;
    mission_a BIGINT;
    mission_b BIGINT;
    drone_a INTEGER;
    drone_b INTEGER;
    assignment_a BIGINT;
    assignment_b BIGINT;
    rejected BOOLEAN;
BEGIN
    INSERT INTO users(full_name,email) VALUES ('Test Operator','schema-test@example.invalid') RETURNING id INTO operator_id;
    INSERT INTO missions(name,created_by) VALUES ('Test A',operator_id) RETURNING id INTO mission_a;
    INSERT INTO missions(name,created_by) VALUES ('Test B',operator_id) RETURNING id INTO mission_b;
    INSERT INTO drones(name,battery,status) VALUES ('SCHEMA-TEST-A',80,'idle') RETURNING id INTO drone_a;
    INSERT INTO drones(name,battery,status) VALUES ('SCHEMA-TEST-B',90,'idle') RETURNING id INTO drone_b;
    INSERT INTO mission_assignments(mission_id,drone_id,status,accepted_at,lease_expires_at)
    VALUES (mission_a,drone_a,'active',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP + INTERVAL '10 minutes') RETURNING id INTO assignment_a;
    INSERT INTO mission_assignments(mission_id,drone_id,lease_expires_at)
    VALUES (mission_b,drone_b,CURRENT_TIMESTAMP + INTERVAL '10 minutes') RETURNING id INTO assignment_b;
    INSERT INTO mission_cells(mission_id,cell_code,local_x,local_y) VALUES (mission_a,'A1',0,0);
    INSERT INTO telemetry_records(drone_id,assignment_id,battery,local_x,local_y,altitude)
    VALUES (drone_a,assignment_a,75,0,0,10);
    INSERT INTO energy_evaluations(drone_id,assignment_id,method,battery_percent,decision)
    VALUES (drone_a,assignment_a,'fixed_threshold',75,'continue');
    INSERT INTO handover_events(mission_id,from_assignment_id,reason,status,failure_reason)
    VALUES (mission_a,assignment_a,'low_battery','failed','No eligible candidate');

    rejected := FALSE;
    BEGIN
        INSERT INTO drones(name,battery,status) VALUES ('BAD-BATTERY',101,'idle');
    EXCEPTION WHEN check_violation THEN rejected := TRUE; END;
    IF NOT rejected THEN RAISE EXCEPTION 'Battery constraint failed'; END IF;
    rejected := FALSE;
    BEGIN
        INSERT INTO missions(name,created_by) VALUES ('Missing user',-1);
    EXCEPTION WHEN foreign_key_violation THEN rejected := TRUE; END;
    IF NOT rejected THEN RAISE EXCEPTION 'User FK failed'; END IF;
    rejected := FALSE;
    BEGIN
        INSERT INTO mission_cells(mission_id,cell_code,local_x,local_y) VALUES (mission_a,'A1',1,1);
    EXCEPTION WHEN unique_violation THEN rejected := TRUE; END;
    IF NOT rejected THEN RAISE EXCEPTION 'Cell uniqueness failed'; END IF;
    rejected := FALSE;
    BEGIN
        INSERT INTO mission_assignments(mission_id,drone_id,status,accepted_at,lease_expires_at)
        VALUES (mission_a,drone_b,'active',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP + INTERVAL '10 minutes');
    EXCEPTION WHEN unique_violation THEN rejected := TRUE; END;
    IF NOT rejected THEN RAISE EXCEPTION 'Duplicate active mission accepted'; END IF;
    rejected := FALSE;
    BEGIN
        INSERT INTO mission_assignments(mission_id,drone_id,status,accepted_at,lease_expires_at)
        VALUES (mission_b,drone_a,'active',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP + INTERVAL '10 minutes');
    EXCEPTION WHEN unique_violation THEN rejected := TRUE; END;
    IF NOT rejected THEN RAISE EXCEPTION 'Duplicate active drone accepted'; END IF;
    rejected := FALSE;
    BEGIN
        INSERT INTO telemetry_records(drone_id,assignment_id,battery,local_x,local_y,altitude)
        VALUES (drone_b,assignment_a,70,0,0,0);
    EXCEPTION WHEN foreign_key_violation THEN rejected := TRUE; END;
    IF NOT rejected THEN RAISE EXCEPTION 'Cross-drone telemetry accepted'; END IF;
    rejected := FALSE;
    BEGIN
        INSERT INTO handover_events(mission_id,from_assignment_id,to_assignment_id,reason)
        VALUES (mission_a,assignment_a,assignment_b,'manual');
    EXCEPTION WHEN foreign_key_violation THEN rejected := TRUE; END;
    IF NOT rejected THEN RAISE EXCEPTION 'Cross-mission handover accepted'; END IF;
    rejected := FALSE;
    BEGIN
        INSERT INTO energy_evaluations(drone_id,method,battery_percent,decision)
        VALUES (drone_a,'route_uncertainty',20,'return');
    EXCEPTION WHEN check_violation THEN rejected := TRUE; END;
    IF NOT rejected THEN RAISE EXCEPTION 'Missing energy estimates accepted'; END IF;
    RAISE NOTICE 'Schema integrity checks passed';
END $$;
ROLLBACK;
