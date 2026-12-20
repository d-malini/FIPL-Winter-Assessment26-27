"""Standalone CLI entry point for the AI ERP Ticket Support Engine.

Required commands:
  1. python -m solution index --tickets data/tickets/past_tickets.json
  2. python -m solution predict --input my_tickets.jsonl --output predictions.jsonl
  3. python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json
  4. python -m solution view --predictions predictions.jsonl --ticket-id T-90001 --role client
     python -m solution view --predictions predictions.jsonl --ticket-id T-90001 --role developer --user dev_17 --assigned-to dev_17
"""
import argparse
import json
from pathlib import Path
import sys

from .analyzer import analyze_ticket
from .config import DEFAULT_INDEX_PATH, MODULE_NOTES_DIR, get_config
from .evaluator import evaluate_dataset
from .retriever import build_index
from .schemas import validate_prediction_dict
from .security import filter_prediction_for_viewer


def cmd_index(args: argparse.Namespace) -> int:
    payload = build_index(
        tickets_path=args.tickets,
        module_notes_dir=args.modules or MODULE_NOTES_DIR,
        output_path=args.out or DEFAULT_INDEX_PATH,
    )
    print(
        f"Indexed {payload['n_documents']} records "
        f"({payload['n_tickets']} historical tickets + {payload['n_module_notes']} module notes) "
        f"-> {args.out or DEFAULT_INDEX_PATH}"
    )
    return 0


def _load_input_tickets(in_path: Path) -> list[dict]:
    """Load ticket input dicts from either JSONL (standard) or a JSON array file.

    If a record is wrapped as {"input": {...}, "gold": {...}} (like practice_tickets.json),
    only the `input` object is extracted so gold answers are never passed to the AI engine.
    """
    raw = in_path.read_text(encoding="utf-8-sig").strip()
    if not raw:
        return []

    items: list
    if raw.startswith("["):
        parsed = json.loads(raw)
        if not isinstance(parsed, list):
            raise ValueError(f"Expected a JSON array of tickets in {in_path}")
        items = parsed
        if any(isinstance(x, dict) and isinstance(x.get("input"), dict) for x in items):
            print(
                f"NOTE: Detected JSON array with 'input'/'gold' wrappers in {in_path.name}; "
                "using only the 'input' portion (gold labels ignored).",
                file=sys.stderr,
            )
    else:
        items = []
        for idx, line in enumerate(raw.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                items.append(json.loads(stripped))
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON on line {idx} of {in_path}: {exc.msg}. "
                    "Expected JSONL (one ticket JSON object per line) or a JSON array file."
                ) from exc

    tickets: list[dict] = []
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Ticket record #{idx} in {in_path} must be a JSON object.")
        ticket = item["input"] if isinstance(item.get("input"), dict) and "ticket_id" not in item else item
        tickets.append(ticket)
    return tickets


