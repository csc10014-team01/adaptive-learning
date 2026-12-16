"""Build explicit synthetic prototype parameters without changing the bank.

Run: python -m tools.prepare_pcm_registry --synthetic
Then configure PCM_REGISTRY_FILE=data/runtime/pcm_registry.synthetic.json.
This is a demo configuration, not an empirically calibrated item bank.
"""

import argparse
import hashlib
import json
from pathlib import Path

from src.api.data_adapter import DEFAULT_BANK
from src.exam_generator.api.m3_adapter import M3DataAdapter
from src.grading.pcm import Registry
from src.grading.rubric import CATEGORIES, RUBRIC_VERSION

OFFSETS = {"recognition": -0.6, "understanding": 0, "application": 0.6, "advanced_application": 1.2}


def build_registry(bank_path):
    data = M3DataAdapter(bank_path=bank_path)
    items, unassigned = {}, []
    for kind, sources in (("question", data.questions), ("template", data.templates)):
        for source in sources:
            source_id = source.question_id if kind == "question" else source.template_id
            targets = [source.primary_skill_id] if kind == "question" else source.skill_ids
            for primary in targets:
                if primary is None:
                    unassigned.append(source_id)
                    continue
                offset = OFFSETS[source.cognitive_level]
                items[f"{kind}:{source_id}:{primary}"] = {
                    "skill_id": primary,
                    "thresholds": [round(value + offset, 3) for value in (-1.5, -0.5, 0.5, 1.5)],
                    "categories": list(CATEGORIES),
                }
    signature = hashlib.sha256(json.dumps(items, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    registry = Registry(version="synthetic-v1-" + signature, rubric_version=RUBRIC_VERSION,
                        parameter_status="synthetic", mastery_cuts=[-1.5, -0.5, 0.5, 1.5], items=items)
    return registry, sorted(set(unassigned))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", action="store_true", required=True,
                        help="Explicitly select uncalibrated prototype thresholds")
    parser.add_argument("--bank", type=Path, default=DEFAULT_BANK)
    parser.add_argument("--output", type=Path, default=Path("data/runtime/pcm_registry.synthetic.json"))
    parser.add_argument("--exam", type=Path, help="Optionally verify coverage of an exported exam JSON")
    args = parser.parse_args()
    registry, unassigned = build_registry(args.bank)
    if args.exam:
        exam = json.loads(args.exam.read_text(encoding="utf-8-sig"))
        missing = []
        for question in exam["questions"]:
            primary = question.get("target_skill_id")
            if primary is None and len(question["skill_ids"]) == 1:
                (primary,) = question["skill_ids"]
            item = registry.item_for(question["source_ref"], primary)
            if not item or item.skill_id != primary:
                missing.append(question["question_id"])
        if missing:
            parser.error("No matching parameters for question IDs: " + ", ".join(missing))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(registry.model_dump_json(indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "version": registry.version,
                      "parameter_status": "synthetic", "items": len(registry.items),
                      "unassigned_sources_not_selectable": unassigned}, ensure_ascii=True))


if __name__ == "__main__":
    main()
