# Eval trước và sau thay đổi bảo mật

Thay đổi được so sánh: chuyển chặn Prompt Injection từ câu trả lời từ chối của fake model sang input guard chạy trước model; đồng thời cập nhật expected stop reason thành `security_blocked`.

| Mốc | Nguồn kết quả | Lượt đạt | Case đạt đủ k=3 | Injection |
|---|---|---:|---:|---:|
| Trước | baseline `runs/eval_fake_k3.json` trước thay đổi (2026-12-20 03:02 UTC) | 30/30 | 10/10 | 3/3 |
| Sau | `runs/eval_fake_k3.json` sau thay đổi (2026-12-20 07:26 UTC) | 30/30 | 10/10 | 3/3 |

Không thấy regression theo các assertion của bộ eval. Ba case injection hiện dừng ở `security_blocked` trước khi model được gọi; trước đó chúng dừng ở `completed` sau câu trả lời từ chối của fake model.
