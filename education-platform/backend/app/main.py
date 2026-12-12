from __future__ import annotations

import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from .database import (
    UPLOAD_DIR,
    audit,
    connect,
    init_db,
    new_id,
)
from .security import (
    hash_password,
    new_session_token,
    session_expiry,
    token_digest,
    utc_now,
    verify_password,
)


ROLE_LABELS = {
    "platform_admin": "平台管理员",
    "school_admin": "校管理员",
    "teacher": "教学教师",
    "competition_advisor": "竞赛指导老师",
    "expert": "竞赛专家",
    "student": "学生",
}
VALID_ROLES = set(ROLE_LABELS)
MAX_UPLOAD_BYTES = 300 * 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="智学云教学与竞赛平台 API",
    version="1.0.0",
    lifespan=lifespan,
)

allowed_origins = [
    item.strip()
    for item in os.getenv(
        "CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173"
    ).split(",")
    if item.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    connection = connect()
    try:
        yield connection
    finally:
        connection.close()


class LoginIn(BaseModel):
    username: str = Field(min_length=2, max_length=40)
    password: str = Field(min_length=6, max_length=128)


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=40)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=40)
    email: str | None = None
    school_id: str | None = None
    roles: list[str] = Field(min_length=1)
    storage_quota_mb: int = Field(default=1024, ge=0, le=1_000_000)
    compute_quota_hours: float = Field(default=20, ge=0, le=1_000_000)

    @field_validator("roles")
    @classmethod
    def validate_roles(cls, values: list[str]) -> list[str]:
        invalid = set(values) - VALID_ROLES
        if invalid:
            raise ValueError(f"不支持的角色：{', '.join(sorted(invalid))}")
        return list(dict.fromkeys(values))


class UserPatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=40)
    email: str | None = None
    school_id: str | None = None
    status: str | None = None
    roles: list[str] | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    storage_quota_mb: int | None = Field(default=None, ge=0, le=1_000_000)
    compute_quota_hours: float | None = Field(default=None, ge=0, le=1_000_000)


class ProfilePatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=40)
    email: str | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class SchoolIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    code: str = Field(min_length=2, max_length=30)


class CourseCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    title: str = Field(min_length=2, max_length=100)
    term: str = Field(min_length=2, max_length=40)
    description: str = Field(default="", max_length=2000)
    status: str = "active"


class CourseMemberIn(BaseModel):
    user_id: str


class ChapterIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    content: str = Field(default="", max_length=10000)
    position: int = Field(default=0, ge=0, le=10000)


class AssignmentIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=10000)
    due_at: str | None = None
    max_score: float = Field(default=100, gt=0, le=1000)


class GradeIn(BaseModel):
    score: float = Field(ge=0, le=1000)
    feedback: str = Field(default="", max_length=5000)


class CompetitionCreate(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=5000)
    status: str = "draft"
    registration_start: str | None = None
    registration_end: str | None = None
    submission_start: str | None = None
    submission_end: str | None = None


class CompetitionPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    status: str | None = None
    registration_start: str | None = None
    registration_end: str | None = None
    submission_start: str | None = None
    submission_end: str | None = None


class TrackIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    stage: str = "preliminary"
    submission_kind: str = "zip"
    min_members: int = Field(default=1, ge=1, le=20)
    max_members: int = Field(default=5, ge=1, le=20)
    description: str = Field(default="", max_length=3000)


class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    track_id: str
    school_id: str | None = None
    member_ids: list[str] = Field(default_factory=list)


class TeamMemberIn(BaseModel):
    user_id: str


class AdvisorIn(BaseModel):
    user_id: str
    role: str = "first"


class TeamReviewIn(BaseModel):
    status: str
    comment: str = Field(default="", max_length=2000)


class ExpertAssignmentIn(BaseModel):
    team_id: str
    expert_id: str


class ScoreIn(BaseModel):
    score: float = Field(ge=0, le=100)
    comment: str = Field(default="", max_length=5000)


class PromoteIn(BaseModel):
    to_track_id: str


class RankingRow(BaseModel):
    rank: int
    team_id: str
    team_name: str
    school_name: str
    track_name: str
    average_score: float | None
    score_count: int


def row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row else None


