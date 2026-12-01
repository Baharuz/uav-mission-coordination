-- Run as a PostgreSQL administrator. Supply distinct passwords outside source control.
-- Example: CREATE ROLE uav_app LOGIN PASSWORD '<secret>';
-- Example: CREATE ROLE uav_viewer LOGIN PASSWORD '<secret>';
-- The role names below must exist before running this file.
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;

GRANT USAGE ON SCHEMA public TO uav_app, uav_viewer;
GRANT SELECT ON v_fleet_status, v_active_missions, v_latest_telemetry,
  v_mission_summary, v_open_alerts, v_users_masked TO uav_app, uav_viewer;
GRANT SELECT, INSERT, UPDATE ON drones, missions, mission_assignments,
  waypoints, telemetry, alerts TO uav_app;
GRANT SELECT ON roles, users TO uav_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO uav_app;
GRANT EXECUTE ON FUNCTION drone_is_available(bigint), mission_duration_minutes(bigint) TO uav_app, uav_viewer;
GRANT EXECUTE ON PROCEDURE assign_drone(bigint, bigint, bigint),
  complete_mission(bigint) TO uav_app;
