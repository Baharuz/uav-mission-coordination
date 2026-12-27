"""Exercise all ATLAS schemas and their logical backups in a private PostgreSQL cluster."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
DELIVERY = [1, 2, 3, 4, 7, 8, 9]
ATLAS = DELIVERY + [11, 13, 15]
GRID = sorted(ATLAS + [10, 12])
PROFILES = {"delivery": DELIVERY, "atlas": ATLAS, "grid": GRID, "sitl": sorted(GRID + [14, 16])}


def run(*command):
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(f"{command[0]} failed: {result.stderr}\n{result.stdout[-500:]}")
    return result.stdout


def sql(db, *options):
    return run("psql", "-XqAt", "-v", "ON_ERROR_STOP=1", "-d", db, *options).rstrip("\n")


def snapshot(db):
    schema = run("pg_dump", "--schema-only", db)
    # Recent pg_dump versions generate a different psql guard token on every call.
    schema = re.sub(r"^\\(?:un)?restrict .*$", "", schema, flags=re.MULTILINE)
    tables = sql(db, "-c", "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1")
    rows = {}
    for table in tables.splitlines():
        data = sql(db, "-c", f'SELECT to_jsonb(r) FROM public."{table}" r ORDER BY 1')
        if not data:
            raise RuntimeError(f"Missing fixture data in {table}")
        rows[table] = (len(data.splitlines()), hashlib.sha256(data.encode()).hexdigest())
    sequences = sql(db, "-c", "SELECT sequencename FROM pg_sequences WHERE schemaname='public' ORDER BY 1")
    states = {name: sql(db, "-c", f'SELECT last_value,is_called FROM public."{name}"')
              for name in sequences.splitlines()}
    return schema, rows, states


def verify(profile, migrations, folder):
    print(f"\n[{profile}] migrations", " ".join(f"{n:03}" for n in migrations))
    run("createdb", profile)
    for n in migrations:
        path, = (ROOT / "database").glob(f"{n:03}_*.sql")
        sql(profile, "-f", path)
    if profile != "delivery":
        sql(profile, "-v", f"grid={int(profile in ('grid', 'sitl'))}", "-v", f"sitl={int(profile == 'sitl')}",
            "-f", "database/examples/restore-extension-fixtures.sql")

    archive = folder / f"{profile}.dump"
    run("pg_dump", "--format=custom", "--file", archive, profile)
    restored = profile + "_restored"
    run("createdb", restored)
    run("pg_restore", "--single-transaction", "--exit-on-error", "-d", restored, archive)
    source = snapshot(profile)
    target = snapshot(restored)
    for label, old, new in zip(("schema", "rows", "sequences"), source, target):
        if old != new:
            raise RuntimeError(f"{profile}: restored {label} differ")
    print("pg_dump -Fc / pg_restore --single-transaction --exit-on-error: PASS")
    print("Schema, grants, table data and sequence states match.")
    for name, (count, digest) in source[1].items():
        print(f"{name}: rows={count} SHA256={digest}")
    if profile == "sitl":
        events = sql(restored, "-c", "SELECT outcome, reason FROM sitl_cell_authority_events ORDER BY id")
        if events.splitlines() != ["accepted|released", "accepted|accepted", "rejected|stale_version"]:
            raise RuntimeError("Unexpected authority event sequence")
        print("Restored authority events:", events.replace("\n", ", "))

    for db in (profile, restored):
        report = sql(db, "-f", "database/006_design_checks.sql")
        explicit = sql(db, "-v", "profile=" + profile, "-f", "database/006_design_checks.sql")
        if report != explicit:
            raise RuntimeError(f"{db}: automatic and explicit profile disagree")
        if db == profile:
            print(report.strip())
        sql(db, "-f", "scripts/verify-mission-history.sql")
    print("Source and restored: catalog, CHECK, UNIQUE, FK, NOT NULL and status history PASS")
    privileges = sql(restored, "-c", """
        SELECT has_table_privilege('uav_app','mission_status_history','SELECT'),
               has_table_privilege('uav_app','mission_status_history','INSERT')""")
    if privileges != "t|f":
        raise RuntimeError("Unexpected mission history permissions")
    print("History permissions for uav_app (read, insert):", privileges)
    demo, = (ROOT / "database/examples").glob("*-transaction-procedure-demo.sql")
    output = sql(restored, "-f", demo)
    for label in ("COMMIT:", "ROLLBACK:", "PROCEDURE:"):
        print(next(line for line in output.splitlines() if line.startswith(label)))
    print("Restored benchmark: latest 20 telemetry rows, forced sequential comparison, open alerts")
    plan = sql(restored, "-f", "database/005_performance_demo.sql")
    for line in plan.splitlines():
        if "Index Scan" in line or "Seq Scan" in line or "Execution Time:" in line:
            print(line.strip())
    for marker in ("Index Scan using telemetry_drone_time_idx", "Seq Scan on telemetry",
                   "Index Scan using alerts_open_idx"):
        if marker not in plan:
            raise RuntimeError(f"Missing query plan: {marker}")


def main():
    # Use only the temporary Unix socket, even if a project .env is already loaded.
    for key in list(os.environ):
        if key.startswith("PG") and key != "PG_BIN":
            del os.environ[key]
    if os.getenv("PG_BIN"):
        os.environ["PATH"] = os.environ["PG_BIN"] + os.pathsep + os.environ["PATH"]
    with TemporaryDirectory(prefix="atlas-db-", dir="/tmp") as temp:
        folder = Path(temp)
        data = folder / "data"
        os.environ.update(PGHOST=temp, PGUSER="postgres", PGDATABASE="postgres", PGPORT="56459")
        run("initdb", "-D", data, "-U", "postgres", "-A", "trust", "--locale=C.UTF-8")
        run("pg_ctl", "-D", data, "-l", folder / "server.log", "-w", "start",
            "-o", f"-k {temp} -c listen_addresses='' -p 56459")
        try:
            print("PostgreSQL", sql("postgres", "-c", "SHOW server_version").strip())
            print("Isolated cluster, synthetic fixtures. Hashes compare source and target within this run.")
            sql("postgres", "-c", "CREATE ROLE uav_app LOGIN; CREATE ROLE uav_viewer LOGIN;")
            for profile, migrations in PROFILES.items():
                verify(profile, migrations, folder)
            print("\nPASS: " + ", ".join(PROFILES))
        finally:
            run("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    main()
