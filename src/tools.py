import json
import re
from pathlib import Path
from typing import Any, Callable, Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
STUDENTS_FILE = DATA_DIR / "students.json"
CLASSES_FILE = DATA_DIR / "classes.json"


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


TOOLS: dict[str, Callable[..., dict[str, Any]]] = {
    "lookup_student": lookup_student,
    "lookup_classes": lookup_classes,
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
]
