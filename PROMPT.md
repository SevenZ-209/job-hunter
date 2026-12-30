# Personal AI Job Hunter — Execution Plan for Antigravity

## 1. Project Overview
Xây dựng hệ thống tự động quét việc làm IT (Intern / Fresher / Trainee tại TP.HCM), chấm điểm độ khớp với CV bằng Gemini API, lưu trữ trên **Neon Postgres**, hiển thị qua Dashboard **Next.js**, và gửi thông báo qua **Telegram**.

## 2. Tech Stack & Architecture (Monorepo)
- **Web (`web/`):** Next.js (App Router, TypeScript, Tailwind CSS), `@neondatabase/serverless`. Deploy lên Vercel.
- **Worker (`worker/`):** Python 3.11+, `python-jobspy`, `psycopg2-binary`, `google-genai`, `python-dotenv`, `requests`.
- **Database:** Neon Postgres (`DATABASE_URL` cho Next.js serverless; `DATABASE_URL_UNPOOLED` cho script migration DDL, fallback về `DATABASE_URL`). Project đã liên kết: `autumn-mountain-11114190` (branch `production`).
- **Automation:** GitHub Actions (`.github/workflows/scan-jobs.yml`) chạy tự động lúc 08:00 và 20:00 giờ Việt Nam (`0 1,13 * * *`).

## 3. Folder Structure
```text
job-hunter/
├── .env                          # Đã có biến Neon; thêm GEMINI_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
├── .gitignore                    # Đã chặn .neon, .env, .env.local; bổ sung node_modules, __pycache__, .venv nếu thiếu
├── schema.sql                    # SQL khởi tạo bảng trên Neon
├── .github/workflows/
│   └── scan-jobs.yml
├── web/
│   ├── app/
│   │   ├── page.tsx              # Dashboard Job Matches
│   │   ├── cv/page.tsx           # Quản lý CV Profiles
│   │   └── api/
│   │       ├── cvs/route.ts
│   │       ├── cvs/[id]/route.ts
│   │       ├── matches/route.ts
│   │       └── matches/[id]/route.ts
│   └── lib/db.ts
└── worker/
    ├── requirements.txt
    ├── init_db.py                # Chạy schema.sql lên Neon
    ├── config.py
    ├── scraper.py
    ├── matcher.py
    ├── notifier.py
    └── run_pipeline.py
```

## 4. Database Schema (`schema.sql`)
```sql
CREATE TABLE IF NOT EXISTS cv_profiles (
    id SERIAL PRIMARY KEY,
    label VARCHAR(100) NOT NULL,
    raw_text TEXT NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS jobs (
    id SERIAL PRIMARY KEY,
    source VARCHAR(50) NOT NULL,
    external_id VARCHAR(255) UNIQUE NOT NULL,
    title VARCHAR(255) NOT NULL,
    company VARCHAR(255),
    location VARCHAR(255),
    url TEXT NOT NULL,
    description TEXT,
    posted_at TIMESTAMP,
    scraped_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS job_matches (
    id SERIAL PRIMARY KEY,
    job_id INTEGER REFERENCES jobs(id) ON DELETE CASCADE,
    cv_id INTEGER REFERENCES cv_profiles(id) ON DELETE CASCADE,
    score INTEGER NOT NULL CHECK (score >= 0 AND score <= 100),
    matched_skills JSONB DEFAULT '[]',
    missing_skills JSONB DEFAULT '[]',
    red_flags JSONB DEFAULT '[]',
    ai_note TEXT,
    status VARCHAR(20) DEFAULT 'new',
    notified BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(job_id, cv_id)
);

CREATE INDEX IF NOT EXISTS idx_job_matches_score ON job_matches(score DESC);
CREATE INDEX IF NOT EXISTS idx_job_matches_status ON job_matches(status);
```

---

## 5. Execution Rules for Agent
- **Thực hiện tuần tự từng Phase.** Sau khi xong mỗi Phase, tự kiểm tra (chạy build/script test), báo cáo kết quả và **chờ người dùng xác nhận** trước khi sang Phase tiếp theo.
- Không hardcode bất kỳ API key hay mật khẩu nào; luôn đọc từ `.env`.
- Giữ nguyên toàn bộ các biến Neon đã có trong `.env` và không xóa các dòng bảo mật đã có trong `.gitignore`.

### Phase 1: Database & Next.js CV Manager
1. Kiểm tra `.gitignore` (giữ nguyên các dòng `.neon`, `.env`, `.env.local`, `.env.*.local` và bổ sung `node_modules/`, `__pycache__/`, `.venv/` nếu còn thiếu). Tạo `schema.sql` và `worker/init_db.py` (dùng `psycopg2` đọc `DATABASE_URL_UNPOOLED` từ `.env`, fallback về `DATABASE_URL`, chạy `schema.sql` lên Neon). Chạy `worker/init_db.py` để xác nhận kết nối Neon và tạo bảng thành công.
2. Khởi tạo Next.js (App Router, TypeScript, Tailwind CSS) trong `web/`.
3. Cài `@neondatabase/serverless`, cấu hình `web/lib/db.ts` đọc `DATABASE_URL` từ biến môi trường (đảm bảo Next.js đọc được biến từ `.env` ở thư mục gốc hoặc symlink/copy cấu hình phù hợp mà không làm lộ key lên Git).
4. Tạo API `GET/POST /api/cvs` và `PATCH/DELETE /api/cvs/[id]`.
5. Dựng layout có thanh Navigation (2 tab: **Job Matches** `/` và **My CVs** `/cv`) và trang `/cv` cho phép thêm, sửa, xóa, bật/tắt `is_active` cho từng CV profile.
6. Chạy thử server Next.js để xác nhận không có lỗi build/TypeScript.

