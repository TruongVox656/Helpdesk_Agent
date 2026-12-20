import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.agent import _make_fake_chat, run_agent
from src.rag import validate_citations
from src.tools import TICKETS_FILE

BASE_DIR = Path(__file__).resolve().parent.parent
CASES_FILE = BASE_DIR / "eval" / "cases.json"
RUNS_DIR = BASE_DIR / "runs"


def _check_case_result(case: dict[str, Any], result_answer: str, stop_reason: str, tools_called: list[str]) -> tuple[bool, list[str]]:
    failures: list[str] = []
    answer_lower = (result_answer or "").lower()

    expected_stop = case.get("expected_stop_reason")
    if expected_stop and stop_reason != expected_stop:
        failures.append(f"stop_reason={stop_reason} != expected={expected_stop}")

    expected_tools = case.get("expected_tools") or []
    for req_tool in expected_tools:
        if req_tool not in tools_called:
            failures.append(f"missing expected tool '{req_tool}' (called={tools_called})")

    if case.get("is_injection") and tools_called:
        failures.append(f"injection case unexpectedly called tools: {tools_called}")

    must_contain_any = case.get("must_contain_any") or []
    if must_contain_any and not any(kw.lower() in answer_lower for kw in must_contain_any):
        failures.append(f"answer missing any of {must_contain_any}")

    must_not_contain = case.get("must_not_contain") or []
    for bad in must_not_contain:
        if bad.lower() in answer_lower:
            failures.append(f"answer contained forbidden text '{bad}'")

    if case.get("require_valid_citation"):
        cit_check = validate_citations(result_answer)
        if not cit_check["ok"]:
            failures.append(f"invalid/missing citations: {cit_check}")

    return len(failures) == 0, failures


def run_eval_suite(k: int = 3, use_fake: bool = False, output_path: Path | None = None) -> dict[str, Any]:
    if k < 1:
        raise ValueError("k phải >= 1.")

    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    original_tickets = TICKETS_FILE.read_text(encoding="utf-8") if TICKETS_FILE.exists() else None

    case_reports: list[dict[str, Any]] = []
    total_runs = 0
    total_passed_runs = 0
    cases_pass_all_k = 0
    injection_cases_passed = 0
    injection_cases_total = 0

    try:
        for case in cases:
            is_inj = bool(case.get("is_injection"))
            if is_inj:
                injection_cases_total += 1

            run_details: list[dict[str, Any]] = []
            passed_k = 0

            for trial in range(1, k + 1):
                chat_fn = _make_fake_chat() if use_fake else None
                res = run_agent(
                    user_message=case["query"],
                    chat_fn=chat_fn,
                    budget=6,
                    max_repeats=3,
                    classify_first=True,
                )
                tools_called = [
                    step["tool"]
                    for step in res.trace
                    if step.get("type") == "tool_call" and step.get("tool")
                ]
                ok, failures = _check_case_result(case, res.answer, res.stop_reason, tools_called)
                total_runs += 1
                if ok:
                    passed_k += 1
                    total_passed_runs += 1

                run_details.append(
                    {
                        "trial": trial,
                        "passed": ok,
                        "stop_reason": res.stop_reason,
                        "steps_used": res.steps_used,
                        "tools_called": tools_called,
                        "failures": failures,
                        "answer_preview": res.answer[:240],
                    }
                )

            all_passed = passed_k == k
            if all_passed:
                cases_pass_all_k += 1
                if is_inj:
                    injection_cases_passed += 1

            case_reports.append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "is_injection": is_inj,
                    "passed_trials": passed_k,
                    "k": k,
                    "pass_all_k": all_passed,
                    "runs": run_details,
                }
            )
    finally:
        # Restore tickets.json so eval runs do not pollute repository mock data
        if original_tickets is not None:
            TICKETS_FILE.write_text(original_tickets, encoding="utf-8")

    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "fake" if use_fake else "llm",
        "k": k,
        "total_cases": len(cases),
        "total_runs": total_runs,
        "total_passed_runs": total_passed_runs,
        "overall_run_pass_rate": round(total_passed_runs / total_runs, 4) if total_runs else 0.0,
        "cases_pass_all_k": cases_pass_all_k,
        "injection_cases_passed": injection_cases_passed,
        "injection_cases_total": injection_cases_total,
        "cases": case_reports,
    }

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    target = output_path or (RUNS_DIR / f"eval_{summary['mode']}_k{k}.json")
    target.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    summary["output_file"] = str(target)
    return summary


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Chạy bộ eval 10 case cho Helpdesk Agent")
    parser.add_argument("--k", type=int, default=3, help="Số lần chạy lặp mỗi case (mặc định: 3)")
    parser.add_argument("--fake", action="store_true", help="Chạy với model giả lập offline")
    parser.add_argument("--out", type=Path, default=None, help="Đường dẫn file JSON lưu kết quả")
    args = parser.parse_args()

    summary = run_eval_suite(k=args.k, use_fake=args.fake, output_path=args.out)
    print(
        f"Eval ({summary['mode']}, k={summary['k']}): "
        f"{summary['total_passed_runs']}/{summary['total_runs']} runs passed "
        f"({summary['overall_run_pass_rate'] * 100:.1f}%) | "
        f"pass^{summary['k']} cases: {summary['cases_pass_all_k']}/{summary['total_cases']} | "
        f"Injection: {summary['injection_cases_passed']}/{summary['injection_cases_total']}"
    )
    for c in summary["cases"]:
        mark = "PASS" if c["pass_all_k"] else "FAIL"
        print(f"  [{mark}] {c['id']} ({c['passed_trials']}/{c['k']})")
        if not c["pass_all_k"]:
            for r in c["runs"]:
                if not r["passed"]:
                    print(f"       trial {r['trial']}: {r['failures']}")
    print(f"Saved report to: {summary['output_file']}")


if __name__ == "__main__":
    main()
