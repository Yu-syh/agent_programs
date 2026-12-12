from __future__ import annotations

import os
import sqlite3
import uuid
from pathlib import Path

from .security import hash_password, utc_now


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = BASE_DIR / "data"
DATA_DIR = Path(os.getenv("DATA_DIR", str(DEFAULT_DATA_DIR)))
DB_PATH = Path(os.getenv("DATABASE_PATH", str(DATA_DIR / "education.db")))
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schools (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    code TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL,
    email TEXT,
    school_id TEXT REFERENCES schools(id),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    storage_quota_mb INTEGER NOT NULL DEFAULT 1024,
    compute_quota_hours REAL NOT NULL DEFAULT 20,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_roles (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (
        role IN (
            'platform_admin', 'school_admin', 'teacher',
            'competition_advisor', 'expert', 'student'
        )
    ),
    scope_type TEXT NOT NULL DEFAULT 'school',
    scope_id TEXT,
    verified INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, role, scope_id)
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY,
    actor_id TEXT REFERENCES users(id),
    action TEXT NOT NULL,
    target_type TEXT,
    target_id TEXT,
    detail TEXT,
    result TEXT NOT NULL DEFAULT 'success',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS courses (
    id TEXT PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    term TEXT NOT NULL,
    teacher_id TEXT NOT NULL REFERENCES users(id),
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('draft', 'active', 'archived')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS course_members (
    id TEXT PRIMARY KEY,
    course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    member_role TEXT NOT NULL DEFAULT 'student' CHECK (member_role IN ('teacher', 'student')),
    enrolled_at TEXT NOT NULL,
    UNIQUE(course_id, user_id)
);

CREATE TABLE IF NOT EXISTS course_chapters (
    id TEXT PRIMARY KEY,
    course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS course_materials (
    id TEXT PRIMARY KEY,
    course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('video', 'document', 'link')),
    file_name TEXT,
    stored_name TEXT,
    mime_type TEXT,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    external_url TEXT,
    position INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assignments (
    id TEXT PRIMARY KEY,
    course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    due_at TEXT,
    max_score REAL NOT NULL DEFAULT 100,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assignment_submissions (
    id TEXT PRIMARY KEY,
    assignment_id TEXT NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
    student_id TEXT NOT NULL REFERENCES users(id),
    content TEXT NOT NULL DEFAULT '',
    file_name TEXT,
    stored_name TEXT,
    status TEXT NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted', 'graded')),
    score REAL,
    feedback TEXT,
    submitted_at TEXT NOT NULL,
    graded_at TEXT,
    UNIQUE(assignment_id, student_id)
);

CREATE TABLE IF NOT EXISTS learning_progress (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    material_id TEXT NOT NULL REFERENCES course_materials(id) ON DELETE CASCADE,
    progress_percent INTEGER NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100),
    updated_at TEXT NOT NULL,
    PRIMARY KEY(user_id, material_id)
);

CREATE TABLE IF NOT EXISTS competitions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft' CHECK (
        status IN ('draft', 'registration', 'running', 'reviewing', 'published', 'ended')
    ),
    registration_start TEXT,
    registration_end TEXT,
    submission_start TEXT,
    submission_end TEXT,
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS competition_tracks (
    id TEXT PRIMARY KEY,
    competition_id TEXT NOT NULL REFERENCES competitions(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    stage TEXT NOT NULL DEFAULT 'preliminary' CHECK (stage IN ('preliminary', 'final')),
    submission_kind TEXT NOT NULL CHECK (submission_kind IN ('zip', 'questions')),
    min_members INTEGER NOT NULL DEFAULT 1,
    max_members INTEGER NOT NULL DEFAULT 5,
    description TEXT NOT NULL DEFAULT '',
    UNIQUE(competition_id, name)
);

CREATE TABLE IF NOT EXISTS teams (
    id TEXT PRIMARY KEY,
    competition_id TEXT NOT NULL REFERENCES competitions(id) ON DELETE CASCADE,
    track_id TEXT NOT NULL REFERENCES competition_tracks(id),
    school_id TEXT NOT NULL REFERENCES schools(id),
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending_school_review' CHECK (
        status IN ('pending_school_review', 'approved', 'rejected', 'withdrawn')
    ),
    created_by TEXT NOT NULL REFERENCES users(id),
    reviewed_by TEXT REFERENCES users(id),
    review_comment TEXT,
    created_at TEXT NOT NULL,
    reviewed_at TEXT,
    UNIQUE(competition_id, name)
);

CREATE TABLE IF NOT EXISTS team_members (
    id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('captain', 'member')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'pending')),
    joined_at TEXT NOT NULL,
    UNIQUE(team_id, user_id)
);

