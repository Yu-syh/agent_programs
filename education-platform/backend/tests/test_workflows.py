from __future__ import annotations

import os
import tempfile
from pathlib import Path


test_root = Path(tempfile.mkdtemp(prefix="education-platform-tests-"))
os.environ["DATA_DIR"] = str(test_root / "data")
os.environ["DATABASE_PATH"] = str(test_root / "data" / "test.db")
os.environ["UPLOAD_DIR"] = str(test_root / "uploads")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def login(client: TestClient, username: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": "Demo@123456"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_end_to_end_role_boundaries_and_workflows() -> None:
    with TestClient(app) as client:
        admin = login(client, "admin")
        teacher = login(client, "teacher")
        student = login(client, "student")
        school_admin = login(client, "schooladmin")
        expert = login(client, "expert")

        assert client.get("/api/auth/me", headers=student).json()["username"] == "student"
        assert client.get("/api/users", headers=student).status_code == 403
        assert client.get("/api/students", headers=teacher).status_code == 200

        users = client.get("/api/users", headers=admin).json()
        student_row = next(item for item in users if item["username"] == "student")
        expert_row = next(item for item in users if item["username"] == "expert")

        course_response = client.post(
            "/api/courses",
            headers=teacher,
            json={
                "code": "TEST-101",
                "title": "接口测试课程",
                "term": "2026 秋季",
                "description": "覆盖课程资料、任务和批阅链路。",
            },
        )
        assert course_response.status_code == 201, course_response.text
        course_id = course_response.json()["id"]

        add_member = client.post(
            f"/api/courses/{course_id}/members",
            headers=teacher,
            json={"user_id": student_row["id"]},
        )
        assert add_member.status_code == 201, add_member.text

        material = client.post(
            f"/api/courses/{course_id}/materials",
            headers=teacher,
            data={"title": "课程说明", "kind": "document", "position": "0"},
            files={"file": ("guide.txt", b"course material", "text/plain")},
        )
        assert material.status_code == 201, material.text
        material_id = material.json()["id"]
        stream = client.get(f"/api/materials/{material_id}/stream", headers=student)
        assert stream.status_code == 200
        assert stream.content == b"course material"

        assignment = client.post(
            f"/api/courses/{course_id}/assignments",
            headers=teacher,
            json={
                "title": "测试任务",
                "description": "提交方案说明",
                "due_at": "2027-03-01T00:00:00+08:00",
                "max_score": 100,
            },
        )
        assert assignment.status_code == 201, assignment.text
        assignment_id = assignment.json()["id"]
        submitted = client.post(
            f"/api/assignments/{assignment_id}/submissions",
            headers=student,
            data={"content": "这是学生提交的方案。"},
        )
        assert submitted.status_code == 201, submitted.text
        grade = client.put(
            f"/api/assignment-submissions/{submitted.json()['id']}/grade",
            headers=teacher,
            json={"score": 92, "feedback": "结构清晰，风险边界完整。"},
        )
        assert grade.status_code == 200, grade.text
        assert grade.json()["score"] == 92

        competitions = client.get("/api/competitions", headers=student).json()
        competition = competitions[0]
        preliminary = next(
            track
            for track in competition["tracks"]
            if track["stage"] == "preliminary" and track["submission_kind"] == "zip"
        )
        team_response = client.post(
            f"/api/competitions/{competition['id']}/teams",
            headers=student,
            json={
                "name": "接口测试队",
                "track_id": preliminary["id"],
                "member_ids": [],
            },
        )
        assert team_response.status_code == 201, team_response.text
        team_id = team_response.json()["id"]

        no_score = client.put(
            f"/api/teams/{team_id}/scores",
            headers=expert,
            json={"score": 80, "comment": "不应允许"},
        )
        assert no_score.status_code == 403

        review = client.post(
            f"/api/teams/{team_id}/review",
            headers=school_admin,
            json={"status": "approved", "comment": "材料完整"},
        )
        assert review.status_code == 200, review.text
        assert review.json()["status"] == "approved"

        work = client.post(
            f"/api/teams/{team_id}/submissions",
            headers=student,
            data={"content": "最终作品", "finalize": "true"},
            files={"file": ("work.zip", b"PK-test-zip", "application/zip")},
        )
        assert work.status_code == 201, work.text
        assert work.json()["status"] == "submitted"
        frozen = client.post(
            f"/api/teams/{team_id}/members",
            headers=student,
            json={"user_id": student_row["id"]},
        )
        assert frozen.status_code == 409

        assignment_response = client.post(
            f"/api/competitions/{competition['id']}/assignments",
            headers=admin,
            json={"team_id": team_id, "expert_id": expert_row["id"]},
        )
        assert assignment_response.status_code == 201, assignment_response.text
        score = client.put(
            f"/api/teams/{team_id}/scores",
            headers=expert,
            json={"score": 89.5, "comment": "应用完整，边界清晰。"},
        )
        assert score.status_code == 200, score.text
        summary = client.get(f"/api/teams/{team_id}/scores", headers=admin)
        assert summary.json()["average"] == 89.5
        hidden_ranking = client.get(
            f"/api/competitions/{competition['id']}/results", headers=student
        )
        assert hidden_ranking.status_code == 403
        published = client.patch(
            f"/api/competitions/{competition['id']}",
            headers=admin,
            json={"status": "published"},
        )
        assert published.status_code == 200
        public_ranking = client.get(
            f"/api/competitions/{competition['id']}/results", headers=student
        )
        assert public_ranking.status_code == 200
        assert public_ranking.json()["rankings"][0]["team_name"] == "接口测试队"

        dashboard = client.get("/api/admin/dashboard", headers=admin)
        assert dashboard.status_code == 200
        assert dashboard.json()["users"]["total"] >= 5
