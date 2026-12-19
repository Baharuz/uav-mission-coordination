"""Acceptance checks for tasks 3.3, 3.4 and 3.5.

Run from this directory: python3 verify.py [--json PATH] [--csv PATH]

The checks are intentionally light: they assert the properties the shared plan
asks for, and every number they print ends up in the evidence files.
"""
import argparse
import json
from pathlib import Path

import energy
import mission_model as model
import return_plan
import uncertainty

RESULTS = []


def check(name, condition, detail=""):
    RESULTS.append({"check": name, "passed": bool(condition), "detail": detail})
    print(f"{'PASS' if condition else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))
    return condition


def energy_checks():
    results = energy.measure_all()
    for item in results:
        check(
            f"3.3 {item.vehicle} batarya payı hedefe yakın",
            item.within_tolerance,
            f"%{item.percent:.2f} / hedef %{item.target_percent:.0f}",
        )
    # Each vehicle spends its own battery, so only the total against the planned
    # total is meaningful, with the same tolerance per vehicle.
    shares = sum(item.percent for item in results)
    targets = sum(item.target_percent for item in results)
    allowed = model.ENERGY_TOLERANCE_PERCENT * len(results)
    check("3.3 toplam pay hedef toplamına yakın", abs(shares - targets) <= allowed,
          f"%{shares:.2f} / hedef %{targets:.0f}")
    check(
        "3.3 hiçbir araç kendi bataryasının yarısını tüketmiyor",
        all(item.percent < 50.0 for item in results),
    )
    return energy.summary(results)


def uncertainty_checks():
    results = uncertainty.measure_all()
    for item in results:
        check(
            f"3.4 {item.vehicle} %95 yarıçap sınırı içinde",
            item.acceptable,
            f"{item.worst_radius_95:.3f} m <= {uncertainty.MAX_RADIUS_M} m",
        )
        check(
            f"3.4 {item.vehicle} hücre kaçırma olasılığı %1'in altında",
            item.worst_miss_probability < 0.01,
            f"{item.worst_miss_probability:.4f}",
        )
    # The same seed must give the same numbers on a second run.
    repeat = uncertainty.measure_all()
    check(
        "3.4 aynı tohum aynı sonucu veriyor",
        [round(i.worst_radius_95, 6) for i in results] == [round(i.worst_radius_95, 6) for i in repeat],
    )
    return uncertainty.summary(results)


def return_checks():
    result = return_plan.plan()
    check("3.5 ortak dönüş pencere içinde", result.within_window,
          f"yayılım {result.landing_spread_s:.2f} s <= {result.window_s:.0f} s")
    check("3.5 üç araç da rezervi koruyor", result.all_landed)
    check("3.5 tek tetik var", len({round(item.departure_s, 6) for item in result.vehicles}) == 1,
          f"{result.trigger_s:.2f} s")
    check("3.5 bekleme negatif değil", all(item.hold_s >= 0 for item in result.vehicles))
    return return_plan.summary(result)


def write_csv(path, energy_results, uncertainty_results, return_result):
    lines = ["gorev,arac,olcum,deger,birim,hedef"]
    for item in energy_results:
        lines.append(f"3.3,{item.vehicle},batarya_payi,{item.percent:.2f},%,{item.target_percent:.0f}")
        lines.append(f"3.3,{item.vehicle},rota,{item.route_m:.2f},m,")
    for item in uncertainty_results:
        lines.append(f"3.4,{item.vehicle},en_kotu_95_yaricap,{item.worst_radius_95:.3f},m,"
                     f"{uncertainty.MAX_RADIUS_M}")
        lines.append(f"3.4,{item.vehicle},hucre_kacirma,{item.worst_miss_probability:.4f},oran,0.01")
    for item in return_result.vehicles:
        lines.append(f"3.5,{item.vehicle},bekleme,{item.hold_s:.2f},s,")
        lines.append(f"3.5,{item.vehicle},inis,{item.landing_s:.2f},s,")
        lines.append(f"3.5,{item.vehicle},kalan_batarya,{item.remaining_percent:.2f},%,")
    Path(path).write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json")
    parser.add_argument("--csv")
    args = parser.parse_args()

    energy_summary = energy_checks()
    uncertainty_summary = uncertainty_checks()
    return_summary = return_checks()

    passed = sum(1 for item in RESULTS if item["passed"])
    print(f"\n{passed}/{len(RESULTS)} kontrol geçti")

    if args.json:
        payload = {
            "passed": passed,
            "total": len(RESULTS),
            "checks": RESULTS,
            "energy": energy_summary,
            "uncertainty": uncertainty_summary,
            "return": return_summary,
            "geometry": {
                "launchEnu": model.LAUNCH_ENU,
                "cellCentres": model.CELL_CENTRES,
            },
        }
        Path(args.json).write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    if args.csv:
        write_csv(args.csv, energy.measure_all(), uncertainty.measure_all(), return_plan.plan())
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
