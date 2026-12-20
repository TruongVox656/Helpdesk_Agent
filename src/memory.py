"""Small JSON-backed conversation memory with dated, sourced facts."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_MEMORY_DIR = Path(__file__).resolve().parent.parent / "data" / "conversations"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ConversationMemory:
    def __init__(self, session_id: str, directory: Path = DEFAULT_MEMORY_DIR) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", session_id or ""):
            raise ValueError("session_id chỉ được chứa chữ, số, gạch ngang hoặc gạch dưới (tối đa 80 ký tự).")
        self.session_id = session_id
        self.path = directory / f"{session_id}.json"

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"session_id": self.session_id, "facts": [], "turns": []}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Không đọc được bộ nhớ hội thoại: {exc}") from exc
        if not isinstance(data, dict) or data.get("session_id") != self.session_id:
            raise RuntimeError("Tệp bộ nhớ hội thoại không hợp lệ hoặc sai session_id.")
        data.setdefault("facts", [])
        data.setdefault("turns", [])
        return data

    def save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(".tmp")
        temp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temp_path.replace(self.path)

    def context(self, limit: int = 8) -> str:
        data = self.load()
        facts = data["facts"][-20:]
        turns = data["turns"][-limit:]
        if not facts and not turns:
            return ""
        lines = ["Thông tin đã biết từ các lượt trước trong cùng phiên:"]
        for fact in facts:
            lines.append(
                f"- {fact['fact']} (nguồn: {fact['source']}; ngày: {fact['date']})"
            )
        if turns:
            lines.append("Lượt gần đây:")
            for turn in turns:
                lines.append(f"- Người dùng: {turn['user']} | Trợ lý: {turn['assistant']}")
        return "\n".join(lines)

    def record_turn(self, user_message: str, answer: str, trace: list[dict[str, Any]]) -> None:
        data = self.load()
        created_at = _now()
        data["turns"].append({
            "date": created_at,
            "user": user_message[:1000],
            "assistant": answer[:1500],
        })
        for item in trace:
            if item.get("type") != "tool_call" or item.get("tool") != "lookup_student":
                continue
            result = item.get("result") or {}
            for student in result.get("students", []):
                fact = {
                    "student_id": student.get("student_id"),
                    "student_name": student.get("student_name"),
                    "class_name": student.get("class_name"),
                    "grade": student.get("grade"),
                }
                if not fact["student_id"]:
                    continue
                fact_text = (
                    f"Học sinh {fact['student_name']} ({fact['student_id']}) học {fact['class_name']}, "
                    f"{fact['grade']}"
                )
                data["facts"].append({
                    "fact": fact_text,
                    "source": f"lookup_student:{fact['student_id']}",
                    "date": created_at,
                    "data": fact,
                })
        # Keep files bounded and only retain the latest fact for each student.
        by_source: dict[str, dict[str, Any]] = {}
        for fact in data["facts"]:
            by_source[fact["source"]] = fact
        data["facts"] = list(by_source.values())[-100:]
        data["turns"] = data["turns"][-50:]
        self.save(data)
