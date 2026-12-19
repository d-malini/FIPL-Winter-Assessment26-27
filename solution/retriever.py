"""Deterministic BM25 knowledge-base retriever (past tickets + 5 ERP module notes).

Uses rank_bm25.BM25Okapi plus exact error-code / config-key boosting.
Practice tickets are NEVER indexed here.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any

from rank_bm25 import BM25Okapi

from .config import DEFAULT_INDEX_PATH, MODULE_NOTE_IDS, MODULE_NOTES_DIR, PAST_TICKETS_PATH

STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
        "has", "have", "in", "is", "it", "its", "of", "on", "or", "that", "the",
        "this", "to", "was", "were", "will", "with", "we", "our", "you", "your",
        "not", "no", "can", "unable", "please", "hi", "hello", "thanks",
    }
)

ERROR_CODE_RE = re.compile(r"\b[A-Z]{2,6}[-_][A-Z0-9]{2,8}(?:[-_][A-Z0-9]{1,8})?\b")


def tokenize(text: str) -> list[str]:
    """Deterministic lowercase tokenizer preserving hyphenated ERP error codes."""
    if not text:
        return []
    raw = text.lower()
    # Keep alphanumeric tokens plus hyphenated/underscored codes
    tokens = re.findall(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", raw)
    result: list[str] = []
    for tok in tokens:
        if tok in STOPWORDS or len(tok) < 2:
            continue
        result.append(tok)
        # Also index sub-parts of hyphenated/underscored codes for partial matching
        if "-" in tok or "_" in tok:
            for part in re.split(r"[-_]", tok):
                if len(part) >= 2 and part not in STOPWORDS:
                    result.append(part)
    return result


def extract_error_codes(text: str) -> list[str]:
    if not text:
        return []
    return sorted({m.group(0).upper() for m in ERROR_CODE_RE.finditer(text)})


@dataclass
class RetrievedDocument:
    source_id: str
    source_type: str  # "ticket" or "module_note"
    module: str
    title: str
    content: str
    score: float
    normalized_score: float
    exact_code_match: bool
    resolved_by_role: str = ""
    error_codes: list[str] | None = None
    config_keys: list[str] | None = None
    resolution_steps: list[str] | None = None


def _build_ticket_document(ticket: dict[str, Any]) -> dict[str, Any]:
    error_codes = [str(c).strip().upper() for c in (ticket.get("error_codes") or []) if str(c).strip()]
    config_keys = [str(c).strip().lower() for c in (ticket.get("config_keys") or []) if str(c).strip()]
    resolution_steps = [str(s).strip() for s in (ticket.get("resolution_steps") or []) if str(s).strip()]

    # Weight key fields deterministically via inclusion
    combined_text = "\n".join(
        [
            f"Subject: {ticket.get('subject', '')}",
            f"Module: {ticket.get('module') or 'unknown'}",
            f"Error codes: {' '.join(error_codes)}",
            f"Config keys: {' '.join(config_keys)}",
            f"Description: {ticket.get('description', '')}",
            f"Root cause: {ticket.get('root_cause', '')}",
            f"Solution: {ticket.get('solution', '')}",
            "Resolution steps: " + "; ".join(resolution_steps),
        ]
    )
    index_text = " ".join(
        [
            str(ticket.get("subject", "")),
            str(ticket.get("subject", "")),  # slight boost for subject
            str(ticket.get("description", "")),
            str(ticket.get("module") or ""),
            str(ticket.get("root_cause", "")),
            str(ticket.get("solution", "")),
            " ".join(error_codes) * 2,
            " ".join(config_keys) * 2,
            " ".join(resolution_steps),
        ]
    )
    return {
        "source_id": str(ticket["ticket_id"]),
        "source_type": "ticket",
        "module": str(ticket.get("module") or "other"),
        "title": str(ticket.get("subject", "")),
        "content": combined_text,
        "tokens": tokenize(index_text),
        "error_codes": sorted(set(error_codes)),
        "config_keys": sorted(set(config_keys)),
        "resolved_by_role": str(ticket.get("resolved_by_role") or ""),
        "resolution_steps": resolution_steps,
    }


def _build_module_note_document(module_key: str, note_id: str, text: str) -> dict[str, Any]:
    title = f"{module_key.replace('_', ' ').title()} Module Support Notes"
    index_text = f"{module_key} {title} {text}"
    return {
        "source_id": note_id,
        "source_type": "module_note",
        "module": module_key,
        "title": title,
        "content": text.strip(),
        "tokens": tokenize(index_text),
        "error_codes": extract_error_codes(text),
        "config_keys": [],
        "resolved_by_role": "functional",
        "resolution_steps": [],
    }


def build_index(
    tickets_path: str | Path = PAST_TICKETS_PATH,
    module_notes_dir: str | Path = MODULE_NOTES_DIR,
    output_path: str | Path = DEFAULT_INDEX_PATH,
) -> dict[str, Any]:
    """Build and save a repeatable, deterministic BM25 index JSON file."""
    t_path = Path(tickets_path)
    if "practice_tickets" in t_path.name.lower():
        raise ValueError("Refusing to index practice_tickets — practice data is for evaluation only!")

    raw_tickets = json.loads(t_path.read_text(encoding="utf-8"))
    if not isinstance(raw_tickets, list):
        raise ValueError(f"Expected a JSON list of historical tickets in {t_path}")

    documents: list[dict[str, Any]] = []
    # Sort deterministically by ticket_id
    for ticket in sorted(raw_tickets, key=lambda x: str(x.get("ticket_id", ""))):
        documents.append(_build_ticket_document(ticket))

    notes_dir = Path(module_notes_dir)
    n_notes = 0
    for module_key in sorted(MODULE_NOTE_IDS.keys()):
        note_id = MODULE_NOTE_IDS[module_key]
        note_file = notes_dir / f"{module_key}.txt"
        if note_file.exists():
            documents.append(
                _build_module_note_document(
                    module_key=module_key,
                    note_id=note_id,
                    text=note_file.read_text(encoding="utf-8"),
                )
            )
            n_notes += 1

    payload = {
        "schema_version": "1.0",
        "source_tickets": str(t_path.name),
        "n_tickets": len(raw_tickets),
        "n_module_notes": n_notes,
        "n_documents": len(documents),
        "documents": documents,
    }

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return payload


class KnowledgeRetriever:
    """In-memory BM25Okapi retriever backed by the deterministic index JSON."""

    def __init__(self, index_path: str | Path = DEFAULT_INDEX_PATH) -> None:
        self.index_path = Path(index_path)
        if not self.index_path.exists():
            build_index(output_path=self.index_path)
        data = json.loads(self.index_path.read_text(encoding="utf-8"))
        self.documents: list[dict[str, Any]] = data["documents"]
        self.corpus_tokens: list[list[str]] = [doc["tokens"] for doc in self.documents]
        self.bm25 = BM25Okapi(self.corpus_tokens)
        self.valid_source_ids: set[str] = {doc["source_id"] for doc in self.documents}
        self.valid_ticket_ids: set[str] = {
            doc["source_id"] for doc in self.documents if doc["source_type"] == "ticket"
        }

    def search(
        self,
        query_text: str,
        *,
        top_k: int = 5,
        include_module_note: bool = True,
    ) -> list[RetrievedDocument]:
        q_tokens = tokenize(query_text)
        if not q_tokens:
            return []

        raw_scores = self.bm25.get_scores(q_tokens)
        q_codes = set(extract_error_codes(query_text))
        q_lower = query_text.lower()

        scored: list[tuple[float, bool, dict[str, Any]]] = []
        for idx, doc in enumerate(self.documents):
            score = float(raw_scores[idx])
            doc_codes = {c.upper() for c in (doc.get("error_codes") or [])}
            code_match = bool(q_codes and (q_codes & doc_codes))
            if code_match:
                score += 12.0  # Strong deterministic boost for exact ERP error code matches

            # Config key substring boost
            for ck in doc.get("config_keys") or []:
                if ck and ck.lower() in q_lower:
                    score += 4.0

            scored.append((score, code_match, doc))

        scored.sort(key=lambda item: (-item[0], item[2]["source_id"]))
        max_score = max((s for s, _, _ in scored), default=0.0)
        denom = max_score if max_score > 0 else 1.0

        results: list[RetrievedDocument] = []
        for score, code_match, doc in scored:
            if len(results) >= top_k:
                break
            if score <= 0 and len(results) > 0:
                continue
            norm = round(min(1.0, max(0.0, score / denom)), 4) if max_score > 0 else 0.0
            if code_match:
                norm = max(norm, 0.90)
            results.append(
                RetrievedDocument(
                    source_id=doc["source_id"],
                    source_type=doc["source_type"],
                    module=doc["module"],
                    title=doc["title"],
                    content=doc["content"],
                    score=round(score, 4),
                    normalized_score=norm,
                    exact_code_match=code_match,
                    resolved_by_role=doc.get("resolved_by_role", ""),
                    error_codes=doc.get("error_codes") or [],
                    config_keys=doc.get("config_keys") or [],
                    resolution_steps=doc.get("resolution_steps") or [],
                )
            )

        # Ensure the top relevant module note is also available in context for module guidance & citations
        if include_module_note and not any(r.source_type == "module_note" for r in results):
            mod_candidates = [(s, cm, d) for s, cm, d in scored if d["source_type"] == "module_note" and s > 0]
            if mod_candidates:
                ms, mcm, md = mod_candidates[0]
                results.append(
                    RetrievedDocument(
                        source_id=md["source_id"],
                        source_type="module_note",
                        module=md["module"],
                        title=md["title"],
                        content=md["content"],
                        score=round(ms, 4),
                        normalized_score=round(min(1.0, max(0.0, ms / denom)), 4) if max_score > 0 else 0.0,
                        exact_code_match=mcm,
                        resolved_by_role=md.get("resolved_by_role", "functional"),
                    )
                )
        return results
