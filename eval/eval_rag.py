import json
import sys
from pathlib import Path
from typing import Any

from src.rag import PolicyRetriever, validate_citations

BASE_DIR = Path(__file__).resolve().parent.parent
GOLDEN_FILE = BASE_DIR / "eval" / "rag_golden.json"


def evaluate_rag(top_k: int = 3) -> dict[str, Any]:
    retriever = PolicyRetriever()
    golden = json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))

    hits = 0
    details: list[dict[str, Any]] = []

    for item in golden:
        retrieved = retriever.retrieve(item["query"], top_k=top_k)
        retrieved_ids = [r["citation_id"] for r in retrieved]
        expected = set(item["expected_citations"])
        hit = any(cid in expected for cid in retrieved_ids)
        if hit:
            hits += 1

        # Also verify citation validator on a sample synthesized answer
        top_cit = f"[{retrieved_ids[0]}]" if retrieved_ids else ""
        sample_ans = f"Theo chính sách trung tâm {top_cit}."
        cit_check = validate_citations(sample_ans, retriever.valid_citations)

        details.append(
            {
                "id": item["id"],
                "query": item["query"],
                "expected": list(expected),
                "retrieved_top_k": retrieved_ids,
                "hit": hit,
                "citation_valid": cit_check["ok"],
            }
        )

    recall_at_k = hits / len(golden) if golden else 0.0
    return {
        "top_k": top_k,
        "total_questions": len(golden),
        "hits": hits,
        "recall_at_k": round(recall_at_k, 4),
        "details": details,
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    report = evaluate_rag(top_k=3)
    print(
        f"RAG Recall@{report['top_k']}: {report['hits']}/{report['total_questions']} "
        f"({report['recall_at_k'] * 100:.1f}%)"
    )
    for row in report["details"]:
        status = "PASS" if row["hit"] else "MISS"
        print(
            f"  [{status}] {row['id']}: expected={row['expected']} "
            f"got={row['retrieved_top_k']} citation_valid={row['citation_valid']}"
        )


if __name__ == "__main__":
    main()
