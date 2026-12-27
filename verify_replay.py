#!/usr/bin/env python3
"""Replay every positive spatial trial using the original event and geometry checker.

Only the Python standard library and the two bundled checker and width modules
are needed. This checks positive witnesses, not proofs of infeasibility.
"""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import runpy


def require(condition, message):
    if not condition:
        raise ValueError(message)


def models(spatial, summary):
    """Reconstruct the width variants, including those with a moved left edge."""
    variants = runpy.run_path(str(spatial / "sensitivity.py"))["variants"]
    with gzip.open(spatial / "inputs.json.gz", "rt", encoding="utf-8") as stream:
        frozen = json.load(stream)
    extra = [variant for case in frozen for variant in variants(case)]
    require(len(frozen) == summary["frozen_inputs"] == 223, "Frozen input count differs")
    require(len(extra) == summary["s4_variant_scenarios"] == 84, "Width variant count differs")
    cases = {}
    for case in frozen + extra:
        name = case["case_id"]
        require(name not in cases, f"Duplicate input {name}")
        blob = json.dumps(case["model"], sort_keys=True, separators=(",", ":")).encode()
        require(hashlib.sha256(blob).hexdigest() == case["model_sha256"],
                f"Input digest differs for {name}")
        cases[name] = case
    return cases


def main(root):
    """Check raw spatial records under the supplied artifact root, without solving."""
    if not __debug__:
        raise RuntimeError("Run without -O so the variant generator checks the bay boundaries.")
    spatial = Path(root).resolve() / "spatial"
    summary = json.loads((spatial / "audit_summary.json").read_bytes())
    checker = spatial / "frozen/reference/experiments/e13_completion_exact/audit_witnesses.py"
    require(hashlib.sha256(checker.read_bytes()).hexdigest() == summary["replay_module_sha256"],
            "The original event checker differs from its recorded digest")
    audit = runpy.run_path(str(checker))
    cases = models(spatial, summary)
    prepared = {}
    counts = defaultdict(Counter)
    decisions = {}
    verified = actions = 0
    for path in sorted((spatial / "rows").glob("*/*.json")):
        row = json.loads(path.read_bytes())
        name, suite = row["case_id"], row["suite"]
        case = cases[name]
        key = "__".join(str(v) for v in (name, row["rep"], row["method"], row["backend"],
                                         int(row["closure"])))
        require(path.parent.name == suite and path.stem == key, f"Trial identity differs in {path.name}")
        digest = case["model_sha256"]
        require(row["model_sha256"] == digest, f"Trial input differs in {path.name}")
        status = row["status"]
        require(status in ("YES", "NO", "UNKNOWN"), f"Invalid status in {path.name}")
        counts[suite][status] += 1
        if suite == "control":
            require(status == case["expected"], f"Control result differs in {path.name}")
        if status != "UNKNOWN":
            require(decisions.setdefault(digest, status) == status, f"Conflicting decisions for {name}")
        if status != "YES":
            continue
        if name not in prepared:
            prepared[name] = audit["prepare_model"](case["model"])
        try:
            steps = audit["audit_positive"](prepared[name], row["witness"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid original-event witness in {path.name}: {exc}") from exc
        require(row["audited"] is True and steps == row["audit_events"] == len(row["witness"]),
                f"Audit record differs in {path.name}")
        verified += 1
        actions += steps

    total = sum(sum(c.values()) for c in counts.values())
    require(total == 4470 and dict(counts) == summary["counts"], "Spatial trial counts differ")
    require(verified == summary["audited_yes"] == 2520, "Positive witness count differs")
    require(actions == summary["replayed_actions"] == 212942, "Original action count differs")
    print(f"Spatial replay passed for {verified:,} YES calls and {actions:,} original actions "
          f"across {total:,} trial records.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent,
                        help="artifact root (default: this script's directory)")
    main(parser.parse_args().root)
