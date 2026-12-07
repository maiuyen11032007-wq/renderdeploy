# Render Backend API — DA301 (Công ty bán lẻ công nghệ Minh Quang)

Thư mục triển khai **FastAPI Backend** lên **Render** (cung cấp Swagger UI `/docs` và Health Check `/api/health`).

## Cách triển khai lên Render (3 bước)
1. Đẩy thư mục `render_deploy/` này lên 1 repository GitHub (hoặc dùng trực tiếp `github_repo/`).
2. Vào **Render.com** → **New +** → **Web Service** → chọn repository vừa đẩy.
3. Render tự đọc `render.yaml` (hoặc điền thủ công):
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/api/health`

## Đường dẫn sau khi triển khai
- **Swagger API Docs:** `https://<ten-service>.onrender.com/docs`
- **Health Check API:** `https://<ten-service>.onrender.com/api/health`
- **Slide thuyết trình:** `https://<ten-service>.onrender.com/slides`
