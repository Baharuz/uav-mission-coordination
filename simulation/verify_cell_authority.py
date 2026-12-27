"""Exercise simulated link loss, delayed messages and concurrent lease acceptance.

Uses only the dedicated atlas_energy_partial acceptance database.
"""
import concurrent.futures
from datetime import timedelta
import os
import threading
import time
from urllib.parse import urlsplit

import psycopg


def main():
    url = os.environ["DATABASE_URL"]
    if urlsplit(url).path != "/atlas_energy_partial":
        raise ValueError("Use the isolated atlas_energy_partial database")
    mission = 1
    expired_cell = (mission, 1, 2)
    released_cell = (mission, 2, 2)

    def connect():
        conn = psycopg.connect(url, autocommit=True)
        conn.execute("SET ROLE uav_app")
        return conn

    def accept(conn, cell, candidate, version, deadline):
        return conn.execute(
            "SELECT accept_sitl_cell_authority(%s,%s,%s,%s,%s,%s,%s)",
            (*cell, candidate, version, deadline, timedelta(seconds=30))
        ).fetchone()[0]

    def active(conn, cell):
        return conn.execute(
            """SELECT owner_id,version FROM sitl_cell_authority
               WHERE mission_id=%s AND cell_row=%s AND cell_column=%s
                 AND released_at IS NULL AND clock_timestamp() < lease_expires_at""", cell
        ).fetchall()

    def clock(conn):
        return conn.execute("SELECT clock_timestamp()").fetchone()[0]

    # Simulated old owner initializes these fixture leases; candidate operations
    # are then issued by separate application-role connections.
    with psycopg.connect(url, autocommit=True) as owner:
        owner.execute("""
            INSERT INTO sitl_cell_authority
              (mission_id,cell_row,cell_column,owner_id,version,accepted_at,lease_expires_at)
            SELECT mission_id,cell_row,cell_column,drone_id,1,now(),
                   now()+CASE WHEN cell_row=1 THEN INTERVAL '3 seconds' ELSE INTERVAL '60 seconds' END
            FROM sitl_mission_cells
            WHERE mission_id=1 AND (cell_row,cell_column) IN ((1,2),(2,2))
              AND visited_at IS NULL
        """)
        stale_deadline = clock(owner) + timedelta(seconds=1)

    # The old owner has gone offline without sending release.
    print("Old owner UAV-001 disconnected without release (simulated closed connection).")
    with connect() as candidate:
        result = accept(candidate, expired_cell, 2, 1, clock(candidate)+timedelta(seconds=30))
        assert result == "previous_authority_active", result
        assert active(candidate, expired_cell) == [(1, 1)]
        print("Before expiry:", result, "active authority:", active(candidate, expired_cell))

        time.sleep(3.1)
        assert active(candidate, expired_cell) == []
        result = accept(candidate, expired_cell, 2, 1, stale_deadline)
        assert result == "acceptance_deadline_expired", result
        assert active(candidate, expired_cell) == []
        print("Delayed acceptance:", result, "active authority:", active(candidate, expired_cell))

        result = accept(candidate, expired_cell, 2, 1, clock(candidate)+timedelta(seconds=30))
        assert result == "accepted", result
        assert active(candidate, expired_cell) == [(2, 2)]
        print("Fresh acceptance after expiry:", result, "active authority:", active(candidate, expired_cell))

        result = accept(candidate, expired_cell, 3, 1, clock(candidate)+timedelta(seconds=30))
        assert result == "stale_version", result
        stale_release = candidate.execute(
            "SELECT release_sitl_cell_authority(%s,%s,%s,%s,%s)", (*expired_cell, 1, 1)
        ).fetchone()[0]
        assert stale_release == "stale_version"
        assert active(candidate, expired_cell) == [(2, 2)]
        print("Late version-1 acceptance and release:", result, stale_release,
              "active authority:", active(candidate, expired_cell))

        result = accept(candidate, released_cell, 3, 1, clock(candidate)+timedelta(seconds=30))
        assert result == "previous_authority_active", result
        assert active(candidate, released_cell) == [(2, 1)]
        result = candidate.execute(
            "SELECT release_sitl_cell_authority(%s,%s,%s,%s,%s)", (*released_cell, 2, 1)
        ).fetchone()[0]
        assert result == "released"
        assert active(candidate, released_cell) == []
        print("Explicit release before expiry:", result, "active authority:", active(candidate, released_cell))

    barrier = threading.Barrier(2)

    def compete(owner_id):
        with connect() as conn:
            deadline = clock(conn) + timedelta(seconds=30)
            barrier.wait(timeout=5)
            return owner_id, accept(conn, released_cell, owner_id, 1, deadline)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        contenders = list(pool.map(compete, (1, 3)))
    assert sorted(result for _, result in contenders) == ["accepted", "stale_version"]
    winner = next(owner for owner, result in contenders if result == "accepted")
    with connect() as conn:
        assert active(conn, released_cell) == [(winner, 2)]
        print("Concurrent candidates:", contenders, "active authority:", active(conn, released_cell))
        count = conn.execute("SELECT count(*) FROM sitl_cell_authority_events").fetchone()[0]
        assert count == 9
        print("Recorded audit events:", count)


if __name__ == "__main__":
    main()