def cmd_predict(args: argparse.Namespace) -> int:
    in_path = Path(args.input)
    out_path = Path(args.output)
    cfg = get_config()

    if not in_path.exists():
        print(f"ERROR: Input file not found: {in_path}", file=sys.stderr)
        return 1

    try:
        tickets = _load_input_tickets(in_path)
    except (json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: Could not read input tickets from {in_path}: {exc}", file=sys.stderr)
        return 1

    out_path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    fallbacks = 0

    with out_path.open("w", encoding="utf-8") as fh:
        for i, ticket in enumerate(tickets, start=1):
            try:
                result = analyze_ticket(ticket, index_path=args.index or DEFAULT_INDEX_PATH, config=cfg)
                pred = result.prediction
                if result.is_fallback:
                    fallbacks += 1
                    print(
                        f"WARNING: Fallback for {ticket.get('ticket_id')}: {result.error_message}",
                        file=sys.stderr,
                    )
            except Exception as exc:
                # Never skip a ticket — write a schema-valid manual fallback prediction
                fallbacks += 1
                pred = {
                    "ticket_id": str(ticket.get("ticket_id") or f"T-ERR-{i}"),
                    "solvable_by_ai": {
                        "value": False,
                        "confidence": 0.0,
                        "reason": f"Unhandled processing error; routed to manual review: {str(exc)[:250]}",
                    },
                    "clarity": {"is_clear": True, "missing_information": [], "suggested_rewrite": None},
                    "classification": {"module": "other"},
                    "requires_technical_team": False,
                    "visibility": "manual",
                    "solution": None,
                    "technical_solution": None,
                    "citations": [],
                    "similar_ticket_ids": [],
                    "confidence": 0.0,
                    "telemetry": {
                        "latency_ms": 0.0,
                        "input_tokens": 0,
                        "output_tokens": 0,
                        "cost_usd": 0.0,
                        "model": "fallback-error",
                    },
                }

            errs = validate_prediction_dict(pred)
            if errs:
                print(f"WARNING: Validation issues for {pred.get('ticket_id')}: {errs}", file=sys.stderr)
            fh.write(json.dumps(pred, ensure_ascii=False) + "\n")
            written += 1

    print(f"Wrote {written} prediction(s) to {out_path} ({fallbacks} fallback).")
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    cfg = get_config()
    if not cfg.gemini_api_key:
        print(
            "NOTE: GEMINI_API_KEY is not set in environment or .env. "
            "Predictions will run in honest safe fallback mode (0 fabricated tokens/cost).",
            file=sys.stderr,
        )
    report = evaluate_dataset(
        gold_path=args.gold,
        out_path=args.out,
        index_path=args.index or DEFAULT_INDEX_PATH,
        config=cfg,
    )
    print(f"Saved metrics ({report['n_tickets']} tickets) -> {args.out}")
    print(json.dumps(report["metrics"], indent=2))
    return 0


def cmd_view(args: argparse.Namespace) -> int:
    pred_path = Path(args.predictions)
    if not pred_path.exists():
        print(f"ERROR: Predictions file not found: {pred_path}", file=sys.stderr)
        return 1

    found = None
    for line in pred_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        if obj.get("ticket_id") == args.ticket_id:
            found = obj
            break

    if found is None:
        print(f"ERROR: Ticket '{args.ticket_id}' not found in {pred_path}", file=sys.stderr)
        return 1

    filtered = filter_prediction_for_viewer(
        found,
        role=args.role,
        user_id=args.user,
        assigned_to=args.assigned_to,
    )
    print(json.dumps(filtered, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m solution",
        description="AI ERP Ticket Support Engine CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_idx = sub.add_parser("index", help="Build deterministic BM25 knowledge-base index")
    p_idx.add_argument("--tickets", required=True, help="Path to past_tickets.json")
    p_idx.add_argument("--modules", default=None, help="Optional directory containing module notes")
    p_idx.add_argument("--out", default=None, help="Optional index output path")
    p_idx.set_defaults(func=cmd_index)

    p_pred = sub.add_parser("predict", help="Run AI analysis on input JSONL tickets")
    p_pred.add_argument("--input", required=True, help="Input JSONL file")
    p_pred.add_argument("--output", required=True, help="Output predictions JSONL file")
    p_pred.add_argument("--index", default=None, help="Optional BM25 index path")
    p_pred.set_defaults(func=cmd_predict)

    p_eval = sub.add_parser("evaluate", help="Evaluate on gold dataset and write metrics.json")
    p_eval.add_argument("--gold", required=True, help="Path to practice_tickets.json")
    p_eval.add_argument("--out", required=True, help="Output metrics JSON path")
    p_eval.add_argument("--index", default=None, help="Optional BM25 index path")
    p_eval.set_defaults(func=cmd_evaluate)

    p_view = sub.add_parser("view", help="View one ticket filtered strictly by viewer role")
    p_view.add_argument("--predictions", required=True, help="Predictions JSONL path")
    p_view.add_argument("--ticket-id", required=True, help="Ticket ID to display")
    p_view.add_argument(
        "--role",
        required=True,
        choices=["client", "support", "functional", "developer"],
        help="Viewer role",
    )
    p_view.add_argument("--user", default=None, help="Viewer user ID (developers only)")
    p_view.add_argument("--assigned-to", default=None, help="Assigned developer ID")
    p_view.set_defaults(func=cmd_view)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