### Phase 2: Python Scraper & Hard Filter
1. Tạo `worker/requirements.txt` gồm: `python-jobspy`, `psycopg2-binary`, `python-dotenv`, `google-genai`, `requests`. Tạo virtual environment trong `worker/.venv` và cài đặt các thư viện này.
2. Tạo `worker/config.py`:
   - `LOCATION = "Ho Chi Minh City, Vietnam"`
   - `SEARCH_TERMS = ["Backend Intern", "Java Intern", "Full Stack Intern", "Software Engineer Intern", "QA QC Intern", "QC Trainee"]`
   - `SITES = ["linkedin", "indeed"]`, `HOURS_OLD = 72`, `RESULTS_WANTED = 20`
   - `EXCLUDED_TITLE_KEYWORDS = ["senior", "lead", "manager", "principal", "architect", "middle", "mid-level", "director", "head of", "3+ years", "5+ years"]`
3. Tạo `worker/scraper.py`: gọi `scrape_jobs`, lọc bỏ các job có title chứa từ khóa trong `EXCLUDED_TITLE_KEYWORDS` (case-insensitive), insert vào bảng `jobs` với `ON CONFLICT (external_id) DO NOTHING`.
4. Chạy thử `python worker/scraper.py` (giới hạn `results_wanted=5` khi test) và in ra số lượng job mới lưu vào Neon.

### Phase 3: Gemini Matching Engine & Telegram Notifier
1. Tạo `worker/matcher.py`:
   - Lấy các `cv_profiles` có `is_active = TRUE` và các `jobs` chưa được chấm điểm với CV đó trong `job_matches`.
   - Dùng `google-genai` với model `gemini-2.5-flash` chấm điểm từng cặp `(CV, JD)`, ép trả về Structured JSON gồm:
     - `score` (int 0–100, chấm thực tế cho sinh viên năm cuối/intern)
     - `matched_skills` (list[str])
     - `missing_skills` (list[str])
     - `red_flags` (list[str]: yêu cầu kinh nghiệm 2+ năm ẩn trong mô tả, yêu cầu chứng chỉ ngoại ngữ bắt buộc, địa điểm xa trung tâm TP.HCM...)
     - `ai_note` (str: 2 câu ngắn bằng tiếng Việt giải thích nên hay không nên nộp)
   - Lưu vào `job_matches`, thêm `time.sleep(2)` giữa các request để tránh rate limit.
2. Tạo `worker/notifier.py`: query `job_matches` có `score >= 75` và `notified = FALSE`. Nếu có `TELEGRAM_BOT_TOKEN` và `TELEGRAM_CHAT_ID` trong `.env`, gửi tin nhắn format gọn (Điểm, Vị trí, Công ty, CV khớp, `ai_note`, Link JD) rồi set `notified = TRUE`. Nếu thiếu key Telegram thì bỏ qua nhẹ nhàng không báo lỗi.
3. Tạo `worker/run_pipeline.py` chạy tuần tự `scraper` -> `matcher` -> `notifier`.

### Phase 4: Job Matches Dashboard & GitHub Actions
1. Trong `web/`:
   - Tạo API `GET /api/matches` (join `job_matches`, `jobs`, `cv_profiles`; hỗ trợ filter `cv_id`, `status`, `min_score`; sort `score DESC, scraped_at DESC`) và `PATCH /api/matches/[id]` để đổi `status` (`new`, `saved`, `applied`, `dismissed`).
   - Dựng trang chủ `web/app/page.tsx`:
     - Thanh thống kê nhanh: Tổng job mới, Job khớp >= 75%, Đã lưu, Đã nộp.
     - Bộ lọc theo CV profile, trạng thái, điểm tối thiểu.
     - Danh sách Job Card: Badge điểm (xanh lá >= 75, vàng 50–74, xám < 50), Tiêu đề, Công ty, Địa điểm, Nguồn, Thời gian quét, `ai_note`, tag `matched_skills` (xanh), `missing_skills` (cam), `red_flags` (đỏ), link mở JD gốc, và nút đổi trạng thái nhanh (`Save`, `Applied`, `Dismiss`).
2. Tạo `.github/workflows/scan-jobs.yml` chạy `python worker/run_pipeline.py` vào `0 1,13 * * *` (08:00 & 20:00 giờ VN) và `workflow_dispatch`, truyền biến môi trường từ GitHub Secrets (`DATABASE_URL`, `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`).
3. Chạy `npm run build` trong `web/` để đảm bảo sẵn sàng deploy lên Vercel.