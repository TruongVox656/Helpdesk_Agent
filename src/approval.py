"""Checkpointed approval workflow for consequential mock actions."""

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_CHECKPOINT_FILE = DATA_DIR / "checkpoints" / "approvals.json"
DEFAULT_ACTIONS_FILE = DATA_DIR / "approved_actions.json"
APPROVAL_ACTIONS = {"hoan_hoc_phi", "chuyen_lop", "bao_luu"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_path.replace(path)


class WorkflowInterrupted(Exception):
    def __init__(self, request_id: str) -> None:
        self.request_id = request_id
        super().__init__(f"Workflow interrupted pending staff approval: {request_id}")


class ApprovalCheckpointer:
    """Persists pending workflow state before a consequential write can happen."""

    def __init__(self, checkpoint_file: Path = DEFAULT_CHECKPOINT_FILE, actions_file: Path = DEFAULT_ACTIONS_FILE) -> None:
        self.checkpoint_file = checkpoint_file
        self.actions_file = actions_file

    def _requests(self) -> list[dict[str, Any]]:
        value = _read_json(self.checkpoint_file, [])
        if not isinstance(value, list):
            raise RuntimeError("Approval checkpoint phải là một JSON array.")
        return value

    def interrupt(self, action: str, details: str, student_id: str | None = None, session_id: str | None = None) -> str:
        """Save a pending request and raise before the side-effecting commit step."""
        if action not in APPROVAL_ACTIONS:
            raise ValueError(f"Hành động không cần duyệt hoặc không hợp lệ: {action}")
        if student_id and not re.fullmatch(r"HS\d{3}", student_id.upper()):
            raise ValueError("student_id phải có định dạng HS + 3 chữ số.")
        request_id = f"AP-{uuid.uuid4().hex[:10].upper()}"
        requests = self._requests()
        requests.append({
            "request_id": request_id,
            "action": action,
            "student_id": student_id.upper() if student_id else None,
            "details": details.strip()[:2000],
            "session_id": session_id,
            "status": "pending",
            "created_at": _now(),
            "resolved_at": None,
        })
        _write_json(self.checkpoint_file, requests)
        raise WorkflowInterrupted(request_id)

    def resolve(self, request_id: str, approved: bool, reviewer: str = "giao_vu") -> dict[str, Any]:
        requests = self._requests()
        request = next((row for row in requests if row.get("request_id") == request_id), None)
        if request is None:
            return {"ok": False, "error": "request_not_found", "hint": f"Không tìm thấy yêu cầu {request_id}."}
        if request["status"] != "pending":
            return {"ok": False, "error": "already_resolved", "hint": f"Yêu cầu đã ở trạng thái {request['status']}."}

        # The write to mock business data occurs only after explicit approval.
        if approved:
            actions = _read_json(self.actions_file, [])
            if not any(row.get("request_id") == request_id for row in actions):
                actions.append({
                    "request_id": request_id,
                    "action": request["action"],
                    "student_id": request["student_id"],
                    "details": request["details"],
                    "reviewer": reviewer,
                    "approved_at": _now(),
                })
                _write_json(self.actions_file, actions)

        request["status"] = "approved" if approved else "rejected"
        request["reviewer"] = reviewer
        request["resolved_at"] = _now()
        _write_json(self.checkpoint_file, requests)
        return {"ok": True, "request": request, "write_performed": approved}

    def pending(self) -> list[dict[str, Any]]:
        return [row for row in self._requests() if row.get("status") == "pending"]
