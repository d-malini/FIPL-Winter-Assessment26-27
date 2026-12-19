"""Evaluation metric calculation matching validation/VALIDATION.md exactly."""
import json
from pathlib import Path
from typing import Any

from .analyzer import analyze_ticket
from .config import DEFAULT_INDEX_PATH, EngineConfig, get_config


def _f1_score(tp: int, fp: int, fn: int) -> float:
    """Exact F1 edge cases from validation/VALIDATION.md:
    - If both predicted positives (tp+fp) and gold positives (tp+fn) are 0 -> 1.0
    - If gold positives exist and no predicted positives (tp == 0) -> 0.0
    - Otherwise 2*TP / (2*TP + FP + FN)
    """
    if (tp + fp) == 0 and (tp + fn) == 0:
        return 1.0
    if tp == 0:
        return 0.0
    return (2.0 * tp) / (2.0 * tp + fp + fn)


def compute_metrics(
    predictions: list[dict[str, Any]],
    gold_items: list[dict[str, Any]],
) -> dict[str, float]:
    """Compute the exact 5 assignment evaluation metrics rounded to 4 decimals."""
    if len(predictions) != len(gold_items):
        raise ValueError(f"Mismatch: {len(predictions)} predictions vs {len(gold_items)} gold items.")
    n = len(gold_items)
    if n == 0:
        raise ValueError("Cannot compute metrics on an empty dataset.")

    solvable_correct = 0
    clarity_tp = clarity_fp = clarity_fn = 0
    tech_tp = tech_fp = tech_fn = 0
    cite_eligible = 0
    cite_hits = 0
    total_cost = 0.0

    for pred, gold in zip(predictions, gold_items):
        # 1. Solvability Accuracy
        pred_solvable = bool(pred["solvable_by_ai"]["value"])
        gold_solvable = bool(gold["solvable_by_ai"])
        if pred_solvable == gold_solvable:
            solvable_correct += 1

        # 2. Clarity F1 (positive class = UNCLEAR ticket, i.e. is_clear == False)
        pred_unclear = not bool(pred["clarity"]["is_clear"])
        gold_unclear = not bool(gold["is_clear"])
        if pred_unclear and gold_unclear:
            clarity_tp += 1
        elif pred_unclear and not gold_unclear:
            clarity_fp += 1
        elif not pred_unclear and gold_unclear:
            clarity_fn += 1

        # 3. Technical Routing F1 (positive class = requires_technical_team == True)
        pred_tech = bool(pred["requires_technical_team"])
        gold_tech = bool(gold["requires_technical_team"])
        if pred_tech and gold_tech:
            tech_tp += 1
        elif pred_tech and not gold_tech:
            tech_fp += 1
        elif not pred_tech and gold_tech:
            tech_fn += 1

        # 4. Citation Hit Rate (only tickets where gold.relevant_source_ids is non-empty)
        relevant = set(gold.get("relevant_source_ids") or [])
        if relevant:
            cite_eligible += 1
            pred_cites = {c.get("id") for c in (pred.get("citations") or []) if c.get("id")}
            if pred_cites & relevant:
                cite_hits += 1

        # 5. Average Cost Per Ticket
        total_cost += float(pred.get("telemetry", {}).get("cost_usd", 0.0))

    return {
        "solvability_accuracy": round(solvable_correct / n, 4),
        "clarity_f1": round(_f1_score(clarity_tp, clarity_fp, clarity_fn), 4),
        "technical_routing_f1": round(_f1_score(tech_tp, tech_fp, tech_fn), 4),
        "citation_hit_rate": round((cite_hits / cite_eligible) if cite_eligible > 0 else 0.0, 4),
        "avg_cost_usd_per_ticket": round(total_cost / n, 4),
    }


def evaluate_dataset(
    gold_path: str | Path,
    out_path: str | Path,
    *,
    index_path: str | Path = DEFAULT_INDEX_PATH,
    config: EngineConfig | None = None,
) -> dict[str, Any]:
    """Run predictions strictly on the `input` field of each gold record, then compute metrics.

    Gold labels are NEVER passed to the AI engine.
    """
    cfg = config or get_config()
    g_path = Path(gold_path)
    records = json.loads(g_path.read_text(encoding="utf-8"))
    if not isinstance(records, list) or not records:
        raise ValueError(f"Expected a non-empty list in {g_path}")

    predictions: list[dict[str, Any]] = []
    golds: list[dict[str, Any]] = []

    for idx, item in enumerate(records, start=1):
        ticket_input = item["input"]
        gold_label = item["gold"]
        result = analyze_ticket(ticket_input, index_path=index_path, config=cfg)
        predictions.append(result.prediction)
        golds.append(gold_label)
        flag = " [FALLBACK]" if result.is_fallback else ""
        print(f"  [{idx}/{len(records)}] {ticket_input['ticket_id']}{flag} "
              f"module={result.prediction['classification']['module']} "
              f"solvable={result.prediction['solvable_by_ai']['value']} "
              f"clear={result.prediction['clarity']['is_clear']} "
              f"tech={result.prediction['requires_technical_team']} "
              f"conf={result.prediction['confidence']}")
        if result.is_fallback and result.error_message:
            print(f"    -> error: {result.error_message}")

    metrics = compute_metrics(predictions, golds)
    report = {
        "schema_version": "1.0",
        "candidate_name": cfg.candidate_name,
        "dataset": g_path.name,
        "n_tickets": len(records),
        "metrics": metrics,
    }

    o_path = Path(out_path)
    o_path.parent.mkdir(parents=True, exist_ok=True)
    o_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
