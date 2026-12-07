from datetime import date
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app
from app.database import Base
from app.models.attendance import Attendance, AttendanceMethod, AttendanceStatus
from app.models.attendance_session import AttendanceSession, SessionStatus
from app.models.class_model import Class
from app.models.student import Student
from app.models.user import User, UserRole
from app.repositories.report_repository import ReportRepository
from app.security.dependencies import get_current_user_dependency
from app.security.jwt import create_access_token
from app.services.websocket_manager import ws_manager


client = TestClient(app)


def test_sensitive_routes_require_authentication():
    assert client.get("/classes/").status_code == 401
    assert client.get("/dashboard/statistics").status_code == 401
    assert client.get("/reports/attendance").status_code == 401


def test_teacher_cannot_read_organization_wide_analytics():
    app.dependency_overrides[get_current_user_dependency] = lambda: SimpleNamespace(
        id=2,
        role=UserRole.TEACHER,
    )
    try:
        assert client.get("/dashboard/statistics").status_code == 403
        assert client.get("/dashboard/analytics/grade-comparison").status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user_dependency, None)


def test_teacher_reports_only_include_their_sessions():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine)()
    try:
        teacher = User(
            id=101,
            name="Teacher One",
            email="teacher-one@example.com",
            password_hash="unused",
            role=UserRole.TEACHER,
        )
        other_teacher = User(
            id=102,
            name="Teacher Two",
            email="teacher-two@example.com",
            password_hash="unused",
            role=UserRole.TEACHER,
        )
        own_class = Class(id=201, name="Own Class", grade="5", section="A")
        other_class = Class(id=202, name="Other Class", grade="6", section="B")
        own_student = Student(
            id=301,
            student_id="OWN-1",
            first_name="Own",
            last_name="Student",
            class_id=201,
        )
        other_student = Student(
            id=302,
            student_id="OTHER-1",
            first_name="Other",
            last_name="Student",
            class_id=202,
        )
        own_session = AttendanceSession(
            id=401,
            class_id=201,
            teacher_id=101,
            date=date(2026, 12, 1),
            status=SessionStatus.CLOSED,
        )
        other_session = AttendanceSession(
            id=402,
            class_id=202,
            teacher_id=102,
            date=date(2026, 12, 1),
            status=SessionStatus.CLOSED,
        )
        test_session.add_all(
            [
                teacher,
                other_teacher,
                own_class,
                other_class,
                own_student,
                other_student,
                own_session,
                other_session,
                Attendance(
                    id=501,
                    session_id=401,
                    student_id=301,
                    status=AttendanceStatus.ABSENT,
                    method=AttendanceMethod.MANUAL,
                ),
                Attendance(
                    id=502,
                    session_id=402,
                    student_id=302,
                    status=AttendanceStatus.PRESENT,
                    method=AttendanceMethod.MANUAL,
                ),
            ]
        )
        test_session.commit()

        teacher_report = ReportRepository(test_session, teacher_id=101)
        records, total = teacher_report.get_attendance_records_with_filters()
        critical_records, critical_total = teacher_report.get_critical_attendance_report()
        all_records, all_total = ReportRepository(test_session).get_attendance_records_with_filters()

        assert total == 1
        assert [record["student_id"] for record in records] == [301]
        assert critical_total == 1
        assert [record["student_id"] for record in critical_records] == [301]
        assert all_total == 2
        assert {record["student_id"] for record in all_records} == {301, 302}
    finally:
        test_session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_websocket_rejects_missing_authentication():
    with client.websocket_connect("/ws/notifications") as websocket:
        websocket.send_text("not-a-bearer-token")
        try:
            websocket.receive_text()
        except WebSocketDisconnect as error:
            assert error.code == 1008
        else:
            raise AssertionError("Unauthenticated WebSocket was not rejected")


def test_websocket_channel_comes_from_authenticated_role():
    token = create_access_token(
        {"sub": "1", "role": "TEACHER", "email": "teacher@example.com"}
    )
    with client.websocket_connect("/ws/notifications") as websocket:
        websocket.send_text(f"Bearer {token}")
        assert websocket.receive_json()["channel"] == "teacher"
        websocket.send_text("ping")
        assert websocket.receive_json()["event"] == "pong"

    assert not ws_manager.active_connections