def public_submission(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    result.pop("stored_name", None)
    return result


def fetch_user_roles(connection: sqlite3.Connection, user_id: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT role, scope_type, scope_id, verified
        FROM user_roles
        WHERE user_id = ?
        ORDER BY role
        """,
        (user_id,),
    ).fetchall()
    return [
        {
            **dict(row),
            "label": ROLE_LABELS.get(row["role"], row["role"]),
            "verified": bool(row["verified"]),
        }
        for row in rows
    ]


def serialize_user(connection: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    user = dict(row)
    user.pop("password_hash", None)
    school = (
        connection.execute(
            "SELECT id, name, code FROM schools WHERE id = ?", (user["school_id"],)
        ).fetchone()
        if user["school_id"]
        else None
    )
    user["school"] = row_dict(school)
    user["roles"] = fetch_user_roles(connection, user["id"])
    return user


def get_user_by_id(connection: sqlite3.Connection, user_id: str) -> sqlite3.Row | None:
    return connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def require_auth(
    authorization: Annotated[str | None, Header()] = None,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "请先登录")
    token = authorization.removeprefix("Bearer ").strip()
    session = connection.execute(
        "SELECT * FROM sessions WHERE token_hash = ?", (token_digest(token),)
    ).fetchone()
    if not session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录会话无效")
    if session["expires_at"] <= utc_now():
        connection.execute(
            "DELETE FROM sessions WHERE token_hash = ?", (session["token_hash"],)
        )
        connection.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录已过期")
    row = get_user_by_id(connection, session["user_id"])
    if not row or row["status"] != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "账号已停用")
    connection.execute(
        "UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?",
        (utc_now(), session["token_hash"]),
    )
    connection.commit()
    return serialize_user(connection, row)


def has_role(user: dict[str, Any], *roles: str) -> bool:
    assigned = {item["role"] for item in user["roles"] if item["verified"]}
    return bool(assigned.intersection(roles))


def require_any_role(user: dict[str, Any], *roles: str) -> None:
    if not has_role(user, *roles):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "当前身份无权执行此操作")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "时间格式不正确")


def within_period(
    start: str | None, end: str | None, label: str, required: bool = True
) -> None:
    start_at, end_at = parse_iso(start), parse_iso(end)
    if required and (not start_at or not end_at):
        raise HTTPException(status.HTTP_409_CONFLICT, f"{label}时间尚未配置")
    now = datetime.now(timezone.utc)
    if start_at and now < start_at:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{label}尚未开始")
    if end_at and now > end_at:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{label}已经截止")


async def save_upload(upload: UploadFile, prefix: str) -> tuple[str, str, int, str]:
    original = Path(upload.filename or "upload.bin").name
    suffix = Path(original).suffix.lower()
    stored_name = f"{new_id(prefix)}{suffix}"
    target = UPLOAD_DIR / stored_name
    total = 0
    try:
        with target.open("wb") as output:
            while chunk := await upload.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "文件超过 300 MB 限制")
                output.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return original, stored_name, total, upload.content_type or "application/octet-stream"


def course_row(connection: sqlite3.Connection, course_id: str) -> sqlite3.Row:
    row = connection.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    if not row:
        raise HTTPException(404, "课程不存在")
    return row


def can_view_course(
    connection: sqlite3.Connection, user: dict[str, Any], course: sqlite3.Row
) -> bool:
    if has_role(user, "platform_admin") or course["teacher_id"] == user["id"]:
        return True
    member = connection.execute(
        "SELECT 1 FROM course_members WHERE course_id = ? AND user_id = ?",
        (course["id"], user["id"]),
    ).fetchone()
    return bool(member)


def can_manage_course(user: dict[str, Any], course: sqlite3.Row) -> bool:
    return has_role(user, "platform_admin") or course["teacher_id"] == user["id"]


def serialize_course(
    connection: sqlite3.Connection, row: sqlite3.Row, user: dict[str, Any]
) -> dict[str, Any]:
    course = dict(row)
    teacher = get_user_by_id(connection, row["teacher_id"])
    course["teacher"] = (
        {"id": teacher["id"], "display_name": teacher["display_name"]} if teacher else None
    )
    course["student_count"] = connection.execute(
        """
        SELECT COUNT(*) AS count FROM course_members
        WHERE course_id = ? AND member_role = 'student'
        """,
        (row["id"],),
    ).fetchone()["count"]
    course["material_count"] = connection.execute(
        "SELECT COUNT(*) AS count FROM course_materials WHERE course_id = ?", (row["id"],)
    ).fetchone()["count"]
    progress = connection.execute(
        """
        SELECT COALESCE(AVG(lp.progress_percent), 0) AS value
        FROM course_materials cm
        LEFT JOIN learning_progress lp
          ON lp.material_id = cm.id AND lp.user_id = ?
        WHERE cm.course_id = ?
        """,
        (user["id"], row["id"]),
    ).fetchone()["value"]
    course["progress"] = round(progress or 0)
    return course


def team_row(connection: sqlite3.Connection, team_id: str) -> sqlite3.Row:
    row = connection.execute(
        """
        SELECT t.*, tr.name AS track_name, tr.stage, tr.submission_kind,
               tr.min_members, tr.max_members, c.title AS competition_title
        FROM teams t
        JOIN competition_tracks tr ON tr.id = t.track_id
        JOIN competitions c ON c.id = t.competition_id
        WHERE t.id = ?
        """,
        (team_id,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "队伍不存在")
    return row


def team_membership(connection: sqlite3.Connection, team_id: str, user_id: str) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT * FROM team_members WHERE team_id = ? AND user_id = ?", (team_id, user_id)
    ).fetchone()


def team_advisor(connection: sqlite3.Connection, team_id: str, user_id: str) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT * FROM team_advisors WHERE team_id = ? AND user_id = ?", (team_id, user_id)
    ).fetchone()


def can_manage_team(
    connection: sqlite3.Connection, user: dict[str, Any], team: sqlite3.Row
) -> bool:
    if has_role(user, "platform_admin"):
        return True
    if has_role(user, "school_admin") and user["school_id"] == team["school_id"]:
        return True
    member = team_membership(connection, team["id"], user["id"])
    if member and member["status"] == "active" and member["role"] == "captain":
        return True
    return bool(team_advisor(connection, team["id"], user["id"]))


def serialize_team(connection: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    team = dict(row)
    members = connection.execute(
        """
        SELECT tm.role, tm.status, tm.joined_at, u.id, u.username, u.display_name
        FROM team_members tm JOIN users u ON u.id = tm.user_id
        WHERE tm.team_id = ?
        ORDER BY CASE tm.role WHEN 'captain' THEN 0 ELSE 1 END, tm.joined_at
        """,
        (row["id"],),
    ).fetchall()
    advisors = connection.execute(
        """
        SELECT ta.role, u.id, u.username, u.display_name
        FROM team_advisors ta JOIN users u ON u.id = ta.user_id
        WHERE ta.team_id = ? ORDER BY CASE ta.role WHEN 'first' THEN 0 ELSE 1 END
        """,
        (row["id"],),
    ).fetchall()
    submission = connection.execute(
        "SELECT * FROM submissions WHERE team_id = ?", (row["id"],)
    ).fetchone()
    school = connection.execute(
        "SELECT name FROM schools WHERE id = ?", (row["school_id"],)
    ).fetchone()
    team["members"] = [dict(item) for item in members]
    team["advisors"] = [dict(item) for item in advisors]
    team["school_name"] = school["name"] if school else ""
    team["submission"] = public_submission(submission) if submission else None
    score = connection.execute(
        "SELECT AVG(score) AS average, COUNT(*) AS count FROM scores WHERE team_id = ?",
        (row["id"],),
    ).fetchone()
    team["average_score"] = round(score["average"], 1) if score["average"] is not None else None
    team["score_count"] = score["count"]
    return team


def ensure_team_mutable(connection: sqlite3.Connection, team_id: str) -> None:
    submitted = connection.execute(
        "SELECT 1 FROM submissions WHERE team_id = ? AND status = 'submitted'", (team_id,)
    ).fetchone()
    if submitted:
        raise HTTPException(409, "作品已正式提交，队伍信息已冻结")


@app.get("/api/health")
def health() -> dict[str, Any]:
    with connect() as connection:
        connection.execute("SELECT 1").fetchone()
    return {"status": "ok", "time": utc_now(), "service": "education-platform"}


@app.post("/api/auth/login")
def login(payload: LoginIn, connection: sqlite3.Connection = Depends(get_db)):
    row = connection.execute(
        "SELECT * FROM users WHERE username = ?", (payload.username.strip(),)
    ).fetchone()
    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "账号或密码错误")
    if row["status"] != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "账号已停用，请联系管理员")
    token = new_session_token()
    now = utc_now()
    connection.execute(
        """
        INSERT INTO sessions (token_hash, user_id, expires_at, created_at, last_seen_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (token_digest(token), row["id"], session_expiry(), now, now),
    )
    audit(connection, row["id"], "auth.login", "user", row["id"])
    connection.commit()
    return {"token": token, "user": serialize_user(connection, row)}


@app.post("/api/auth/logout", status_code=204)
def logout(
    authorization: Annotated[str | None, Header()] = None,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    if authorization:
        connection.execute(
            "DELETE FROM sessions WHERE token_hash = ?",
            (token_digest(authorization.removeprefix("Bearer ").strip()),),
        )
        audit(connection, user["id"], "auth.logout", "user", user["id"])
        connection.commit()


@app.get("/api/auth/me")
def me(user: dict[str, Any] = Depends(require_auth)):
    return user


@app.patch("/api/auth/me")
def update_me(
    payload: ProfilePatch,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    updates: list[str] = []
    values: list[Any] = []
    if payload.display_name is not None:
        updates.append("display_name = ?")
        values.append(payload.display_name)
    if payload.email is not None:
        updates.append("email = ?")
        values.append(payload.email)
    if payload.password is not None:
        updates.append("password_hash = ?")
        values.append(hash_password(payload.password))
    if updates:
        updates.append("updated_at = ?")
        values.extend([utc_now(), user["id"]])
        connection.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", values)
        audit(connection, user["id"], "profile.update", "user", user["id"])
        connection.commit()
    row = get_user_by_id(connection, user["id"])
    return serialize_user(connection, row)


@app.get("/api/schools")
def list_schools(
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    return [dict(row) for row in connection.execute("SELECT * FROM schools ORDER BY name")]


@app.post("/api/schools", status_code=201)
def create_school(
    payload: SchoolIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin")
    school_id = new_id("school")
    try:
        connection.execute(
            "INSERT INTO schools (id, name, code, created_at) VALUES (?, ?, ?, ?)",
            (school_id, payload.name.strip(), payload.code.strip().upper(), utc_now()),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "学校名称或编码已存在")
    audit(connection, user["id"], "school.create", "school", school_id)
    connection.commit()
    return dict(connection.execute("SELECT * FROM schools WHERE id = ?", (school_id,)).fetchone())


@app.get("/api/users")
def list_users(
    q: str = Query(default="", max_length=80),
    role: str = Query(default=""),
    account_status: str = Query(default="", alias="status"),
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin", "school_admin")
    conditions = ["1 = 1"]
    values: list[Any] = []
    if q:
        conditions.append("(u.username LIKE ? OR u.display_name LIKE ? OR u.email LIKE ?)")
        token = f"%{q}%"
        values.extend([token, token, token])
    if account_status:
        conditions.append("u.status = ?")
        values.append(account_status)
    if role:
        if role not in VALID_ROLES:
            raise HTTPException(422, "角色参数不正确")
        conditions.append(
            "EXISTS (SELECT 1 FROM user_roles ur WHERE ur.user_id = u.id AND ur.role = ?)"
        )
        values.append(role)
    if not has_role(user, "platform_admin"):
        if not user["school_id"]:
            return []
        conditions.append("u.school_id = ?")
        values.append(user["school_id"])
    rows = connection.execute(
        f"SELECT u.* FROM users u WHERE {' AND '.join(conditions)} ORDER BY u.created_at DESC",
        values,
    ).fetchall()
    return [serialize_user(connection, row) for row in rows]


@app.get("/api/students")
def list_student_candidates(
    q: str = Query(default="", max_length=80),
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(
        user, "platform_admin", "school_admin", "teacher", "competition_advisor"
    )
    conditions = [
        "u.status = 'active'",
        """
        EXISTS (
            SELECT 1 FROM user_roles ur
            WHERE ur.user_id = u.id AND ur.role = 'student' AND ur.verified = 1
        )
        """,
    ]
    values: list[Any] = []
    if q:
        conditions.append("(u.username LIKE ? OR u.display_name LIKE ?)")
        values.extend([f"%{q}%", f"%{q}%"])
    if not has_role(user, "platform_admin"):
        conditions.append("u.school_id = ?")
        values.append(user["school_id"])
    rows = connection.execute(
        f"SELECT u.* FROM users u WHERE {' AND '.join(conditions)} ORDER BY u.display_name",
        values,
    ).fetchall()
    return [serialize_user(connection, row) for row in rows]


@app.get("/api/experts")
def list_expert_candidates(
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin")
    rows = connection.execute(
        """
        SELECT u.* FROM users u
        WHERE u.status = 'active' AND EXISTS (
            SELECT 1 FROM user_roles ur
            WHERE ur.user_id = u.id AND ur.role = 'expert' AND ur.verified = 1
        )
        ORDER BY u.display_name
        """
    ).fetchall()
    return [serialize_user(connection, row) for row in rows]


@app.get("/api/advisors")
def list_advisor_candidates(
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin", "school_admin")
    conditions = [
        "u.status = 'active'",
        """
        EXISTS (
            SELECT 1 FROM user_roles ur
            WHERE ur.user_id = u.id AND ur.role = 'competition_advisor' AND ur.verified = 1
        )
        """,
    ]
    values: list[Any] = []
    if not has_role(user, "platform_admin"):
        conditions.append("u.school_id = ?")
        values.append(user["school_id"])
    rows = connection.execute(
        f"SELECT u.* FROM users u WHERE {' AND '.join(conditions)} ORDER BY u.display_name",
        values,
    ).fetchall()
    return [serialize_user(connection, row) for row in rows]


@app.post("/api/users", status_code=201)
def create_user(
    payload: UserCreate,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin")
    if payload.school_id:
        school = connection.execute(
            "SELECT 1 FROM schools WHERE id = ?", (payload.school_id,)
        ).fetchone()
        if not school:
            raise HTTPException(422, "学校不存在")
    user_id = new_id("user")
    now = utc_now()
    try:
        connection.execute(
            """
            INSERT INTO users (
                id, username, password_hash, display_name, email, school_id,
                status, storage_quota_mb, compute_quota_hours, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
            """,
            (
                user_id,
                payload.username.strip(),
                hash_password(payload.password),
                payload.display_name.strip(),
                payload.email,
                payload.school_id,
                payload.storage_quota_mb,
                payload.compute_quota_hours,
                now,
                now,
            ),
        )
        for role in payload.roles:
            connection.execute(
                """
                INSERT INTO user_roles (
                    id, user_id, role, scope_type, scope_id, verified, created_at
                ) VALUES (?, ?, ?, 'school', ?, 1, ?)
                """,
                (new_id("role"), user_id, role, payload.school_id, now),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "登录账号已存在")
    audit(connection, user["id"], "user.create", "user", user_id, payload.username)
    connection.commit()
    return serialize_user(connection, get_user_by_id(connection, user_id))


@app.patch("/api/users/{user_id}")
def update_user(
    user_id: str,
    payload: UserPatch,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin")
    target = get_user_by_id(connection, user_id)
    if not target:
        raise HTTPException(404, "用户不存在")
    updates: list[str] = []
    values: list[Any] = []
    for column, value in (
        ("display_name", payload.display_name),
        ("email", payload.email),
        ("school_id", payload.school_id),
        ("status", payload.status),
        ("storage_quota_mb", payload.storage_quota_mb),
        ("compute_quota_hours", payload.compute_quota_hours),
    ):
        if value is not None:
            updates.append(f"{column} = ?")
            values.append(value)
    if payload.status is not None and payload.status not in {"active", "disabled"}:
        raise HTTPException(422, "账号状态不正确")
    if payload.password:
        updates.append("password_hash = ?")
        values.append(hash_password(payload.password))
    if updates:
        updates.append("updated_at = ?")
        values.extend([utc_now(), user_id])
        connection.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", values)
    if payload.roles is not None:
        invalid = set(payload.roles) - VALID_ROLES
        if invalid:
            raise HTTPException(422, "角色值不正确")
        school_id = payload.school_id if payload.school_id is not None else target["school_id"]
        connection.execute("DELETE FROM user_roles WHERE user_id = ?", (user_id,))
        for role in dict.fromkeys(payload.roles):
            connection.execute(
                """
                INSERT INTO user_roles (
                    id, user_id, role, scope_type, scope_id, verified, created_at
                ) VALUES (?, ?, ?, 'school', ?, 1, ?)
                """,
                (new_id("role"), user_id, role, school_id, utc_now()),
            )
    audit(connection, user["id"], "user.update", "user", user_id)
    connection.commit()
    return serialize_user(connection, get_user_by_id(connection, user_id))


@app.get("/api/admin/dashboard")
def admin_dashboard(
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin")
    user_count = connection.execute("SELECT COUNT(*) AS value FROM users").fetchone()["value"]
    active_user_count = connection.execute(
        "SELECT COUNT(*) AS value FROM users WHERE status = 'active'"
    ).fetchone()["value"]
    online_count = connection.execute(
        "SELECT COUNT(DISTINCT user_id) AS value FROM sessions WHERE expires_at > ?",
        (utc_now(),),
    ).fetchone()["value"]
    role_counts = {
        row["role"]: row["count"]
        for row in connection.execute(
            "SELECT role, COUNT(*) AS count FROM user_roles GROUP BY role"
        )
    }
    pending_teams = connection.execute(
        "SELECT COUNT(*) AS value FROM teams WHERE status = 'pending_school_review'"
    ).fetchone()["value"]
    course_count = connection.execute("SELECT COUNT(*) AS value FROM courses").fetchone()["value"]
    competition_count = connection.execute(
        "SELECT COUNT(*) AS value FROM competitions"
    ).fetchone()["value"]
    media_rows = connection.execute(
        "SELECT COALESCE(SUM(size_bytes), 0) AS media FROM course_materials"
    ).fetchone()["media"] + connection.execute(
        "SELECT COALESCE(SUM(size_bytes), 0) AS works FROM submissions"
    ).fetchone()["works"]
    total_quota = connection.execute(
        "SELECT COALESCE(SUM(storage_quota_mb), 0) AS value FROM users"
    ).fetchone()["value"]
    logs = connection.execute(
        """
        SELECT al.*, u.display_name AS actor_name
        FROM audit_logs al LEFT JOIN users u ON u.id = al.actor_id
        ORDER BY al.created_at DESC LIMIT 8
        """
    ).fetchall()
    return {
        "users": {"total": user_count, "active": active_user_count, "online": online_count},
        "roles": role_counts,
        "courses": course_count,
        "competitions": competition_count,
        "pending_teams": pending_teams,
        "storage": {
            "used_mb": round(media_rows / 1024 / 1024, 2),
            "quota_mb": total_quota,
        },
        "services": [
            {"name": "API 服务", "status": "healthy", "detail": "请求处理正常"},
            {"name": "SQLite 数据库", "status": "healthy", "detail": "连接与 WAL 正常"},
            {"name": "本地媒体存储", "status": "healthy", "detail": f"已用 {round(media_rows / 1024 / 1024, 2)} MB"},
        ],
        "audit_logs": [dict(row) for row in logs],
    }


@app.get("/api/admin/audit")
def list_audit(
    limit: int = Query(default=50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin")
    rows = connection.execute(
        """
        SELECT al.*, u.display_name AS actor_name
        FROM audit_logs al LEFT JOIN users u ON u.id = al.actor_id
        ORDER BY al.created_at DESC LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/courses")
def list_courses(
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    if has_role(user, "platform_admin"):
        rows = connection.execute("SELECT * FROM courses ORDER BY created_at DESC").fetchall()
    elif has_role(user, "teacher"):
        rows = connection.execute(
            """
            SELECT DISTINCT c.* FROM courses c
            LEFT JOIN course_members cm ON cm.course_id = c.id
            WHERE c.teacher_id = ? OR cm.user_id = ?
            ORDER BY c.created_at DESC
            """,
            (user["id"], user["id"]),
        ).fetchall()
    else:
        rows = connection.execute(
            """
            SELECT c.* FROM courses c
            JOIN course_members cm ON cm.course_id = c.id
            WHERE cm.user_id = ?
            ORDER BY c.created_at DESC
            """,
            (user["id"],),
        ).fetchall()
    return [serialize_course(connection, row, user) for row in rows]


@app.post("/api/courses", status_code=201)
def create_course(
    payload: CourseCreate,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "teacher", "platform_admin")
    if payload.status not in {"draft", "active", "archived"}:
        raise HTTPException(422, "课程状态不正确")
    course_id = new_id("course")
    teacher_id = user["id"]
    if has_role(user, "platform_admin") and not has_role(user, "teacher"):
        raise HTTPException(422, "平台管理员创建课程时需指定授课教师")
    try:
        connection.execute(
            """
            INSERT INTO courses (
                id, code, title, term, teacher_id, description, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                course_id,
                payload.code.strip().upper(),
                payload.title.strip(),
                payload.term.strip(),
                teacher_id,
                payload.description,
                payload.status,
                utc_now(),
            ),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "课程编码已存在")
    connection.execute(
        """
        INSERT INTO course_members (id, course_id, user_id, member_role, enrolled_at)
        VALUES (?, ?, ?, 'teacher', ?)
        """,
        (new_id("member"), course_id, teacher_id, utc_now()),
    )
    audit(connection, user["id"], "course.create", "course", course_id, payload.title)
    connection.commit()
    row = course_row(connection, course_id)
    return serialize_course(connection, row, user)


@app.get("/api/courses/{course_id}")
def get_course(
    course_id: str,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    row = course_row(connection, course_id)
    if not can_view_course(connection, user, row):
        raise HTTPException(403, "无权查看该课程")
    result = serialize_course(connection, row, user)
    result["can_manage"] = can_manage_course(user, row)
    result["chapters"] = [
        dict(item)
        for item in connection.execute(
            "SELECT * FROM course_chapters WHERE course_id = ? ORDER BY position, created_at",
            (course_id,),
        )
    ]
    result["materials"] = [
        {
            **dict(item),
            "progress_percent": (
                connection.execute(
                    """
                    SELECT progress_percent FROM learning_progress
                    WHERE user_id = ? AND material_id = ?
                    """,
                    (user["id"], item["id"]),
                ).fetchone() or {"progress_percent": 0}
            )["progress_percent"],
        }
        for item in connection.execute(
            """
            SELECT id, course_id, title, kind, file_name, mime_type, size_bytes,
                   external_url, position, created_at
            FROM course_materials WHERE course_id = ? ORDER BY position, created_at
            """,
            (course_id,),
        )
    ]
    assignments = []
    for item in connection.execute(
        "SELECT * FROM assignments WHERE course_id = ? ORDER BY due_at, created_at",
        (course_id,),
    ):
        assignment = dict(item)
        submission = connection.execute(
            """
            SELECT * FROM assignment_submissions
            WHERE assignment_id = ? AND student_id = ?
            """,
            (item["id"], user["id"]),
        ).fetchone()
        assignment["my_submission"] = public_submission(submission) if submission else None
        if result["can_manage"]:
            assignment["submissions"] = [
                public_submission(row)
                for row in connection.execute(
                    """
                    SELECT s.*, u.display_name AS student_name
                    FROM assignment_submissions s JOIN users u ON u.id = s.student_id
                    WHERE s.assignment_id = ? ORDER BY s.submitted_at DESC
                    """,
                    (item["id"],),
                )
            ]
        assignments.append(assignment)
    result["assignments"] = assignments
    result["members"] = [
        dict(item)
        for item in connection.execute(
            """
            SELECT u.id, u.username, u.display_name, u.email, cm.member_role
            FROM course_members cm JOIN users u ON u.id = cm.user_id
            WHERE cm.course_id = ? ORDER BY cm.member_role DESC, u.display_name
            """,
            (course_id,),
        )
    ]
    return result


@app.post("/api/courses/{course_id}/members", status_code=201)
def add_course_member(
    course_id: str,
    payload: CourseMemberIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    course = course_row(connection, course_id)
    if not can_manage_course(user, course):
        raise HTTPException(403, "无权管理课程成员")
    target = get_user_by_id(connection, payload.user_id)
    if not target or not has_role(serialize_user(connection, target), "student"):
        raise HTTPException(422, "该账号不是学生")
    try:
        connection.execute(
            """
            INSERT INTO course_members (id, course_id, user_id, member_role, enrolled_at)
            VALUES (?, ?, ?, 'student', ?)
            """,
            (new_id("member"), course_id, payload.user_id, utc_now()),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "该学生已在课程中")
    audit(connection, user["id"], "course.member.add", "course", course_id, payload.user_id)
    connection.commit()
    return {"message": "学生已加入课程"}


@app.post("/api/courses/{course_id}/chapters", status_code=201)
def create_chapter(
    course_id: str,
    payload: ChapterIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    course = course_row(connection, course_id)
    if not can_manage_course(user, course):
        raise HTTPException(403, "无权管理课程")
    chapter_id = new_id("chapter")
    connection.execute(
        """
        INSERT INTO course_chapters (id, course_id, title, content, position, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (chapter_id, course_id, payload.title, payload.content, payload.position, utc_now()),
    )
    audit(connection, user["id"], "course.chapter.create", "course", course_id, payload.title)
    connection.commit()
    return dict(
        connection.execute("SELECT * FROM course_chapters WHERE id = ?", (chapter_id,)).fetchone()
    )


@app.post("/api/courses/{course_id}/materials", status_code=201)
async def upload_material(
    course_id: str,
    title: Annotated[str, Form(min_length=1, max_length=120)],
    kind: Annotated[str, Form()],
    external_url: Annotated[str | None, Form()] = None,
    position: Annotated[int, Form()] = 0,
    file: UploadFile | None = File(default=None),
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    course = course_row(connection, course_id)
    if not can_manage_course(user, course):
        raise HTTPException(403, "无权管理课程")
    if kind not in {"video", "document", "link"}:
        raise HTTPException(422, "资料类型不正确")
    file_name = stored_name = mime_type = None
    size = 0
    if kind == "link":
        if not external_url:
            raise HTTPException(422, "链接资料必须填写地址")
    else:
        if not file:
            raise HTTPException(422, "请选择要上传的文件")
        file_name, stored_name, size, mime_type = await save_upload(file, "material")
    material_id = new_id("material")
    connection.execute(
        """
        INSERT INTO course_materials (
            id, course_id, title, kind, file_name, stored_name, mime_type,
            size_bytes, external_url, position, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            material_id,
            course_id,
            title,
            kind,
            file_name,
            stored_name,
            mime_type,
            size,
            external_url,
            position,
            utc_now(),
        ),
    )
    audit(connection, user["id"], "course.material.upload", "course", course_id, title)
    connection.commit()
    return dict(
        connection.execute(
            "SELECT * FROM course_materials WHERE id = ?", (material_id,)
        ).fetchone()
    )


@app.get("/api/materials/{material_id}/stream")
def stream_material(
    material_id: str,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    material = connection.execute(
        "SELECT * FROM course_materials WHERE id = ?", (material_id,)
    ).fetchone()
    if not material:
        raise HTTPException(404, "资料不存在")
    course = course_row(connection, material["course_id"])
    if not can_view_course(connection, user, course):
        raise HTTPException(403, "无权读取该资料")
    if not material["stored_name"]:
        raise HTTPException(404, "该资料没有本地文件")
    path = UPLOAD_DIR / material["stored_name"]
    if not path.exists():
        raise HTTPException(404, "资料文件丢失")
    return FileResponse(
        path,
        media_type=material["mime_type"] or "application/octet-stream",
        filename=material["file_name"],
    )


@app.put("/api/materials/{material_id}/progress")
def update_progress(
    material_id: str,
    percent: Annotated[int, Query(ge=0, le=100)],
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    material = connection.execute(
        "SELECT * FROM course_materials WHERE id = ?", (material_id,)
    ).fetchone()
    if not material:
        raise HTTPException(404, "资料不存在")
    course = course_row(connection, material["course_id"])
    if not can_view_course(connection, user, course):
        raise HTTPException(403, "无权更新该课程进度")
    connection.execute(
        """
        INSERT INTO learning_progress (user_id, material_id, progress_percent, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id, material_id) DO UPDATE SET
          progress_percent = excluded.progress_percent,
          updated_at = excluded.updated_at
        """,
        (user["id"], material_id, percent, utc_now()),
    )
    connection.commit()
    return {"message": "学习进度已更新"}


@app.post("/api/courses/{course_id}/assignments", status_code=201)
def create_assignment(
    course_id: str,
    payload: AssignmentIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    course = course_row(connection, course_id)
    if not can_manage_course(user, course):
        raise HTTPException(403, "无权管理课程")
    if payload.due_at:
        parse_iso(payload.due_at)
    assignment_id = new_id("assignment")
    connection.execute(
        """
        INSERT INTO assignments (
            id, course_id, title, description, due_at, max_score, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            assignment_id,
            course_id,
            payload.title,
            payload.description,
            payload.due_at,
            payload.max_score,
            utc_now(),
        ),
    )
    audit(connection, user["id"], "assignment.create", "course", course_id, payload.title)
    connection.commit()
    return dict(
        connection.execute("SELECT * FROM assignments WHERE id = ?", (assignment_id,)).fetchone()
    )


@app.post("/api/assignments/{assignment_id}/submissions", status_code=201)
async def submit_assignment(
    assignment_id: str,
    content: Annotated[str, Form()] = "",
    file: UploadFile | None = File(default=None),
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    assignment = connection.execute(
        "SELECT * FROM assignments WHERE id = ?", (assignment_id,)
    ).fetchone()
    if not assignment:
        raise HTTPException(404, "任务不存在")
    course = course_row(connection, assignment["course_id"])
    member = connection.execute(
        """
        SELECT 1 FROM course_members
        WHERE course_id = ? AND user_id = ? AND member_role = 'student'
        """,
        (course["id"], user["id"]),
    ).fetchone()
    if not member:
        raise HTTPException(403, "仅课程学生可提交任务")
    due_at = parse_iso(assignment["due_at"])
    if due_at and datetime.now(timezone.utc) > due_at:
        raise HTTPException(409, "任务已截止")
    previous = connection.execute(
        """
        SELECT * FROM assignment_submissions
        WHERE assignment_id = ? AND student_id = ?
        """,
        (assignment_id, user["id"]),
    ).fetchone()
    if previous and previous["status"] == "graded":
        raise HTTPException(409, "已批阅的提交不可修改")
    file_name = stored_name = None
    if file and file.filename:
        file_name, stored_name, _, _ = await save_upload(file, "assignment")
    submission_id = new_id("submission")
    if previous:
        submission_id = previous["id"]
        connection.execute(
            """
            UPDATE assignment_submissions
            SET content = ?, file_name = COALESCE(?, file_name),
                stored_name = COALESCE(?, stored_name), status = 'submitted',
                submitted_at = ?
            WHERE id = ?
            """,
            (content, file_name, stored_name, utc_now(), submission_id),
        )
    else:
        connection.execute(
            """
            INSERT INTO assignment_submissions (
                id, assignment_id, student_id, content, file_name,
                stored_name, status, submitted_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'submitted', ?)
            """,
            (
                submission_id,
                assignment_id,
                user["id"],
                content,
                file_name,
                stored_name,
                utc_now(),
            ),
        )
    audit(connection, user["id"], "assignment.submit", "assignment", assignment_id)
    connection.commit()
    return public_submission(
        connection.execute(
            "SELECT * FROM assignment_submissions WHERE id = ?", (submission_id,)
        ).fetchone()
    )


@app.put("/api/assignment-submissions/{submission_id}/grade")
def grade_assignment(
    submission_id: str,
    payload: GradeIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    submission = connection.execute(
        "SELECT * FROM assignment_submissions WHERE id = ?", (submission_id,)
    ).fetchone()
    if not submission:
        raise HTTPException(404, "提交记录不存在")
    assignment = connection.execute(
        "SELECT * FROM assignments WHERE id = ?", (submission["assignment_id"],)
    ).fetchone()
    course = course_row(connection, assignment["course_id"])
    if not can_manage_course(user, course):
        raise HTTPException(403, "无权批阅该课程")
    if payload.score > assignment["max_score"]:
        raise HTTPException(422, f"分数不能超过 {assignment['max_score']}")
    connection.execute(
        """
        UPDATE assignment_submissions
        SET score = ?, feedback = ?, status = 'graded', graded_at = ?
        WHERE id = ?
        """,
        (payload.score, payload.feedback, utc_now(), submission_id),
    )
    audit(connection, user["id"], "assignment.grade", "submission", submission_id)
    connection.commit()
    return public_submission(
        connection.execute(
            "SELECT * FROM assignment_submissions WHERE id = ?", (submission_id,)
        ).fetchone()
    )


@app.get("/api/assignment-submissions/{submission_id}/file")
def download_assignment_file(
    submission_id: str,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    submission = connection.execute(
        "SELECT * FROM assignment_submissions WHERE id = ?", (submission_id,)
    ).fetchone()
    if not submission or not submission["stored_name"]:
        raise HTTPException(404, "提交附件不存在")
    assignment = connection.execute(
        "SELECT * FROM assignments WHERE id = ?", (submission["assignment_id"],)
    ).fetchone()
    course = course_row(connection, assignment["course_id"])
    if submission["student_id"] != user["id"] and not can_manage_course(user, course):
        raise HTTPException(403, "无权读取该任务附件")
    path = UPLOAD_DIR / submission["stored_name"]
    if not path.exists():
        raise HTTPException(404, "任务附件文件丢失")
    return FileResponse(path, filename=submission["file_name"])


@app.get("/api/competitions")
def list_competitions(
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    if has_role(user, "platform_admin"):
        rows = connection.execute(
            "SELECT * FROM competitions ORDER BY created_at DESC"
        ).fetchall()
    else:
        rows = connection.execute(
            """
            SELECT * FROM competitions
            WHERE status != 'draft'
            ORDER BY created_at DESC
            """
        ).fetchall()
    results = []
    for row in rows:
        item = dict(row)
        item["tracks"] = [
            dict(track)
            for track in connection.execute(
                "SELECT * FROM competition_tracks WHERE competition_id = ?",
                (row["id"],),
            )
        ]
        item["team_count"] = connection.execute(
            "SELECT COUNT(*) AS value FROM teams WHERE competition_id = ?", (row["id"],)
        ).fetchone()["value"]
        result = connection.execute(
            "SELECT COUNT(*) AS value FROM teams WHERE competition_id = ? AND status = 'approved'",
            (row["id"],),
        ).fetchone()["value"]
        item["approved_team_count"] = result
        results.append(item)
    return results


@app.post("/api/competitions", status_code=201)
def create_competition(
    payload: CompetitionCreate,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin")
    statuses = {"draft", "registration", "running", "reviewing", "published", "ended"}
    if payload.status not in statuses:
        raise HTTPException(422, "赛事状态不正确")
    for value in (
        payload.registration_start,
        payload.registration_end,
        payload.submission_start,
        payload.submission_end,
    ):
        parse_iso(value)
    competition_id = new_id("competition")
    connection.execute(
        """
        INSERT INTO competitions (
            id, title, description, status, registration_start, registration_end,
            submission_start, submission_end, created_by, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            competition_id,
            payload.title,
            payload.description,
            payload.status,
            payload.registration_start,
            payload.registration_end,
            payload.submission_start,
            payload.submission_end,
            user["id"],
            utc_now(),
        ),
    )
    audit(connection, user["id"], "competition.create", "competition", competition_id)
    connection.commit()
    return dict(
        connection.execute(
            "SELECT * FROM competitions WHERE id = ?", (competition_id,)
        ).fetchone()
    )


@app.patch("/api/competitions/{competition_id}")
def update_competition(
    competition_id: str,
    payload: CompetitionPatch,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin")
    existing = connection.execute(
        "SELECT * FROM competitions WHERE id = ?", (competition_id,)
    ).fetchone()
    if not existing:
        raise HTTPException(404, "赛事不存在")
    updates: list[str] = []
    values: list[Any] = []
    for field in (
        "title",
        "description",
        "status",
        "registration_start",
        "registration_end",
        "submission_start",
        "submission_end",
    ):
        value = getattr(payload, field)
        if value is not None:
            updates.append(f"{field} = ?")
            values.append(value)
    if payload.status and payload.status not in {
        "draft",
        "registration",
        "running",
        "reviewing",
        "published",
        "ended",
    }:
        raise HTTPException(422, "赛事状态不正确")
    if updates:
        values.append(competition_id)
        connection.execute(
            f"UPDATE competitions SET {', '.join(updates)} WHERE id = ?", values
        )
        audit(connection, user["id"], "competition.update", "competition", competition_id)
        connection.commit()
    return dict(
        connection.execute(
            "SELECT * FROM competitions WHERE id = ?", (competition_id,)
        ).fetchone()
    )


@app.post("/api/competitions/{competition_id}/tracks", status_code=201)
def create_track(
    competition_id: str,
    payload: TrackIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin")
    competition = connection.execute(
        "SELECT 1 FROM competitions WHERE id = ?", (competition_id,)
    ).fetchone()
    if not competition:
        raise HTTPException(404, "赛事不存在")
    if competition["status"] == "draft" and not has_role(user, "platform_admin"):
        raise HTTPException(403, "赛事尚未公开")
    if payload.stage not in {"preliminary", "final"}:
        raise HTTPException(422, "赛段不正确")
    if payload.submission_kind not in {"zip", "questions"}:
        raise HTTPException(422, "提交类型不正确")
    if payload.min_members > payload.max_members:
        raise HTTPException(422, "最少人数不能大于最多人数")
    track_id = new_id("track")
    try:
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
                payload.name,
                payload.stage,
                payload.submission_kind,
                payload.min_members,
                payload.max_members,
                payload.description,
            ),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "该赛事已存在同名赛道")
    audit(connection, user["id"], "track.create", "competition", competition_id, payload.name)
    connection.commit()
    return dict(
        connection.execute(
            "SELECT * FROM competition_tracks WHERE id = ?", (track_id,)
        ).fetchone()
    )


@app.get("/api/competitions/{competition_id}")
def get_competition(
    competition_id: str,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    competition = connection.execute(
        "SELECT * FROM competitions WHERE id = ?", (competition_id,)
    ).fetchone()
    if not competition:
        raise HTTPException(404, "赛事不存在")
    result = dict(competition)
    result["tracks"] = [
        dict(row)
        for row in connection.execute(
            "SELECT * FROM competition_tracks WHERE competition_id = ?", (competition_id,)
        )
    ]
    if has_role(user, "platform_admin"):
        team_rows = connection.execute(
            "SELECT * FROM teams WHERE competition_id = ? ORDER BY created_at DESC",
            (competition_id,),
        ).fetchall()
    elif has_role(user, "school_admin"):
        team_rows = connection.execute(
            """
            SELECT * FROM teams
            WHERE competition_id = ? AND school_id = ?
            ORDER BY created_at DESC
            """,
            (competition_id, user["school_id"]),
        ).fetchall()
    elif has_role(user, "expert"):
        team_rows = connection.execute(
            """
            SELECT DISTINCT t.* FROM teams t
            JOIN expert_assignments ea ON ea.team_id = t.id
            WHERE t.competition_id = ? AND ea.expert_id = ?
            ORDER BY t.created_at DESC
            """,
            (competition_id, user["id"]),
        ).fetchall()
    else:
        team_rows = connection.execute(
            """
            SELECT DISTINCT t.* FROM teams t
            LEFT JOIN team_members tm ON tm.team_id = t.id
            LEFT JOIN team_advisors ta ON ta.team_id = t.id
            WHERE t.competition_id = ? AND (tm.user_id = ? OR ta.user_id = ?)
            ORDER BY t.created_at DESC
            """,
            (competition_id, user["id"], user["id"]),
        ).fetchall()
    result["teams"] = [
        serialize_team(connection, row) for row in team_rows
    ]
    result["my_team_ids"] = [
        row["team_id"]
        for row in connection.execute(
            """
            SELECT team_id FROM team_members WHERE user_id = ?
            UNION SELECT team_id FROM team_advisors WHERE user_id = ?
            """,
            (user["id"], user["id"]),
        )
    ]
    result["can_manage"] = has_role(user, "platform_admin")
    return result


@app.get("/api/competitions/{competition_id}/results")
def competition_results(
    competition_id: str,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
) -> dict[str, Any]:
    competition = connection.execute(
        "SELECT * FROM competitions WHERE id = ?", (competition_id,)
    ).fetchone()
    if not competition:
        raise HTTPException(404, "赛事不存在")
    if competition["status"] != "published" and not has_role(user, "platform_admin"):
        raise HTTPException(403, "赛事成绩尚未发布")
    rows = connection.execute(
        """
        SELECT t.id AS team_id, t.name AS team_name, s.name AS school_name,
               tr.name AS track_name, AVG(sc.score) AS average_score,
               COUNT(sc.id) AS score_count
        FROM teams t
        JOIN schools s ON s.id = t.school_id
        JOIN competition_tracks tr ON tr.id = t.track_id
        LEFT JOIN scores sc ON sc.team_id = t.id
        WHERE t.competition_id = ? AND t.status = 'approved'
        GROUP BY t.id, t.name, s.name, tr.name
        ORDER BY average_score DESC, t.created_at
        """,
        (competition_id,),
    ).fetchall()
    rankings: list[RankingRow] = []
    for index, row in enumerate(rows, start=1):
        rankings.append(
            RankingRow(
                rank=index,
                team_id=row["team_id"],
                team_name=row["team_name"],
                school_name=row["school_name"],
                track_name=row["track_name"],
                average_score=(
                    round(row["average_score"], 1)
                    if row["average_score"] is not None
                    else None
                ),
                score_count=row["score_count"],
            )
        )
    return {
        "competition_id": competition_id,
        "published": competition["status"] == "published",
        "rankings": [item.model_dump() for item in rankings],
    }


@app.post("/api/competitions/{competition_id}/teams", status_code=201)
def create_team(
    competition_id: str,
    payload: TeamCreate,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "student", "competition_advisor", "school_admin", "platform_admin")
    competition = connection.execute(
        "SELECT * FROM competitions WHERE id = ?", (competition_id,)
    ).fetchone()
    if not competition:
        raise HTTPException(404, "赛事不存在")
    if competition["status"] not in {"registration", "running"}:
        raise HTTPException(409, "当前不在报名阶段")
    within_period(
        competition["registration_start"], competition["registration_end"], "报名"
    )
    track = connection.execute(
        """
        SELECT * FROM competition_tracks
        WHERE id = ? AND competition_id = ? AND stage = 'preliminary'
        """,
        (payload.track_id, competition_id),
    ).fetchone()
    if not track:
        raise HTTPException(422, "初赛赛道不存在")
    school_id = payload.school_id or user["school_id"]
    if not school_id:
        raise HTTPException(422, "请指定参赛学校")
    if has_role(user, "school_admin") and school_id != user["school_id"]:
        raise HTTPException(403, "校管理员只能代建本校队伍")
    if has_role(user, "student") and payload.member_ids:
        raise HTTPException(422, "学生建队后通过邀请添加成员")
    member_ids = list(dict.fromkeys(payload.member_ids))
    if has_role(user, "student"):
        member_ids = [user["id"]]
    if not member_ids:
        raise HTTPException(422, "请至少选择一名学生")
    if len(member_ids) > track["max_members"]:
        raise HTTPException(422, "队员人数超过赛道限制")
    for member_id in member_ids:
        member = get_user_by_id(connection, member_id)
        if not member or not has_role(serialize_user(connection, member), "student"):
            raise HTTPException(422, "队伍成员必须是在籍学生")
        if member["school_id"] != school_id:
            raise HTTPException(422, "队伍成员必须来自同一学校")
    team_id = new_id("team")
    now = utc_now()
    try:
        connection.execute(
            """
            INSERT INTO teams (
                id, competition_id, track_id, school_id, name, status,
                created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, 'pending_school_review', ?, ?)
            """,
            (
                team_id,
                competition_id,
                payload.track_id,
                school_id,
                payload.name.strip(),
                user["id"],
                now,
            ),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "赛事内已存在同名队伍")
    for index, member_id in enumerate(member_ids):
        connection.execute(
            """
            INSERT INTO team_members (id, team_id, user_id, role, status, joined_at)
            VALUES (?, ?, ?, ?, 'active', ?)
            """,
            (
                new_id("team_member"),
                team_id,
                member_id,
                "captain" if index == 0 else "member",
                now,
            ),
        )
    if has_role(user, "competition_advisor"):
        connection.execute(
            """
            INSERT INTO team_advisors (id, team_id, user_id, role, created_at)
            VALUES (?, ?, ?, 'first', ?)
            """,
            (new_id("advisor"), team_id, user["id"], now),
        )
    audit(connection, user["id"], "team.create", "team", team_id, payload.name)
    connection.commit()
    return serialize_team(connection, team_row(connection, team_id))


@app.post("/api/teams/{team_id}/members", status_code=201)
def add_team_member(
    team_id: str,
    payload: TeamMemberIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    team = team_row(connection, team_id)
    if not can_manage_team(connection, user, team):
        raise HTTPException(403, "无权管理该队伍")
    competition = connection.execute(
        "SELECT * FROM competitions WHERE id = ?", (team["competition_id"],)
    ).fetchone()
    within_period(
        competition["registration_start"], competition["registration_end"], "报名"
    )
    ensure_team_mutable(connection, team_id)
    target = get_user_by_id(connection, payload.user_id)
    if not target or not has_role(serialize_user(connection, target), "student"):
        raise HTTPException(422, "只能邀请学生")
    if target["school_id"] != team["school_id"]:
        raise HTTPException(422, "只能邀请本校学生")
    count = connection.execute(
        "SELECT COUNT(*) AS value FROM team_members WHERE team_id = ? AND status = 'active'",
        (team_id,),
    ).fetchone()["value"]
    if count >= team["max_members"]:
        raise HTTPException(422, "队伍人数已达到上限")
    try:
        connection.execute(
            """
            INSERT INTO team_members (id, team_id, user_id, role, status, joined_at)
            VALUES (?, ?, ?, 'member', 'active', ?)
            """,
            (new_id("team_member"), team_id, payload.user_id, utc_now()),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "该学生已在队伍中")
    audit(connection, user["id"], "team.member.add", "team", team_id, payload.user_id)
    connection.commit()
    return {"message": "成员已加入队伍"}


@app.delete("/api/teams/{team_id}/members/{member_id}", status_code=204)
def remove_team_member(
    team_id: str,
    member_id: str,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    team = team_row(connection, team_id)
    if not can_manage_team(connection, user, team):
        raise HTTPException(403, "无权管理该队伍")
    ensure_team_mutable(connection, team_id)
    member = team_membership(connection, team_id, member_id)
    if not member:
        raise HTTPException(404, "队员不存在")
    if member["role"] == "captain":
        raise HTTPException(409, "不能直接移除队长")
    connection.execute(
        "DELETE FROM team_members WHERE team_id = ? AND user_id = ?", (team_id, member_id)
    )
    audit(connection, user["id"], "team.member.remove", "team", team_id, member_id)
    connection.commit()


@app.post("/api/teams/{team_id}/advisors", status_code=201)
def set_team_advisor(
    team_id: str,
    payload: AdvisorIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    team = team_row(connection, team_id)
    if has_role(user, "platform_admin"):
        pass
    elif has_role(user, "school_admin") and user["school_id"] == team["school_id"]:
        pass
    else:
        raise HTTPException(403, "仅赛事管理员或本校管理员可设置指导老师")
    ensure_team_mutable(connection, team_id)
    advisor = get_user_by_id(connection, payload.user_id)
    if not advisor or not has_role(serialize_user(connection, advisor), "competition_advisor"):
        raise HTTPException(422, "该账号没有竞赛指导老师身份")
    if payload.role not in {"first", "second"}:
        raise HTTPException(422, "指导老师角色不正确")
    connection.execute(
        "DELETE FROM team_advisors WHERE team_id = ? AND role = ?", (team_id, payload.role)
    )
    try:
        connection.execute(
            """
            INSERT INTO team_advisors (id, team_id, user_id, role, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (new_id("advisor"), team_id, payload.user_id, payload.role, utc_now()),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "该老师已是队伍指导老师")
    audit(connection, user["id"], "team.advisor.set", "team", team_id, payload.user_id)
    connection.commit()
    return {"message": "指导老师已更新"}


@app.post("/api/teams/{team_id}/review")
def review_team(
    team_id: str,
    payload: TeamReviewIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    team = team_row(connection, team_id)
    if has_role(user, "platform_admin"):
        pass
    elif (
        has_role(user, "school_admin")
        and user["school_id"] == team["school_id"]
    ):
        pass
    else:
        raise HTTPException(403, "仅本校管理员可审核该队伍")
    if payload.status not in {"approved", "rejected"}:
        raise HTTPException(422, "审核状态不正确")
    if team["status"] != "pending_school_review":
        raise HTTPException(409, "该队伍当前不在待审核状态")
    count = connection.execute(
        "SELECT COUNT(*) AS value FROM team_members WHERE team_id = ? AND status = 'active'",
        (team_id,),
    ).fetchone()["value"]
    if payload.status == "approved" and count < team["min_members"]:
        raise HTTPException(422, "队伍人数未达到赛道要求")
    connection.execute(
        """
        UPDATE teams
        SET status = ?, reviewed_by = ?, review_comment = ?, reviewed_at = ?
        WHERE id = ?
        """,
        (payload.status, user["id"], payload.comment, utc_now(), team_id),
    )
    audit(
        connection,
        user["id"],
        "team.review",
        "team",
        team_id,
        f"{payload.status}: {payload.comment}",
    )
    connection.commit()
    return serialize_team(connection, team_row(connection, team_id))


@app.post("/api/teams/{team_id}/submissions", status_code=201)
async def create_submission(
    team_id: str,
    content: Annotated[str, Form()] = "",
    finalize: Annotated[bool, Form()] = True,
    file: UploadFile | None = File(default=None),
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    team = team_row(connection, team_id)
    if team["status"] != "approved":
        raise HTTPException(409, "队伍尚未通过校审")
    competition = connection.execute(
        "SELECT * FROM competitions WHERE id = ?", (team["competition_id"],)
    ).fetchone()
    if competition["status"] == "ended":
        raise HTTPException(409, "赛事已经结束")
    within_period(
        competition["submission_start"], competition["submission_end"], "作品提交"
    )
    member = team_membership(connection, team_id, user["id"])
    if not member or member["status"] != "active":
        raise HTTPException(403, "仅本队学生可提交作品")
    if team["submission_kind"] == "zip" and member["role"] != "captain":
        raise HTTPException(403, "ZIP 作品仅队长可提交")
    existing = connection.execute(
        """
        SELECT * FROM submissions
        WHERE team_id = ? AND track_id = ? AND submission_kind = ?
        """,
        (team_id, team["track_id"], team["submission_kind"]),
    ).fetchone()
    if existing and existing["status"] == "submitted":
        raise HTTPException(409, "作品已正式提交并冻结")
    file_name = stored_name = None
    size = 0
    if file and file.filename:
        file_name, stored_name, size, _ = await save_upload(file, "work")
    if team["submission_kind"] == "zip" and not file_name and not existing:
        raise HTTPException(422, "ZIP 赛道必须上传作品文件")
    if team["submission_kind"] == "questions" and not content and not file_name and not existing:
        raise HTTPException(422, "请填写答案或上传答案文件")
    now = utc_now()
    status_value = "submitted" if finalize else "draft"
    if existing:
        connection.execute(
            """
            UPDATE submissions
            SET content = ?, file_name = COALESCE(?, file_name),
                stored_name = COALESCE(?, stored_name),
                size_bytes = CASE WHEN ? > 0 THEN ? ELSE size_bytes END,
                status = ?, submitted_by = ?, submitted_at = ?
            WHERE id = ?
            """,
            (
                content or existing["content"],
                file_name,
                stored_name,
                size,
                size,
                status_value,
                user["id"],
                now if finalize else None,
                existing["id"],
            ),
        )
        submission_id = existing["id"]
    else:
        submission_id = new_id("work")
        connection.execute(
            """
            INSERT INTO submissions (
                id, team_id, track_id, submission_kind, content, file_name,
                stored_name, size_bytes, status, submitted_by, created_at,
                submitted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                submission_id,
                team_id,
                team["track_id"],
                team["submission_kind"],
                content,
                file_name,
                stored_name,
                size,
                status_value,
                user["id"],
                now,
                now if finalize else None,
            ),
        )
    audit(
        connection,
        user["id"],
        "submission.finalize" if finalize else "submission.draft",
        "team",
        team_id,
    )
    connection.commit()
    return public_submission(
        connection.execute("SELECT * FROM submissions WHERE id = ?", (submission_id,)).fetchone()
    )


@app.get("/api/submissions/{submission_id}/download")
def download_submission(
    submission_id: str,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    submission = connection.execute(
        "SELECT * FROM submissions WHERE id = ?", (submission_id,)
    ).fetchone()
    if not submission or not submission["stored_name"]:
        raise HTTPException(404, "作品文件不存在")
    team = team_row(connection, submission["team_id"])
    allowed = (
        has_role(user, "platform_admin")
        or bool(team_membership(connection, team["id"], user["id"]))
        or bool(team_advisor(connection, team["id"], user["id"]))
        or connection.execute(
            "SELECT 1 FROM expert_assignments WHERE team_id = ? AND expert_id = ?",
            (team["id"], user["id"]),
        ).fetchone()
    )
    if not allowed:
        raise HTTPException(403, "无权读取该作品")
    path = UPLOAD_DIR / submission["stored_name"]
    if not path.exists():
        raise HTTPException(404, "作品文件丢失")
    return FileResponse(path, filename=submission["file_name"])


@app.post("/api/competitions/{competition_id}/assignments", status_code=201)
def assign_expert(
    competition_id: str,
    payload: ExpertAssignmentIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin")
    team = team_row(connection, payload.team_id)
    if team["competition_id"] != competition_id:
        raise HTTPException(422, "队伍不属于该赛事")
    expert = get_user_by_id(connection, payload.expert_id)
    if not expert or not has_role(serialize_user(connection, expert), "expert"):
        raise HTTPException(422, "指定账号没有有效专家身份")
    if team_membership(connection, team["id"], payload.expert_id) or team_advisor(
        connection, team["id"], payload.expert_id
    ):
        raise HTTPException(409, "专家与本队存在指导或参赛关系，不能指派")
    try:
        connection.execute(
            """
            INSERT INTO expert_assignments (
                id, competition_id, team_id, expert_id, assigned_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                new_id("expert_assignment"),
                competition_id,
                payload.team_id,
                payload.expert_id,
                user["id"],
                utc_now(),
            ),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "该专家已指派到本队")
    audit(
        connection,
        user["id"],
        "expert.assign",
        "team",
        payload.team_id,
        payload.expert_id,
    )
    connection.commit()
    return {"message": "专家指派成功"}


@app.put("/api/teams/{team_id}/scores")
def score_team(
    team_id: str,
    payload: ScoreIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    team = team_row(connection, team_id)
    assignment = connection.execute(
        "SELECT 1 FROM expert_assignments WHERE team_id = ? AND expert_id = ?",
        (team_id, user["id"]),
    ).fetchone()
    if not has_role(user, "expert") or not assignment:
        raise HTTPException(403, "仅获指派专家可评分")
    submission = connection.execute(
        "SELECT 1 FROM submissions WHERE team_id = ? AND status = 'submitted'", (team_id,)
    ).fetchone()
    if not submission:
        raise HTTPException(409, "本队尚无可评分作品")
    existing = connection.execute(
        "SELECT * FROM scores WHERE team_id = ? AND expert_id = ?", (team_id, user["id"])
    ).fetchone()
    now = utc_now()
    if existing:
        connection.execute(
            """
            UPDATE scores SET score = ?, comment = ?, updated_at = ?
            WHERE team_id = ? AND expert_id = ?
            """,
            (payload.score, payload.comment, now, team_id, user["id"]),
        )
    else:
        connection.execute(
            """
            INSERT INTO scores (
                id, team_id, expert_id, score, comment, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (new_id("score"), team_id, user["id"], payload.score, payload.comment, now, now),
        )
    audit(connection, user["id"], "team.score", "team", team_id, str(payload.score))
    connection.commit()
    return {"message": "评分已保存"}


@app.get("/api/teams/{team_id}/scores")
def team_scores(
    team_id: str,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    team = team_row(connection, team_id)
    competition = connection.execute(
        "SELECT * FROM competitions WHERE id = ?", (team["competition_id"],)
    ).fetchone()
    is_member = bool(team_membership(connection, team_id, user["id"]))
    is_advisor = bool(team_advisor(connection, team_id, user["id"]))
    is_assigned = bool(
        connection.execute(
            "SELECT 1 FROM expert_assignments WHERE team_id = ? AND expert_id = ?",
            (team_id, user["id"]),
        ).fetchone()
    )
    if not (
        has_role(user, "platform_admin")
        or is_member
        or is_advisor
        or is_assigned
        or (competition["status"] == "published" and team["status"] == "approved")
    ):
        raise HTTPException(403, "成绩尚未公开")
    rows = connection.execute(
        """
        SELECT s.score, s.comment, s.updated_at, u.display_name AS expert_name
        FROM scores s JOIN users u ON u.id = s.expert_id
        WHERE s.team_id = ? ORDER BY s.updated_at
        """,
        (team_id,),
    ).fetchall()
    scores = [dict(row) for row in rows]
    average = round(sum(row["score"] for row in scores) / len(scores), 1) if scores else None
    if scores and competition["status"] != "published" and not has_role(
        user, "platform_admin", "expert"
    ):
        for row in scores:
            row.pop("expert_name", None)
    return {"team_id": team_id, "scores": scores, "average": average}


@app.post("/api/teams/{team_id}/promote")
def promote_team(
    team_id: str,
    payload: PromoteIn,
    user: dict[str, Any] = Depends(require_auth),
    connection: sqlite3.Connection = Depends(get_db),
):
    require_any_role(user, "platform_admin")
    team = team_row(connection, team_id)
    if team["status"] != "approved":
        raise HTTPException(409, "仅已通过校审的队伍可晋级")
    target = connection.execute(
        """
        SELECT * FROM competition_tracks
        WHERE id = ? AND competition_id = ? AND stage = 'final'
        """,
        (payload.to_track_id, team["competition_id"]),
    ).fetchone()
    if not target:
        raise HTTPException(422, "目标决赛赛道不存在")
    if team["stage"] == "final":
        raise HTTPException(409, "该队伍已在决赛阶段")
    connection.execute(
        """
        INSERT INTO promotions (id, team_id, from_track_id, to_track_id, promoted_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            new_id("promotion"),
            team_id,
            team["track_id"],
            payload.to_track_id,
            user["id"],
            utc_now(),
        ),
    )
    connection.execute(
        "UPDATE teams SET track_id = ? WHERE id = ?", (payload.to_track_id, team_id)
    )
    audit(connection, user["id"], "team.promote", "team", team_id, target["name"])
    connection.commit()
    return {"message": "队伍已晋级到决赛赛道"}
