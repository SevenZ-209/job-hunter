# Personal AI Job Hunter

Hệ thống tự động quét tin tuyển dụng IT (Intern / Fresher / Trainee tại TP.HCM), lọc cứng các tin không phù hợp, dùng **Gemini AI** chấm điểm độ khớp từng cặp `(CV, JD)` kèm phân tích kỹ năng và red flags, lưu trữ trên **Neon Postgres**, gửi cảnh báo tức thời qua **Telegram Bot** và quản lý trực quan qua **Next.js Dashboard**.

## Kiến trúc hệ thống

```mermaid
flowchart LR
    GHA["GitHub Actions<br/>(08:00 & 20:00 ICT)"] --> SCRAPER["Python Scraper<br/>(python-jobspy + Hard Filter)"]
    SCRAPER -->|"Upsert jobs"| DB[("Neon Postgres")]
    DB -->|"Active CVs + Unscored Jobs"| MATCHER["Gemini Matcher<br/>(google-genai Structured JSON)"]
    MATCHER -->|"Save job_matches"| DB
    DB -->|"score >= 75 & unnotified"| NOTIFIER["Telegram Notifier<br/>(HTML Parse Mode)"]
    NOTIFIER --> TG["Telegram Bot"]

    USER["User"] <--> WEB["Next.js Dashboard<br/>(Vercel · App Router)"]
    WEB <-->|"@neondatabase/serverless"| DB
```

## Tech Stack

| Thành phần | Công nghệ |
| --- | --- |
| **Web & API (`web/`)** | Next.js (App Router), TypeScript, Tailwind CSS, `@neondatabase/serverless`, `pnpm` |
| **Worker Pipeline (`worker/`)** | Python 3.11+, `python-jobspy`, `psycopg2-binary`, `google-genai`, `python-dotenv`, `requests` |
| **Database** | Neon Postgres (`DATABASE_URL` pooled cho Web/Worker, `DATABASE_URL_UNPOOLED` cho DDL migration) |
| **AI Scoring** | Google Gemini API (`gemini-2.5-flash` mặc định, có thể đổi qua biến `GEMINI_MODEL`) với Pydantic Structured JSON Output |
| **Notification** | Telegram Bot API (`parse_mode="HTML"`) |
| **Automation & Hosting** | GitHub Actions (`cron: 0 1,13 * * *` + `workflow_dispatch`) & Vercel |

## Cấu trúc thư mục

```text
job-hunter/
├── schema.sql                       # DDL khởi tạo bảng cv_profiles, jobs, job_matches & indexes
├── .github/workflows/
│   └── scan-jobs.yml                # Pipeline tự động chạy lúc 08:00 & 20:00 giờ Việt Nam
├── web/                             # Next.js Dashboard (deploy lên Vercel)
│   ├── app/
│   │   ├── page.tsx                 # Dashboard Job Matches (thống kê, bộ lọc, đổi trạng thái)
│   │   ├── cv/page.tsx              # Quản lý CV Profiles (CRUD + bật/tắt is_active)
│   │   └── api/
│   │       ├── cvs/                 # GET/POST /api/cvs & PATCH/DELETE /api/cvs/[id]
│   │       └── matches/             # GET /api/matches & PATCH /api/matches/[id]
│   ├── components/Navbar.tsx
│   └── lib/db.ts                    # Kết nối Neon serverless
└── worker/                          # Python Pipeline
    ├── requirements.txt
    ├── config.py                    # Từ khóa tìm kiếm, Hard Filter, Gemini model, threshold
    ├── init_db.py                   # Chạy schema.sql lên Neon Postgres
    ├── scraper.py                   # Cào LinkedIn/Indeed + Hard Filter + deduplicate
    ├── matcher.py                   # Chấm điểm (CV, JD) bằng Gemini Structured JSON
    ├── notifier.py                  # Gửi Telegram cho job >= MATCH_THRESHOLD
    └── run_pipeline.py              # Chạy tuần tự scraper -> matcher -> notifier
```

## Hướng dẫn cài đặt Local

### 1. Biến môi trường (`.env`)
Tạo file `.env` ở thư mục gốc *(file này đã được `.gitignore` chặn)*:

```env
DATABASE_URL="postgresql://..."
DATABASE_URL_UNPOOLED="postgresql://..."
GEMINI_API_KEY="your_gemini_api_key"
TELEGRAM_BOT_TOKEN="your_telegram_bot_token"   # Tùy chọn
TELEGRAM_CHAT_ID="your_telegram_chat_id"       # Tùy chọn
# GEMINI_MODEL="gemini-2.5-flash"              # Tùy chọn
# MATCH_THRESHOLD="75"                         # Tùy chọn
```

### 2. Khởi tạo Python Worker & Database
```bash
python -m venv worker/.venv
# Windows PowerShell:
worker\.venv\Scripts\pip install -r worker\requirements.txt
worker\.venv\Scripts\python worker\init_db.py
```

### 3. Chạy Web Dashboard (`web/`)
```bash
cd web
pnpm install
pnpm run dev
```
Mở `http://localhost:3000/cv` để thêm các phiên bản CV (bật `is_active`), sau đó xem kết quả tại `http://localhost:3000`.

### 4. Chạy Pipeline thủ công
```bash
# Chạy từng bước:
worker\.venv\Scripts\python worker\scraper.py --results-wanted 10
worker\.venv\Scripts\python worker\matcher.py --limit 10
worker\.venv\Scripts\python worker\notifier.py

# Hoặc chạy trọn bộ pipeline:
worker\.venv\Scripts\python worker\run_pipeline.py
```

## Hướng dẫn Deploy

### 1. Deploy Web lên Vercel
1. Import repository này vào **Vercel**.
2. Đặt **Root Directory** là `web`.
3. Thêm Environment Variable:
   - `DATABASE_URL`: chuỗi kết nối **pooled** của Neon Postgres.
4. Deploy (Vercel tự nhận `pnpm-lock.yaml` và chạy `pnpm run build`).

### 2. Kích hoạt tự động quét trên GitHub Actions
Vào **Repository → Settings → Secrets and variables → Actions**:
- **Secrets (bắt buộc):** `DATABASE_URL`, `GEMINI_API_KEY`
- **Secrets (tùy chọn Telegram):** `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
- **Variables (tùy chọn):** `GEMINI_MODEL` (mặc định `gemini-2.5-flash`), `MATCH_THRESHOLD` (mặc định `75`)

Workflow `.github/workflows/scan-jobs.yml` sẽ tự chạy lúc **08:00** và **20:00** giờ Việt Nam mỗi ngày, hoặc bạn có thể bấm **Run workflow** thủ công trong tab **Actions**.