CREATE TABLE IF NOT EXISTS team_advisors (
    id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL CHECK (role IN ('first', 'second')),
    created_at TEXT NOT NULL,
    UNIQUE(team_id, user_id)
);

CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    track_id TEXT NOT NULL REFERENCES competition_tracks(id),
    submission_kind TEXT NOT NULL CHECK (submission_kind IN ('zip', 'questions')),
    content TEXT NOT NULL DEFAULT '',
    file_name TEXT,
    stored_name TEXT,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'submitted')),
    submitted_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    submitted_at TEXT,
    UNIQUE(team_id, track_id, submission_kind)
);

CREATE TABLE IF NOT EXISTS expert_assignments (
    id TEXT PRIMARY KEY,
    competition_id TEXT NOT NULL REFERENCES competitions(id) ON DELETE CASCADE,
    team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    expert_id TEXT NOT NULL REFERENCES users(id),
    assigned_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    UNIQUE(team_id, expert_id)
);

CREATE TABLE IF NOT EXISTS scores (
    id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    expert_id TEXT NOT NULL REFERENCES users(id),
    score REAL NOT NULL CHECK (score BETWEEN 0 AND 100),
    comment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(team_id, expert_id)
);

CREATE TABLE IF NOT EXISTS promotions (
    id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    from_track_id TEXT NOT NULL REFERENCES competition_tracks(id),
    to_track_id TEXT NOT NULL REFERENCES competition_tracks(id),
    promoted_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_courses_teacher ON courses(teacher_id);
CREATE INDEX IF NOT EXISTS idx_teams_competition ON teams(competition_id);
CREATE INDEX IF NOT EXISTS idx_teams_school ON teams(school_id);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);
"""


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _insert_role(
    connection: sqlite3.Connection,
    user_id: str,
    role: str,
    scope_id: str | None,
    verified: int = 1,
) -> None:
    connection.execute(
        """
        INSERT INTO user_roles (id, user_id, role, scope_type, scope_id, verified, created_at)
        VALUES (?, ?, ?, 'school', ?, ?, ?)
        """,
        (new_id("role"), user_id, role, scope_id, verified, utc_now()),
    )


def seed_database(connection: sqlite3.Connection) -> None:
    existing = connection.execute("SELECT COUNT(*) AS count FROM users").fetchone()["count"]
    if existing:
        return

    now = utc_now()
    school_id = new_id("school")
    connection.execute(
        "INSERT INTO schools (id, name, code, created_at) VALUES (?, ?, ?, ?)",
        (school_id, "知行大学", "ZXU", now),
    )

    password = hash_password("Demo@123456")
    users = [
        ("admin", "平台管理员", None, ["platform_admin"]),
        ("schooladmin", "林校审", school_id, ["school_admin"]),
        ("teacher", "陈老师", school_id, ["teacher", "competition_advisor"]),
        ("expert", "周专家", None, ["expert"]),
        ("student", "李同学", school_id, ["student"]),
    ]
    user_ids: dict[str, str] = {}
    for username, display_name, user_school, roles in users:
        user_id = new_id("user")
        user_ids[username] = user_id
        connection.execute(
            """
            INSERT INTO users (
                id, username, password_hash, display_name, school_id,
                status, storage_quota_mb, compute_quota_hours, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
            """,
            (
                user_id,
                username,
                password,
                display_name,
                user_school,
                2048 if "student" not in roles else 512,
                60 if "student" not in roles else 20,
                now,
                now,
            ),
        )
        for role in roles:
            _insert_role(connection, user_id, role, user_school)

    course_id = new_id("course")
    connection.execute(
        """
        INSERT INTO courses (id, code, title, term, teacher_id, description, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 'active', ?)
        """,
        (
            course_id,
            "AI-2026",
            "大模型应用开发",
            "2026 秋季",
            user_ids["teacher"],
            "从提示词设计到智能体应用，完成一个可运行的大模型项目。",
            now,
        ),
    )
    connection.execute(
        """
        INSERT INTO course_members (id, course_id, user_id, member_role, enrolled_at)
        VALUES (?, ?, ?, 'teacher', ?)
        """,
        (new_id("member"), course_id, user_ids["teacher"], now),
    )
    connection.execute(
        """
        INSERT INTO course_members (id, course_id, user_id, member_role, enrolled_at)
        VALUES (?, ?, ?, 'student', ?)
        """,
        (new_id("member"), course_id, user_ids["student"], now),
    )

    chapters = [
        ("认识大模型应用", "理解模型能力、边界与典型应用场景。"),
        ("提示词与工具调用", "掌握结构化提示词、函数调用和结果校验。"),
        ("综合项目实践", "完成需求分析、实现、测试和成果答辩。"),
    ]
    for position, (title, content) in enumerate(chapters):
        connection.execute(
            """
            INSERT INTO course_chapters (id, course_id, title, content, position, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (new_id("chapter"), course_id, title, content, position, now),
        )

    assignment_id = new_id("assignment")
    connection.execute(
        """
        INSERT INTO assignments (id, course_id, title, description, due_at, max_score, created_at)
        VALUES (?, ?, ?, ?, ?, 100, ?)
        """,
        (
            assignment_id,
            course_id,
            "第一阶段：应用方案设计",
            "提交一段 500 字以内的方案说明，包含用户、场景、输入输出和风险控制。",
            "2027-01-15T16:00:00+08:00",
            now,
        ),
    )

    competition_id = new_id("competition")
    connection.execute(
        """
        INSERT INTO competitions (
            id, title, description, status, registration_start, registration_end,
            submission_start, submission_end, created_by, created_at
        ) VALUES (?, ?, ?, 'registration', ?, ?, ?, ?, ?, ?)
        """,
        (
            competition_id,
            "2026 校园大模型创新挑战赛",
            "围绕真实校园场景，设计安全、可用、可解释的大模型应用。",
            "2026-11-01T00:00:00+08:00",
            "2026-12-31T23:59:59+08:00",
            "2026-12-01T00:00:00+08:00",
            "2027-02-20T23:59:59+08:00",
            user_ids["admin"],
            now,
        ),
    )
    track_ids: list[str] = []
    track_data = [
        ("创意应用软件", "preliminary", "zip", 1, 5, "提交完整软件应用 ZIP 包。"),
        ("算法分题挑战", "preliminary", "questions", 1, 3, "完成指定题目并提交答案。"),
        ("创新应用决赛", "final", "zip", 1, 5, "初赛晋级队伍参与最终演示。"),
    ]
    for name, stage, kind, minimum, maximum, description in track_data:
        track_id = new_id("track")
        track_ids.append(track_id)
        connection.execute(
            """
            INSERT INTO competition_tracks (
                id, competition_id, name, stage, submission_kind,
                min_members, max_members, description
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                track_id,
                competition_id,
                name,
                stage,
                kind,
                minimum,
                maximum,
                description,
            ),
        )

    connection.commit()


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as connection:
        connection.executescript(SCHEMA)
        seed_database(connection)


def audit(
    connection: sqlite3.Connection,
    actor_id: str | None,
    action: str,
    target_type: str | None = None,
    target_id: str | None = None,
    detail: str | None = None,
    result: str = "success",
) -> None:
    connection.execute(
        """
        INSERT INTO audit_logs (
            id, actor_id, action, target_type, target_id, detail, result, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            new_id("audit"),
            actor_id,
            action,
            target_type,
            target_id,
            detail,
            result,
            utc_now(),
        ),
    )
