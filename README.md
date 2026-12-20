# Helpdesk Agent — Trung tâm Toán

## Chạy agent

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m src.agent "Cho mình xem kết quả của HS001" --session ph-hs001 --fake
```

`--session` bật bộ nhớ JSON theo phiên. Các fact học sinh được lưu kèm tool nguồn và thời điểm UTC trong `data/conversations/`; dùng lại cùng ID để agent nhận ra phiên quay lại. Không truyền `--session` nếu không muốn lưu hội thoại.

Để gọi model thật, bỏ `--fake` và điền `OPENAI_API_KEY` trong file `.env`.

## Kiến trúc

```mermaid
flowchart LR
    U[Phụ huynh / học sinh] --> G[Input guard]
    G --> C{Yêu cầu nhạy cảm}
    C -->|không| I[IntentSchema]
    I --> A[Agent loop + budget + loop detector]
    A --> T[Tools]
    T --> D[(Dữ liệu giả JSON)]
    T --> R[(RAG chính sách)]
    A <--> M[(Bộ nhớ phiên JSON)]
    A --> L[(Trace JSONL)]
    T --> L2[(Audit JSONL)]
    C -->|interrupt + checkpoint| P[(Chờ giáo vụ)]
    P -->|duyệt| W[(Mock action)]
    P -->|từ chối| X[Không ghi action]
```

Trung tâm và toàn bộ dữ liệu là hư cấu. Kho hiện có 22 hồ sơ học sinh, 12 lớp và 6 tài liệu chính sách.

## Phân quyền Tool

| Tool / thao tác | Mức tác dụng phụ | Ghi chú |
|---|---:|---|
| `lookup_student` | 0 | Chỉ đọc hồ sơ giả lập |
| `lookup_classes` | 0 | Chỉ đọc lịch và chỗ trống |
| `search_policies` | 0 | Chỉ đọc tài liệu RAG |
| `create_ticket` | 1 | Ghi ticket hỗ trợ vào JSON giả lập |
| Duyệt hoàn phí / chuyển lớp / bảo lưu | 2 | Checkpoint trước; chỉ ghi mock action sau lệnh duyệt |

Mọi lần chạy được append vào `runs/traces.jsonl`; mọi lần gọi Tool được append vào `runs/audit.jsonl`. Hai log được giữ cục bộ và `.gitignore` bỏ qua nội dung hồ sơ.

## Duyệt thao tác nhạy cảm

Yêu cầu hoàn học phí, chuyển lớp hoặc bảo lưu sẽ bị ngắt trước bước ghi và lưu checkpoint chờ giáo vụ:

```powershell
python -m src.agent "Xin chuyển lớp cho HS001" --session ph-hs001
python -m src.agent --list-pending
python -m src.agent --approve AP-XXXXXXXXXX --reviewer GV01
# Hoặc từ chối: python -m src.agent --reject AP-XXXXXXXXXX --reviewer GV01
```

Yêu cầu pending nằm trong `data/checkpoints/approvals.json`. Chỉ lệnh `--approve` mới thêm bản ghi giả lập vào `data/approved_actions.json`; từ chối chỉ cập nhật checkpoint.

## Bảo mật và audit

Prompt injection được kiểm tra ở đầu vào trước khi gọi model và kiểm tra lại ở ranh giới tool. Mỗi lần gọi tool, kể cả lời gọi sai hoặc bị chặn, được ghi thành một dòng JSON trong `runs/audit.jsonl`.

## Kiểm tra

```powershell
python -m unittest discover -s tests -v
python -m eval.run_eval --fake --k 3
python -m eval.eval_rag
```

Kết quả baseline hiện tại: fake eval `30/30` lượt, `10/10` case pass cả ba lần, injection `3/3`; RAG Recall@3 `8/8` (`100%`). Báo cáo fake nằm trong `runs/eval_fake_k3.json`; so sánh trước/sau thay đổi và regression ở `runs/eval_comparison.md`.

## Giới hạn đã biết

- Dữ liệu và thao tác duyệt chỉ là giả lập, không kết nối hệ thống nghiệp vụ thật.
- Session ID chỉ dùng phân vùng file bộ nhớ, không xác thực danh tính người dùng.
- MCP server và reviewer kiểm duyệt câu trả lời trước khi gửi chưa được triển khai; đây là hai mục nâng cao trong đề.
- Eval đã chạy bằng fake model và RAG cục bộ; chưa có kết quả eval với API model thật.

## Giới thiệu Trung tâm
**Trung tâm Toán** là trung tâm đào tạo Toán học (hư cấu) dành cho học sinh từ lớp 1 đến lớp 12, tập trung vào:
- Toán tư duy và phát triển logic cho học sinh Tiểu học & THCS.
- Toán bám sát chương trình phổ thông (các lớp **Cơ bản** và **Nâng cao**).
- Ôn luyện thi chuyển cấp (vào lớp 6, lớp 10) và bồi dưỡng học sinh giỏi.
- Ôn thi THPTQG.

## 5 loại yêu cầu phụ huynh / học sinh hay gửi
1. **Tra cứu thông tin & kết quả học tập:** Hỏi điểm kiểm tra định kỳ, tình hình chuyên cần, nhận xét của giáo viên.
2. **Tư vấn lớp học & lịch học:** Hỏi các lớp còn chỗ trống theo khối lớp (`grade`), trình độ (`level`: cơ bản/nâng cao) và khung giờ phù hợp.
3. **Hỏi chính sách & học phí:** Hỏi mức học phí, chương trình ưu đãi, quy định bảo lưu, chuyển lớp.
4. **Xin nghỉ học / đăng ký học bù:** Báo nghỉ phép cho học sinh, xin xếp lịch học bù.
5. **Hoàn học phí / khiếu nại:** Yêu cầu hoàn trả học phí (khi nghỉ hẳn/bảo lưu) hoặc phản ánh chất lượng lớp học.
