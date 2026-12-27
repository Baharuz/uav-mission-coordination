"""PostgreSQL persistence for PX4 observations."""

WRITE_SAMPLE = """
WITH updated AS (
    UPDATE drones SET battery_percent = %(battery)s,
        px4_connected = true, px4_in_air = %(in_air)s,
        px4_last_seen = %(observed_at)s
    WHERE serial_number = %(serial)s
    RETURNING id
)
INSERT INTO telemetry (drone_id, mission_id, latitude, longitude, altitude_m, battery_percent, recorded_at,
    north_m, east_m, down_m, coordinate_frame, frame_id, measurement_timestamp,
    position_valid, mav_system_id, mission_frame_id, mission_north_m, mission_east_m, mission_down_m,
    horizontal_uncertainty_m, uncertainty_received_at, uncertainty_source)
SELECT updated.id, active_mission.id, %(lat)s, %(lon)s, %(altitude)s, %(battery)s, %(observed_at)s,
    %(north_m)s, %(east_m)s, %(down_m)s, %(coordinate_frame)s, %(frame_id)s, %(measurement_timestamp)s,
    %(position_valid)s, %(mav_system_id)s, %(mission_frame_id)s,
    %(mission_north_m)s, %(mission_east_m)s, %(mission_down_m)s,
    %(horizontal_uncertainty_m)s, %(uncertainty_received_at)s, %(uncertainty_source)s
FROM updated LEFT JOIN LATERAL (
    SELECT m.id FROM mission_assignments a JOIN missions m ON m.id = a.mission_id
    WHERE a.drone_id = updated.id AND m.status = 'active' ORDER BY m.id LIMIT 1
) active_mission ON true
"""


class Px4Repository:
    def __init__(self, db, serial):
        self.db = db
        self.serial = serial

    async def record(self, sample):
        result = await self.db.execute(WRITE_SAMPLE, dict(sample, serial=self.serial))
        if result.rowcount != 1:
            raise RuntimeError(f"Drone record disappeared: {self.serial}")

    async def mark_disconnected(self):
        result = await self.db.execute(
            "UPDATE drones SET px4_connected = false WHERE serial_number = %s", (self.serial,))
        if result.rowcount != 1:
            raise ValueError(f"No drone with serial number {self.serial}")
