from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class IntentSchema(BaseModel):
    """Schema phân loại ý định và trích xuất thực thể cho Helpdesk Agent."""

    model_config = ConfigDict(populate_by_name=True)

    intent: Literal[
        "tra_cuu_ket_qua",
        "tu_van_lop_hoc",
        "hoi_chinh_sach",
        "xin_nghi_bu",
        "khieu_nai_hoan_phi",
        "khac",
    ] = Field(description="Ý định chính của phụ huynh hoặc học sinh")

    student_id: Optional[str] = Field(
        default=None,
        description="Mã học sinh nếu có (ví dụ: HS001)",
    )
    student_name: Optional[str] = Field(
        default=None,
        description="Họ tên học sinh nếu được nhắc tới",
    )
    class_name: Optional[str] = Field(
        default=None,
        alias="class",
        description="Tên lớp cụ thể nếu có (ví dụ: 7A1, Toán 7 Nâng Cao)",
    )
    phone: Optional[str] = Field(
        default=None,
        description="Số điện thoại liên hệ của phụ huynh/học sinh",
    )
    grade: Optional[str] = Field(
        default=None,
        description="Khối lớp (ví dụ: lớp 6, lớp 7, lớp 10)",
    )
    level: Optional[str] = Field(
        default=None,
        description="Trình độ lớp (ví dụ: cơ bản, nâng cao, luyện thi)",
    )
