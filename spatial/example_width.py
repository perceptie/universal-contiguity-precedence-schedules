"""Solve the six-owner split floor at widths 14 and 15 without writing trial records."""

import csv
import json

from bootstrap import ROOT, inputs
from sensitivity import variants
from contact_projection_e2e import audit_positive, prepare_model, solve
from ortools.sat.python import cp_model  # Load CP-SAT before the per-call budget, as in run.py.


BASE = "e23_fragmented_locked_n6_r0_scale1"
MODELS = (("Full", "explicit"), ("USN", "explicit"), ("USN", "contact"))


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so the frozen input checks stay enabled.")
    base, = (c for c in inputs() if c["case_id"] == BASE)
    changes = {v["delta_width"]: v for v in variants(base)}
    with (ROOT / "s4_capacity_sensitivity.csv").open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["base_id"] == BASE]

    for delta in (2, 3):
        case = changes[delta]
        model = case["model"]
        row, = (r for r in rows if r["case_id"] == case["case_id"])
        if (case["model_sha256"] != row["model_sha256"]
                or model["regions"] != json.loads(row["regions"])):
            raise ValueError(f"Input mismatch for {case['case_id']}")
        width = model["regions"][0][2]
        pending = len(model["tasks"]) - model["initial"]["done"].bit_count()
        for method, geometry in MODELS:
            label = f"width={width} {method}/{geometry}"
            result = solve(model, method, "CP", timeout=30.0, closure=True, seed=0,
                           selector="buffered", geometry=geometry)
            status = result["status"]
            if status == "UNKNOWN":
                raise RuntimeError(f"{label} was inconclusive within the solver budget")
            if status not in ("YES", "NO") or status != row["status"]:
                raise ValueError(f"{label} returned {status}, archived decision {row['status']}")
            detail = ""
            if status == "YES":
                actions = audit_positive(prepare_model(model), result["witness"])
                if not result["audited"] or actions != pending or result["audit_events"] != actions:
                    raise ValueError(f"Incomplete replay for {label}")
                detail = f" replayed_actions={actions}"
            stats = result["model"]
            print(f"{label} {status} ranks={stats['ranks']} "
                  f"macro_coordinates={stats['macro_coordinate_variables']}{detail}")


if __name__ == "__main__":
    main()
