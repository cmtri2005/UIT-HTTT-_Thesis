# Hướng dẫn cho người viết BE và FE

## FE: chạy được ngay, không cần dữ liệu

```bash
python3 -m venv demo/.venv && demo/.venv/bin/pip install fastapi uvicorn
demo/.venv/bin/uvicorn server:app --app-dir demo/mock --port 8000   # cửa sổ 1: API giả
cd demo/frontend && npm ci && npm run dev                          # cửa sổ 2: http://localhost:5173
```

API giả trả JSON thật đã lưu của bốn câu hỏi mẫu. Kiểu dữ liệu nằm ở `frontend/src/api.ts`.

## BE: cần thêm dữ liệu không có trong git

1. Xin nhóm chỉ mục và cây điều khoản (khoảng 5 GB), vectơ (khoảng 2,5 GB), tệp kết quả r1 và bộ câu hỏi. Đường dẫn khai báo ở đầu `backend/app.py` và `backend/prepare.py`.
2. Tạo `.env` ở thư mục gốc từ `.env.example`, dùng khóa OpenAI của riêng mình.
3. Chạy `bash demo/run.sh`.

Luồng xử lý một câu hỏi: `backend/app.py` → `scripts/demo.py` (`handle_request`) → `src/vilexgraph/framework/` (`retrieve`, `graphx`, `generate`, `verify`).

## API

| Đường dẫn | Dùng để | Trả về |
|---|---|---|
| `GET /api/health` | Kiểm tra dữ liệu đã nạp xong chưa | `ready`, `error`, `model` |
| `GET /api/examples` | Lấy danh sách câu hỏi mẫu | `lineage_id`, `title`, `group`, `dates`, `question` |
| `GET /api/saved?lineage_id&as_of&system` | Lấy kết quả đã lưu; `system` là `vilexgraph` hoặc `hybrid` | `Result` kèm `gold` |
| `POST /api/ask` `{question, as_of}` | Hỏi trực tiếp | `Result` |
| `GET /api/provisions/{id}` | Lấy lịch sử hiệu lực của một điều khoản | `Provision` |

- Ngày có dạng `YYYY-MM-DD`. Khoảng hiệu lực `[từ, đến)` không gồm ngày cuối; `null` nghĩa là chưa có ngày kết thúc.
- `state`: `in_force` (hệ thống trả lời còn hiệu lực), `expired` (hệ thống báo hết hiệu lực), `abstained` (không đủ căn cứ), `no_answer` (chưa sinh được câu trả lời).
- Lỗi trả về `{"detail": ...}`: 404 không tìm thấy, 422 sai dữ liệu nhập, 503 đang nạp dữ liệu.
- Mở `http://127.0.0.1:8000/docs` để thử từng API.

## Quy ước

- Mỗi việc một nhánh, ví dụ `fe/timeline`, `be/ask-api`, rồi mở pull request.
- Đổi dạng JSON thì sửa cùng lúc `backend/app.py`, `mock/`, `frontend/src/api.ts` và bảng trên.
- Chỉ sửa trong `demo/`. `src/`, `scripts/`, `runs/` và `data/` gắn với số liệu khóa luận nên giữ nguyên.
