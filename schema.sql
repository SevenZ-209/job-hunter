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
