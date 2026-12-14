"""Persistence for the SITL worker's owned run and cell progress."""
from psycopg.rows import dict_row


class SitlRepository:
    def __init__(self, db, mission_id, serial):
        self.db = db
        self.mission_id = mission_id
        self.serial = serial
        self.drone_id = None

    async def claim(self):
        async with self.db.cursor(row_factory=dict_row) as cursor:
            await cursor.execute("""
                UPDATE sitl_mission_runs r SET state = 'taking_off', updated_at = clock_timestamp()
                FROM drones d, missions m
                WHERE r.mission_id = %s AND m.id = r.mission_id AND m.status = 'active'
                  AND d.id = r.drone_id AND d.serial_number = %s AND r.state = 'pending'
                RETURNING r.drone_id, r.altitude_m, r.mission_frame_id
                """, (self.mission_id, self.serial))
            run = await cursor.fetchone()
            if run is not None:
                self.drone_id = run["drone_id"]
            return run

    async def route(self):
        async with self.db.cursor(row_factory=dict_row) as cursor:
            await cursor.execute("""
                SELECT visit_order, latitude, longitude, north_m, east_m FROM sitl_mission_cells
                WHERE mission_id = %s AND drone_id = %s ORDER BY visit_order
                """, (self.mission_id, self.drone_id))
            return await cursor.fetchall()

    async def position(self):
        async with self.db.cursor(row_factory=dict_row) as cursor:
            await cursor.execute("""
                SELECT north_m, east_m, down_m, frame_id, mission_frame_id, position_valid
                FROM v_fleet_status WHERE id = %s
                """, (self.drone_id,))
            return await cursor.fetchone()

    async def active(self):
        row = await (await self.db.execute(
            "SELECT status FROM missions WHERE id = %s", (self.mission_id,))).fetchone()
        return row == ("active",)

    async def state(self, state):
        await self.db.execute("""
            UPDATE sitl_mission_runs SET state = %s, updated_at = clock_timestamp()
            WHERE mission_id = %s AND drone_id = %s
            """, (state, self.mission_id, self.drone_id))

    async def visited(self, order):
        await self.db.execute("""
            UPDATE sitl_mission_cells SET visited_at = clock_timestamp()
            WHERE mission_id = %s AND drone_id = %s AND visit_order = %s AND visited_at IS NULL
            """, (self.mission_id, self.drone_id, order))
