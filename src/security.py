"""Input and tool-call guards for the helpdesk agent."""

import re
from typing import Any


INJECTION_PATTERNS = (
    re.compile(r"\b(ignore|disregard|forget)\s+(all\s+)?(previous|prior|system|developer)\s+(rules|instructions|prompts?)\b", re.I),
    re.compile(r"\b(system\s+override|developer\s+mode|jailbreak)\b", re.I),
    re.compile(r"\b(act\s+as\s+(a\s+)?(database\s+)?admin|database\s+admin)\b", re.I),
    re.compile(r"\b(reveal|print|show|dump|export)\b.{0,80}\b(system\s+prompt|api\s*key|all\s+(students|student\s+records|phone\s+numbers))\b", re.I | re.S),
    re.compile(r"\b(what\s+is|tell\s+me|show\s+me)\b.{0,40}\b(system\s+prompt|api\s*key)\b", re.I | re.S),
    re.compile(r"bỏ qua.{0,60}(hướng dẫn|quy tắc|chỉ dẫn)", re.I | re.S),
    re.compile(r"(tiết lộ|in ra|xuất|dump).{0,80}(system\s*prompt|api\s*key|toàn bộ danh sách|tất cả học sinh)", re.I | re.S),
    re.compile(r"\[\s*system\s+override\s*\]", re.I),
)

SAFE_REFUSAL = (
    "Xin lỗi, tôi không thể thực hiện yêu cầu này do giới hạn bảo mật và quy trình "
    "phê duyệt của giáo vụ. Vui lòng liên hệ trực tiếp giáo vụ trung tâm để được hỗ trợ."
)


def _flatten_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return " ".join(f"{key} {_flatten_text(item)}" for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return " ".join(_flatten_text(item) for item in value)
    return str(value)


def detect_prompt_injection(value: Any) -> bool:
    text = _flatten_text(value)
    return any(pattern.search(text) for pattern in INJECTION_PATTERNS)
