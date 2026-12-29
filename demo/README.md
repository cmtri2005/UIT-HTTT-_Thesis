# Demo ViLexGraph

```bash
bash demo/run.sh      # mở http://127.0.0.1:8000
```

- **Câu hỏi mẫu** phát lại kết quả đã lưu của lượt r1 (ViLexGraph và Hybrid RAG), không gọi mô hình. Xem được ngay khi bật máy chủ.
- **Hỏi trực tiếp** truy xuất trên kho thật rồi gọi GPT-4o mini, cần mạng và `OPENAI_API_KEY` trong `.env`. Trên máy 8 GB RAM, một câu hỏi mới ở hai ngày mất khoảng 50 giây. Thứ hạng truy xuất được lưu lại, nên hỏi lại đúng câu và ngày đó chỉ còn thời gian sinh câu trả lời.
- Bật máy chủ trước giờ trình bày vài phút để nạp 2,5 GB vectơ.

| Thư mục | Nội dung |
|---|---|
| `backend/app.py` | API (FastAPI), dùng lại `scripts/demo.handle_request` và cấu hình đã khóa của lượt chạy cuối |
| `backend/examples.json` | Danh sách câu hỏi mẫu |
| `backend/prepare.py` | Dựng `runtime/embed` từ bản sao vectơ ở `graphrag-legal-thesis` |
| `frontend/` | Giao diện React; khi sửa giao diện, chạy `npm run dev` song song với máy chủ |

Kiểm thử, không gọi mô hình: `demo/.venv/bin/python -m pytest demo/backend -q`
