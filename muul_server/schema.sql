-- 무울 목업 서버 스키마 (SQLite). 설계: 설계/10_서버_DB설계.md
PRAGMA foreign_keys = ON;

-- 기기 ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS devices (
    id            TEXT PRIMARY KEY,
    token_hash    TEXT NOT NULL UNIQUE,
    created_at    INTEGER NOT NULL,
    last_seen_at  INTEGER NOT NULL
);

-- 행동 목록 (시드: owner_device_id NULL) ------------------------------------
CREATE TABLE IF NOT EXISTS actions (
    id               INTEGER PRIMARY KEY,
    owner_device_id  TEXT REFERENCES devices(id) ON DELETE CASCADE,
    text             TEXT NOT NULL,
    level            INTEGER NOT NULL CHECK (level BETWEEN 1 AND 3),
    minutes          INTEGER NOT NULL CHECK (minutes >= 0),
    category         TEXT NOT NULL,
    times            TEXT NOT NULL,
    place            TEXT NOT NULL CHECK (place IN ('in', 'out', 'any'))
);

CREATE TABLE IF NOT EXISTS device_actions (
    device_id  TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    action_id  INTEGER NOT NULL REFERENCES actions(id) ON DELETE CASCADE,
    favorite   INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0, 1)),
    hidden     INTEGER NOT NULL DEFAULT 0 CHECK (hidden IN (0, 1)),
    PRIMARY KEY (device_id, action_id)
);

-- 한 걸음 ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS steps (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id     TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    created_at    INTEGER NOT NULL,
    day_key       TEXT NOT NULL,
    action_id     INTEGER REFERENCES actions(id) ON DELETE SET NULL,
    action_text   TEXT NOT NULL,
    category      TEXT NOT NULL,
    mood_before   INTEGER NOT NULL CHECK (mood_before BETWEEN 1 AND 5),
    mood_after    INTEGER CHECK (mood_after BETWEEN 1 AND 5),
    completed     INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
    duration_sec  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_steps_day ON steps (device_id, day_key, created_at);

-- 기분 무게 -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS mood_entries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id   TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    day_key     TEXT NOT NULL,
    created_at  INTEGER NOT NULL,
    mood        INTEGER NOT NULL CHECK (mood BETWEEN 1 AND 5),
    step_id     INTEGER REFERENCES steps(id) ON DELETE SET NULL,
    phase       TEXT NOT NULL CHECK (phase IN ('alone', 'before', 'after'))
);
CREATE INDEX IF NOT EXISTS idx_moods_day ON mood_entries (device_id, day_key, created_at);

-- 글과 감정 분석 ---------------------------------------------------------
CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id   TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    day_key     TEXT NOT NULL,
    created_at  INTEGER NOT NULL,
    text        TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('same_day', 'later')),
    step_id     INTEGER REFERENCES steps(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_notes_day ON notes (device_id, day_key, created_at);

CREATE TABLE IF NOT EXISTS emotion_results (
    note_id             INTEGER PRIMARY KEY REFERENCES notes(id) ON DELETE CASCADE,
    emotions            TEXT NOT NULL,           -- JSON 배열
    crisis              INTEGER NOT NULL DEFAULT 0 CHECK (crisis IN (0, 1)),
    first_person_ratio  REAL,
    absolutist_ratio    REAL,
    user_corrected      TEXT
);

-- 날마다 남는 표시 --------------------------------------------------------
CREATE TABLE IF NOT EXISTS day_marks (
    device_id       TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    day_key         TEXT NOT NULL,
    buried_count    INTEGER NOT NULL DEFAULT 0,
    crisis_note_id  INTEGER,                     -- -1 = 흙에 묻은 글
    watered         INTEGER NOT NULL DEFAULT 0 CHECK (watered IN (0, 1)),
    PRIMARY KEY (device_id, day_key)
);

-- 추천에서 보여준 행동 (3일 보관) ------------------------------------------
CREATE TABLE IF NOT EXISTS shown_log (
    device_id  TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    action_id  INTEGER NOT NULL,
    shown_at   INTEGER NOT NULL,
    PRIMARY KEY (device_id, action_id)
);

-- 내 버팀목 --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS safety_plan_items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id    TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    section      INTEGER NOT NULL CHECK (section BETWEEN 1 AND 5),
    text         TEXT NOT NULL,
    contact_uri  TEXT,
    sort_order   INTEGER NOT NULL DEFAULT 0
);

-- 함께 숲 (공유에 동의한 기기만) --------------------------------------------
CREATE TABLE IF NOT EXISTS forest_trees (
    share_id       TEXT PRIMARY KEY,
    device_id      TEXT NOT NULL UNIQUE REFERENCES devices(id) ON DELETE CASCADE,
    receive_water  INTEGER NOT NULL DEFAULT 1 CHECK (receive_water IN (0, 1)),
    created_at     INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS forest_days (
    share_id    TEXT NOT NULL REFERENCES forest_trees(share_id) ON DELETE CASCADE,
    day_key     TEXT NOT NULL,
    mood        INTEGER NOT NULL CHECK (mood BETWEEN 0 AND 5),
    step_count  INTEGER NOT NULL DEFAULT 0,
    bright      INTEGER NOT NULL DEFAULT 0 CHECK (bright IN (0, 1)),
    PRIMARY KEY (share_id, day_key)
);

CREATE TABLE IF NOT EXISTS forest_steps (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    share_id     TEXT NOT NULL REFERENCES forest_trees(share_id) ON DELETE CASCADE,
    day_key      TEXT NOT NULL,
    action_id    INTEGER NOT NULL REFERENCES actions(id),
    mood_before  INTEGER NOT NULL CHECK (mood_before BETWEEN 1 AND 5),
    mood_after   INTEGER CHECK (mood_after BETWEEN 1 AND 5)
);
CREATE INDEX IF NOT EXISTS idx_forest_steps_action ON forest_steps (action_id);

CREATE TABLE IF NOT EXISTS water_log (
    giver_device_id  TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    share_id         TEXT NOT NULL REFERENCES forest_trees(share_id) ON DELETE CASCADE,
    day_key          TEXT NOT NULL,
    created_at       INTEGER NOT NULL,
    PRIMARY KEY (giver_device_id, share_id, day_key)
);
