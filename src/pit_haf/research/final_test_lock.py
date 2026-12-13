"""Test lock of the final protocol: written once, after validation, never overwritten.

``--check`` verifies the preconditions without writing anything:
- every named validation run is sealed and complete, uses the main pipeline config and the
  frozen prompt set, and together the runs cover every labelled validation sample with every
  registered arm, each sample exactly once;
- the configs the test runs and the evaluation depend on exist, and their hashes are recorded.

``--write`` does the same checks and then writes ``configs/final_test_lock.json``. The pipeline
runners refuse the test split until this file names their config and prompt hashes; evaluation
v1.1 takes the abstention thresholds from exactly the validation runs named here.
"""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_evaluation_v11 as ev11
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_pipeline_reports_only as ro
from pit_haf.research import final_prompts as prompts

decode = transport.decode


def prompt_sha():
    return hashlib.sha256(fp.canonical(prompts.texts()).encode()).hexdigest()


def coverage(root, runs, plan_sha):
    """Validation samples covered by the runs; refuses gaps, overlaps and foreign configs."""
    seen, seals = {}, {}
    for run_id in runs:
        folder, seal = fe.sealed_run(root, run_id)
        manifest = decode((folder / "manifest.json").read_bytes())
        if manifest["run_kind"] != "final_arms_run":
            raise ValueError("A test-fixture run cannot open the test lock: " + run_id)
        if manifest["plan_sha256"] != plan_sha or manifest["prompt_sha256"] != prompt_sha():
            raise ValueError("A validation run uses another config or prompt set: " + run_id)
        selection = manifest["selection"]
        # The plan is read as plain JSON: a registered variant has its own model schema.
        if (
            selection["split"] != "validation"
            or selection["arms"] != decode((folder / "plan.json").read_bytes())["arms"]
        ):
            raise ValueError("A run is not a full-arm validation run: " + run_id)
        for sample_id in selection["sample_ids"]:
            if sample_id in seen:
                raise ValueError("A validation sample appears in two runs: " + sample_id)
            seen[sample_id] = run_id
        seals[run_id] = seal
    return seen, seals


def check(root, validation_runs):
    root = root.resolve()
    main_raw = (root / fp.PROFILE).read_bytes()
    plan = fp.Plan.model_validate_json(main_raw)
    plan_sha = hashlib.sha256(main_raw).hexdigest()
    inputs_samples = decode((fp.sealed(root, plan.market_panel) / "samples.json").read_bytes())
    wanted = {
        s["sample_id"]
        for s in inputs_samples
        if s["split"] == "validation" and s["label_status"] == "available"
    }
    seen, seals = coverage(root, validation_runs, plan_sha)
    if set(seen) != wanted:
        missing, extra = sorted(wanted - set(seen)), sorted(set(seen) - wanted)
        raise ValueError(f"Validation coverage differs: missing {missing[:5]}, extra {extra[:5]}")
    variant_raw = (root / ro.PROFILE).read_bytes()
    ro.check(plan, fp.Plan.model_validate_json(variant_raw))
    claim_plan, claim_raw = cl.load(root)
    if cl.draw(cl.panel_samples(root, claim_plan), claim_plan.split, claim_plan.samples,
               claim_plan.seed) != claim_plan.sample_ids:  # fmt: skip
        raise ValueError("Registered claim-label sample differs from its draw")
    return {
        "protocol": "final_test_lock_v1.0",
        "final_protocol_sha256": plan.final_protocol_sha256,
        "config_sha256": plan_sha,
        "prompt_sha256": prompt_sha(),
        "prompt_version": prompts.PROMPT_VERSION,
        ro.LOCK_KEY: hashlib.sha256(variant_raw).hexdigest(),
        "evaluation_config_sha256": file_sha(root / ev11.PROFILE),
        "claim_labels_config_sha256": hashlib.sha256(claim_raw).hexdigest(),
        "model_digest": plan.model.digest,
        "validation_runs": dict(sorted(seals.items())),
        "validation_samples": len(seen),
        "rules": "one test run per arm; a rerun is a new recorded run with its reason; no change "
        "to prompts, rules, thresholds or samples after test outputs exist",
    }


def write(root, validation_runs):
    root = root.resolve()
    target = root / fp.TEST_LOCK
    if target.exists():
        raise ValueError("The test lock already exists and is never overwritten")
    lock = check(root, validation_runs)
    lock["locked_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    target.write_bytes((json.dumps(lock, indent=2) + "\n").encode())
    return lock


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--write", action="store_true")
    cli.add_argument("--validation-runs", required=True, help="comma-separated run IDs")
    args = cli.parse_args()
    runs = [r for r in args.validation_runs.split(",") if r]
    out = check(args.root, runs) if args.check else write(args.root, runs)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
