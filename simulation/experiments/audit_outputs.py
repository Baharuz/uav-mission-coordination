"""Audit the 240-run scientific result contract against its immutable manifest."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import json
import math
from pathlib import Path
import re


CONTRACT_VERSION = 1
EVENT_TOLERANCE_S = 0.05
TERMINAL_OUTCOMES = {"success", "mission_failure"}
RETURN_CLASSES = {"early_return", "common_return", "energy_depleted", "return_incomplete"}
FILE_PATTERN = re.compile(r"(.+)--attempt-(\d+)\.json(?:\.(?:partial|tmp))?$")


def read_manifest(path):
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    expected = {row["run_key"]: row for row in rows}
    if len(rows) != 240 or len(expected) != 240:
        raise ValueError("The full manifest must contain 240 unique run keys")
    return expected


def effective_settings(row):
    return {key: value for key, value in row.items() if key not in ("run_key", "status")}


def timestamp(value):
    try:
        result = datetime.fromisoformat(value)
        if result.tzinfo is not None and result.utcoffset() is not None:
            return result
    except (TypeError, ValueError):
        pass
    return None


def number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def text(value):
    return isinstance(value, str) and bool(value.strip())


def check_events(events, planned, elapsed):
    if not isinstance(events, list) or len(events) != len(planned):
        return ["event_count_mismatch"]
    errors = []
    remaining = list(events)
    for plan in planned:
        matching = [
            event for event in remaining if isinstance(event, dict)
            and (event.get("type"), event.get("vehicle"), event.get("scheduled_s"))
            == (plan["type"], plan.get("vehicle"), plan["at_s"])
        ]
        if len(matching) != 1:
            errors.append("missing_or_duplicate_event")
            continue
        event = matching[0]
        remaining.remove(event)
        state = event.get("status")
        observed = event.get("observed_at_s")
        if state == "applied":
            if (not number(observed) or observed < 0
                    or abs(observed - plan["at_s"]) > EVENT_TOLERANCE_S
                    or (number(elapsed) and observed > elapsed)):
                errors.append("event_time_mismatch")
        elif state == "not_reached":
            if observed is not None or not number(elapsed) or plan["at_s"] <= elapsed:
                errors.append("event_incorrectly_not_reached")
        elif state == "skipped":
            if (not text(event.get("reason")) or observed is not None
                    or not number(elapsed) or plan["at_s"] > elapsed):
                errors.append("event_skip_invalid")
        else:
            errors.append("event_status_invalid")
    return errors


def check_results(result, serials, cells_total):
    if not isinstance(result, dict):
        return ["result_missing"]
    outcome = result.get("outcome")
    if not isinstance(outcome, str) or outcome not in TERMINAL_OUTCOMES | {"technical_interruption"}:
        return ["outcome_invalid"]
    errors = []
    if not text(result.get("reason")):
        errors.append("outcome_reason_missing")
    elapsed = result.get("elapsed_sim_s")
    if not number(elapsed) or elapsed < 0:
        errors.append("elapsed_time_invalid")
    if outcome == "technical_interruption":
        if result.get("data_complete") is not False:
            errors.append("technical_result_marked_complete")
        return errors

    if result.get("data_complete") is not True:
        errors.append("scientific_result_incomplete")
    total, visited = result.get("cells_total"), result.get("cells_visited")
    if (type(total) is not int or total != cells_total or type(visited) is not int
            or not 0 <= visited <= cells_total):
        errors.append("coverage_invalid")
    deadline_met = result.get("deadline_met")
    if type(deadline_met) is not bool:
        errors.append("deadline_status_missing")
    vehicles = result.get("vehicles")
    if (not isinstance(vehicles, list) or not all(isinstance(v, dict) and isinstance(v.get("serial"), str) for v in vehicles)
            or len(vehicles) != len(serials)
            or Counter(v.get("serial") for v in vehicles) != Counter(serials)):
        errors.append("vehicle_results_missing_or_duplicate")
        return errors

    all_returned = True
    for v in vehicles:
        classification = v.get("classification")
        landed = v.get("landed_at")
        battery = v.get("remaining_battery_pct")
        if not isinstance(classification, str) or classification not in RETURN_CLASSES:
            errors.append("vehicle_classification_invalid")
        if "landed_at" not in v or (landed is not None and timestamp(landed) is None):
            errors.append("landing_timestamp_invalid")
        returned = isinstance(classification, str) and classification in {"early_return", "common_return"}
        if returned and timestamp(landed) is None:
            errors.append("confirmed_return_missing_landing")
        if classification == "return_incomplete" and landed is not None:
            errors.append("incomplete_return_has_landing")
        if classification == "energy_depleted" and battery != 0:
            errors.append("energy_depletion_requires_zero_battery")
        if not returned:
            all_returned = False
            if not text(v.get("reason")):
                errors.append("vehicle_failure_reason_missing")
        if "remaining_battery_pct" not in v:
            errors.append("battery_field_missing")
        elif battery is None:
            if not text(v.get("battery_missing_reason")):
                errors.append("missing_battery_unmarked")
        elif not number(battery) or not 0 <= battery <= 100:
            errors.append("battery_invalid")

    success = visited == cells_total and all_returned and deadline_met is True
    if (outcome == "success") != success:
        errors.append("declared_outcome_inconsistent")
    return errors


def check_record(record, row, design, expected_version):
    errors = []
    if (type(record.get("schema_version")) is not int or record["schema_version"] != CONTRACT_VERSION
            or type(record.get("design_version")) is not int or record["design_version"] != design["design_version"]):
        errors.append("schema_or_design_version_mismatch")
    version = record.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9a-f]{40}", version):
        errors.append("software_version_invalid")
    elif expected_version and version != expected_version:
        errors.append("software_version_mismatch")
    if record.get("settings") != effective_settings(row):
        errors.append("settings_mismatch")
    start, finish = timestamp(record.get("started_at")), timestamp(record.get("finished_at"))
    if start is None or finish is None or finish < start:
        errors.append("attempt_timestamps_invalid")

    initial = json.loads(row["initial_state_json"])
    grid = design["survey_area"]
    result = record.get("result")
    elapsed = result.get("elapsed_sim_s") if isinstance(result, dict) else None
    errors.extend(check_events(record.get("events"), json.loads(row["external_events_json"]), elapsed))
    errors.extend(check_results(result, [v["serial"] for v in initial], grid["rows"] * grid["columns"]))
    return sorted(set(errors))


def audit(expected, design, results_dir, expected_version=None):
    issues = []
    attempts_by_run = defaultdict(list)
    if results_dir.exists():
        paths = sorted(path for path in results_dir.rglob("*") if path.is_file()
                       and (path.name.endswith(".json") or path.name.endswith(".partial")
                            or path.name.endswith(".tmp")))
    else:
        paths = []

    def issue(code, path=None, run_id=None, attempt=None):
        issues.append({"code": code, "file": str(path) if path else None,
                       "run_id": run_id, "attempt_no": attempt})

    for path in paths:
        relative_path = path.relative_to(results_dir)
        match = FILE_PATTERN.fullmatch(path.name)
        hint = (match[1], int(match[2])) if match else (None, None)
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            issue("partial_or_invalid_json", relative_path, *hint)
            if hint[0] in expected and hint[1] > 0:
                attempts_by_run[hint[0]].append((hint[1], relative_path, {}, ["partial_or_invalid_json"]))
            continue
        if not isinstance(record, dict):
            issue("invalid_record", relative_path, *hint)
            if hint[0] in expected and hint[1] > 0:
                attempts_by_run[hint[0]].append((hint[1], relative_path, {}, ["invalid_record"]))
            continue
        run_id, attempt = record.get("run_id"), record.get("attempt_no")
        if not isinstance(run_id, str) or run_id not in expected:
            issue("unknown_run_id", relative_path, run_id if isinstance(run_id, str) else None)
            continue
        if type(attempt) is not int or attempt < 1:
            issue("invalid_attempt_number", relative_path, run_id)
            continue
        errors = check_record(record, expected[run_id], design, expected_version)
        if path.suffix != ".json":
            errors.append("partial_file_not_finalized")
        if not match or hint != (run_id, attempt):
            errors.append("filename_identity_mismatch")
        for error in errors:
            issue(error, relative_path, run_id, attempt)
        attempts_by_run[run_id].append((attempt, relative_path, record, errors))

    summary = []
    attempt_details = []
    recorded_versions = set()
    for run_id, row in expected.items():
        attempts = sorted(attempts_by_run[run_id], key=lambda item: (item[0], str(item[1])))
        numbers = Counter(item[0] for item in attempts)
        selected = None
        technical = []
        chain_ok = True
        expected_attempt = 1
        for attempt, path, record, errors in attempts:
            result = record.get("result")
            attempt_details.append({"run_id": run_id, "attempt_no": attempt,
                                    "file": str(path), "version": record.get("version"),
                                    "outcome": result.get("outcome") if isinstance(result, dict) else None,
                                    "reason": result.get("reason") if isinstance(result, dict) else None,
                                    "record_errors": errors})
            if not errors:
                recorded_versions.add(record["version"])
            if selected:
                issue("retry_after_valid_result", path, run_id, attempt)
                if numbers[attempt] > 1:
                    issue("duplicate_attempt", path, run_id, attempt)
                continue
            if numbers[attempt] > 1:
                issue("duplicate_attempt", path, run_id, attempt)
                chain_ok = False
                continue
            if attempt != expected_attempt:
                issue("attempt_sequence_gap", path, run_id, attempt)
                chain_ok = False
            expected_attempt = attempt + 1
            if errors:
                chain_ok = False
                continue
            if not chain_ok:
                continue
            outcome = record["result"]["outcome"]
            if outcome == "technical_interruption":
                technical.append(attempt)
            else:
                selected = (attempt, path, record)

        if selected:
            status = "valid_result"
        elif not attempts:
            status = "missing"
        elif chain_ok and technical:
            status = "retry_required"
        else:
            status = "invalid_or_incomplete"
        selected_record = selected[2] if selected else {}
        summary.append({
            "run_id": run_id, "group_key": row["group_key"], "configuration": row["configuration"],
            "expected_seed": row["seed"], "status": status,
            "attempt_files": len(attempts), "technical_attempts": "|".join(map(str, technical)),
            "valid_attempt_no": selected[0] if selected else None,
            "valid_outcome": selected_record.get("result", {}).get("outcome"),
            "version": selected_record.get("version"),
            "valid_file": str(selected[1]) if selected else None,
        })
    if len(recorded_versions) > 1:
        issue("mixed_software_versions")
    status_counts = Counter(row["status"] for row in summary)
    valid_counts = Counter(row["valid_outcome"] for row in summary if row["valid_outcome"])
    return {"expected_runs": len(expected), "attempt_files": len(paths),
            "status_counts": dict(status_counts), "valid_outcomes": dict(valid_counts),
            "issue_counts": dict(Counter(item["code"] for item in issues)), "issues": issues,
            "runs": summary, "attempts": attempt_details}


def main():
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=root / "run-matrix.csv")
    parser.add_argument("--design", type=Path, default=root / "design.json")
    parser.add_argument("--results-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True, help="JSON audit report")
    parser.add_argument("--version", help="Required 40-character commit SHA for this study")
    args = parser.parse_args()
    if args.version and not re.fullmatch(r"[0-9a-f]{40}", args.version):
        parser.error("--version must be a 40-character lowercase commit SHA")
    report = audit(read_manifest(args.manifest), json.loads(args.design.read_text()),
                   args.results_dir, args.version)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with args.report.with_suffix(".csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(report["runs"][0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(report["runs"])
    print(json.dumps({key: report[key] for key in (
        "expected_runs", "attempt_files", "status_counts", "valid_outcomes", "issue_counts"
    )}, ensure_ascii=False, indent=2))
    return int(report["status_counts"].get("valid_result", 0) != report["expected_runs"]
               or bool(report["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
