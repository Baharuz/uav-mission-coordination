"""Materialize the balanced experiment design; does not run the simulator."""
import argparse
import csv
import itertools
import json
from pathlib import Path


DIRECTORY = Path(__file__).resolve().parent


def load_design():
    return json.loads((DIRECTORY / "design.json").read_text(encoding="utf-8"))


def select_configuration(design, configuration_id):
    return next(config for config in design["configurations"] if config["id"] == configuration_id)


def serialized(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def build_groups(design):
    initial_state = serialized(design["vehicles"])
    events = serialized(design["external_events"])
    groups = []
    for map_spec, difficulty, seed in itertools.product(
        design["maps"], design["difficulty"], design["seeds"]
    ):
        groups.append({
            "group_key": f'{map_spec["id"]}-{difficulty["id"]}-{seed}',
            "map": map_spec["id"],
            "difficulty": difficulty["id"],
            "seed": seed,
            "coordinate_frame": design["coordinate_frame"],
            "initial_state_json": initial_state,
            "nominal_energy_pp_per_sim_second": difficulty["nominal_energy_pp_per_sim_second"],
            "mean_wind_east_mps": difficulty["mean_wind_east_mps"],
            "gust_std_mps": difficulty["gust_std_mps"],
            "odometry_north_bias_m": difficulty["odometry_north_bias_m"],
            "odometry_noise_std_per_horizontal_axis_m": difficulty["odometry_noise_std_per_horizontal_axis_m"],
            "odometry_delay_ms": difficulty["odometry_delay_ms"],
            "reported_odometry_std_per_axis_m": difficulty["reported_odometry_std_per_axis_m"],
            "event_time_basis": design["event_time_basis"],
            "external_events_json": events,
        })
    if len({group["group_key"] for group in groups}) != len(groups):
        raise ValueError("The experiment design contains duplicate groups")
    return groups


def build_matrix(design, configurations, groups=None):
    groups = build_groups(design) if groups is None else groups
    rows = []
    for group, config in itertools.product(groups, configurations):
        rows.append({
            "run_key": f'{group["group_key"]}-{config["id"]}',
            **group,
            "configuration": config["id"],
            "energy_method": config["energy_method"],
            "handoff_enabled": config["handoff_enabled"],
            "status": "planned",
        })
    expected = len(groups) * len(configurations)
    if len(rows) != expected or len({row["run_key"] for row in rows}) != expected:
        raise ValueError("The experiment design contains duplicate runs")
    return rows


def write_csv(destination, rows):
    with destination.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    design = load_design()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=[config["id"] for config in design["configurations"]],
                        help="Select one configuration; without this option generate the full matrix")
    args = parser.parse_args()

    if args.configuration:
        configurations = [select_configuration(design, args.configuration)]
        destination = DIRECTORY / f"run-matrix-{args.configuration}.csv"
    else:
        configurations = design["configurations"]
        destination = DIRECTORY / "run-matrix.csv"

    for config in configurations:
        print(json.dumps({
            "configuration": config["id"],
            "energy_method": config["energy_method"],
            "handoff_enabled": config["handoff_enabled"],
        }, ensure_ascii=False))

    groups = build_groups(design)
    rows = build_matrix(design, configurations, groups)
    write_csv(DIRECTORY / "paired-groups.csv", groups)
    write_csv(destination, rows)

    print(f"Generated {len(groups)} matched groups: paired-groups.csv")
    print(f"Generated {len(rows)} planned runs: {destination.name}")


if __name__ == "__main__":
    main()
