import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from src.rag import search_policies

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
STUDENTS_FILE = DATA_DIR / "students.json"
CLASSES_FILE = DATA_DIR / "classes.json"
TICKETS_FILE = DATA_DIR / "tickets.json"

ALLOWED_TICKET_CATEGORIES = ("xin_nghi", "hoc_bu", "hen_tu_van", "khieu_nai")


def _load_json(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _normalize_phone(phone: str) -> str:
    return re.sub(r"[\s\-\.]", "", phone.strip())


def _normalize_grade(grade: str) -> str:
    cleaned = grade.strip().lower()
    digits = re.search(r"\d+", cleaned)
    if digits:
        return f"lớp {digits.group(0)}"
    return cleaned


def lookup_student(
    student_id: Optional[str] = None,
    phone: Optional[str] = None,
    student_name: Optional[str] = None,
    class_name: Optional[str] = None,
) -> dict[str, Any]:
    """Tra cứu thông tin và kết quả học tập của học sinh theo mã học sinh, SĐT hoặc tên học sinh (có thể kèm tên/mã lớp).

    Chỉ đọc dữ liệu từ data/students.json (không tác dụng phụ).
    Không dùng để tra lịch học hay sĩ số lớp trống (dùng lookup_classes thay thế).
    Ví dụ: student_id="HS001", phone="0900000001", hoặc student_name="Nguyễn Gia Bảo", class_name="T7NC1".
    """
    sid = student_id.strip().upper() if student_id else None
    norm_phone = _normalize_phone(phone) if phone else None
    norm_name = student_name.strip().lower() if student_name else None
    norm_class = class_name.strip().lower() if class_name else None

    if not sid and not norm_phone and not norm_name:
        return {
            "ok": False,
            "error": "missing_identifier",
            "hint": "Cần cung cấp student_id (ví dụ: HS001), phone (ví dụ: 0900000001) hoặc student_name (có thể kèm class_name).",
        }

    if sid and not re.fullmatch(r"HS\d{3}", sid):
        return {
            "ok": False,
            "error": "invalid_student_id",
            "hint": "Mã học sinh phải có định dạng HS + 3 chữ số, ví dụ: HS001.",
        }

    if norm_phone and not re.fullmatch(r"\d{9,11}", norm_phone):
        return {
            "ok": False,
            "error": "invalid_phone",
            "hint": "Số điện thoại phải gồm 9-11 chữ số, ví dụ: 0900000001.",
        }

    students = _load_json(STUDENTS_FILE)
    matches = []
    for student in students:
        id_match = (sid is None) or (student["student_id"].upper() == sid)
        phone_match = (norm_phone is None) or (
            _normalize_phone(student["phone"]) == norm_phone
        )
        name_match = (norm_name is None) or (
            norm_name in student["student_name"].lower()
        )
        class_match = (norm_class is None) or (
            norm_class in student["class_id"].lower()
            or norm_class in student["class_name"].lower()
        )
        if id_match and phone_match and name_match and class_match:
            matches.append(student)

    if not matches:
        return {
            "ok": False,
            "error": "student_not_found",
            "hint": "Không tìm thấy học sinh khớp thông tin. Hãy nhờ phụ huynh/học sinh kiểm tra lại mã học sinh hoặc số điện thoại đã đăng ký.",
        }

    return {
        "ok": True,
        "count": len(matches),
        "students": matches,
    }


def lookup_classes(
    grade: Optional[str] = None,
    level: Optional[str] = None,
    class_name: Optional[str] = None,
    only_available: bool = False,
) -> dict[str, Any]:
    """Tra cứu lịch học và sĩ số lớp còn trống theo khối lớp, trình độ hoặc tên/mã lớp.

    Chỉ đọc dữ liệu từ data/classes.json (không tác dụng phụ).
    Không dùng để tra điểm số hay thông tin cá nhân học sinh (dùng lookup_student thay thế).
    Ví dụ: grade="lớp 7", level="cơ bản", only_available=True.
    """
    norm_grade = _normalize_grade(grade) if grade else None
    norm_level = level.strip().lower() if level else None
    norm_name = class_name.strip().lower() if class_name else None

    classes = _load_json(CLASSES_FILE)
    results = []

    for cls in classes:
        available_slots = max(0, cls["capacity"] - cls["enrolled"])

        if norm_grade and _normalize_grade(cls["grade"]) != norm_grade:
            continue
        if norm_level and norm_level not in cls["level"].lower():
            continue
        if norm_name and (
            norm_name not in cls["class_id"].lower()
            and norm_name not in cls["class_name"].lower()
        ):
            continue
        if only_available and available_slots == 0:
            continue

        results.append(
            {
                "class_id": cls["class_id"],
                "class_name": cls["class_name"],
                "grade": cls["grade"],
                "level": cls["level"],
                "schedule": cls["schedule"],
                "room": cls["room"],
                "teacher": cls["teacher"],
                "capacity": cls["capacity"],
                "enrolled": cls["enrolled"],
                "available_slots": available_slots,
            }
        )

    if not results:
        return {
            "ok": True,
            "count": 0,
            "classes": [],
            "hint": "Không tìm thấy lớp phù hợp với điều kiện lọc. Có thể thử bỏ bớt bộ lọc trình độ hoặc đặt only_available=False.",
        }

    return {
        "ok": True,
        "count": len(results),
        "classes": results,
    }


def _save_json(path: Path, data: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def create_ticket(
    category: str,
    summary: str,
    contact_phone: str,
    student_id: Optional[str] = None,
    student_name: Optional[str] = None,
    preferred_time: Optional[str] = None,
) -> dict[str, Any]:
    """Tạo ticket hỗ trợ mới (xin nghỉ, học bù, hẹn tư vấn, khiếu nại) và lưu vào data/tickets.json.

    Tool Contract:
    1. Mục đích & Tác dụng phụ: Ghi mới 1 bản ghi ticket vào data/tickets.json (Side-effect level 1: append-only).
       KHÔNG dùng để hoàn học phí, chuyển lớp hay bảo lưu (các yêu cầu đó cần giáo vụ duyệt).
    2. Đầu vào: category thuộc {xin_nghi, hoc_bu, hen_tu_van, khiếu_nai -> khieu_nai}, summary >= 10 ký tự,
       contact_phone gồm 9-11 chữ số; tùy chọn student_id (HSxxx), student_name, preferred_time.
    3. Đầu ra thành công: {"ok": True, "ticket": {...}}.
    4. Đầu ra lỗi: {"ok": False, "error": "<mã_lỗi>", "hint": "<hướng dẫn khắc phục>"}.
    """
    norm_cat = (category or "").strip().lower()
    if norm_cat not in ALLOWED_TICKET_CATEGORIES:
        return {
            "ok": False,
            "error": "invalid_category",
            "hint": f"category phải thuộc một trong các giá trị: {', '.join(ALLOWED_TICKET_CATEGORIES)}.",
        }

    clean_summary = (summary or "").strip()
    if len(clean_summary) < 10:
        return {
            "ok": False,
            "error": "invalid_summary",
            "hint": "summary cần mô tả rõ yêu cầu với độ dài tối thiểu 10 ký tự.",
        }

    norm_phone = _normalize_phone(contact_phone or "")
    if not re.fullmatch(r"\d{9,11}", norm_phone):
        return {
            "ok": False,
            "error": "invalid_phone",
            "hint": "contact_phone phải gồm 9-11 chữ số, ví dụ: 0900000001.",
        }

    sid = student_id.strip().upper() if student_id else None
    resolved_name = student_name.strip() if student_name else None
    if sid:
        if not re.fullmatch(r"HS\d{3}", sid):
            return {
                "ok": False,
                "error": "invalid_student_id",
                "hint": "student_id phải có định dạng HS + 3 chữ số, ví dụ: HS001.",
            }
        students = _load_json(STUDENTS_FILE)
        matched = next((s for s in students if s["student_id"].upper() == sid), None)
        if not matched:
            return {
                "ok": False,
                "error": "student_not_found",
                "hint": f"Không tìm thấy học sinh có mã {sid} trong hệ thống. Hãy kiểm tra lại mã học sinh trước khi tạo ticket.",
            }
        if not resolved_name:
            resolved_name = matched["student_name"]

    try:
        tickets = _load_json(TICKETS_FILE) if TICKETS_FILE.exists() else []
        max_num = 0
        for tk in tickets:
            m = re.fullmatch(r"TK(\d+)", str(tk.get("ticket_id", "")).upper())
            if m:
                max_num = max(max_num, int(m.group(1)))
        new_ticket = {
            "ticket_id": f"TK{max_num + 1:03d}",
            "category": norm_cat,
            "student_id": sid,
            "student_name": resolved_name,
            "contact_phone": norm_phone,
            "summary": clean_summary,
            "preferred_time": preferred_time.strip() if preferred_time else None,
            "status": "open",
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        tickets.append(new_ticket)
        _save_json(TICKETS_FILE, tickets)
    except OSError as exc:
        return {
            "ok": False,
            "error": "write_error",
            "hint": f"Không thể ghi ticket vào hệ thống: {exc}. Hãy thử lại sau hoặc báo giáo vụ.",
        }

    return {
        "ok": True,
        "ticket": new_ticket,
    }


TOOLS: dict[str, Callable[..., dict[str, Any]]] = {
    "lookup_student": lookup_student,
    "lookup_classes": lookup_classes,
    "create_ticket": create_ticket,
    "search_policies": search_policies,
}

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "lookup_student",
            "description": (
                "Tra cứu thông tin, chuyên cần, điểm kiểm tra định kỳ và nhận xét giáo viên của học sinh "
                "theo student_id (ví dụ: HS001) hoặc phone (ví dụ: 0900000001). "
                "Chỉ đọc, không tác dụng phụ. Không dùng để tra lịch học hoặc sĩ số lớp trống."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {
                        "type": "string",
                        "description": "Mã học sinh định dạng HS + 3 chữ số, ví dụ: HS001.",
                    },
                    "phone": {
                        "type": "string",
                        "description": "Số điện thoại phụ huynh/học sinh đã đăng ký, ví dụ: 0900000001.",
                    },
                    "student_name": {
                        "type": "string",
                        "description": "Họ tên (hoặc một phần tên) học sinh, ví dụ: 'Nguyễn Gia Bảo'.",
                    },
                    "class_name": {
                        "type": "string",
                        "description": "Mã lớp hoặc tên lớp để lọc thêm khi tra theo tên, ví dụ: 'T7NC1' hoặc 'Toán 7'.",
                    },
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lookup_classes",
            "description": (
                "Tra cứu danh sách lớp học, lịch học, giáo viên và số chỗ trống (available_slots) "
                "theo khối lớp (grade), trình độ (level), tên/mã lớp (class_name) hoặc chỉ lớp còn chỗ. "
                "Chỉ đọc, không tác dụng phụ. Không dùng để tra điểm số học sinh."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "grade": {
                        "type": "string",
                        "description": "Khối lớp cần tìm, ví dụ: 'lớp 7' hoặc '7'.",
                    },
                    "level": {
                        "type": "string",
                        "enum": ["cơ bản", "nâng cao", "luyện thi"],
                        "description": "Trình độ lớp học.",
                    },
                    "class_name": {
                        "type": "string",
                        "description": "Mã lớp hoặc một phần tên lớp, ví dụ: 'T7NC1' hoặc 'Toán 7'.",
                    },
                    "only_available": {
                        "type": "boolean",
                        "description": "Nếu true, chỉ trả về các lớp còn chỗ trống (available_slots > 0).",
                    },
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_ticket",
            "description": (
                "Tạo ticket hỗ trợ mới (xin nghỉ phép, đăng ký học bù, hẹn tư vấn, khiếu nại) "
                "và lưu vào data/tickets.json. Tác dụng phụ mức 1 (ghi dữ liệu mới). "
                "KHÔNG dùng để hoàn học phí, chuyển lớp hay bảo lưu (các yêu cầu đó cần giáo vụ duyệt). "
                "Lỗi trả về dạng {ok: false, error, hint}."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": ["xin_nghi", "hoc_bu", "hen_tu_van", "khieu_nai"],
                        "description": "Loại yêu cầu hỗ trợ.",
                    },
                    "summary": {
                        "type": "string",
                        "description": "Nội dung tóm tắt yêu cầu (tối thiểu 10 ký tự).",
                    },
                    "contact_phone": {
                        "type": "string",
                        "description": "Số điện thoại liên hệ của phụ huynh/học sinh (9-11 chữ số).",
                    },
                    "student_id": {
                        "type": "string",
                        "description": "Mã học sinh nếu có, định dạng HS + 3 chữ số (ví dụ: HS001).",
                    },
                    "student_name": {
                        "type": "string",
                        "description": "Họ tên học sinh nếu có.",
                    },
                    "preferred_time": {
                        "type": "string",
                        "description": "Khung giờ/ngày mong muốn (nếu là xin nghỉ, học bù hoặc hẹn tư vấn).",
                    },
                },
                "required": ["category", "summary", "contact_phone"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_policies",
            "description": (
                "Tra cứu tài liệu chính sách và FAQ của Trung tâm Toán Tư Duy Alpha (học phí, ưu đãi, "
                "học bổng, quy định xin nghỉ/học bù, chuyển lớp, bảo lưu, hoàn học phí, nội quy, lịch kiểm tra). "
                "Chỉ đọc, không tác dụng phụ (mức 0). Không dùng để tra điểm số học sinh hay sĩ số lớp cụ thể. "
                "Mỗi đoạn trả về có mã trích dẫn [doc#n] — bắt buộc gắn [doc#n] vào câu trả lời."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Câu hỏi hoặc từ khóa chính sách cần tra cứu.",
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "Số đoạn chính sách tối đa trả về (1-5, mặc định 3).",
                    },
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
]
