"""Same-origin UI serving and API boundaries; no model download is required."""

from html.parser import HTMLParser
from xml.etree import ElementTree

from fastapi.testclient import TestClient

from src.api.main import create_app


TOKEN = "ui-integration-test-only"
HEADERS = {"Authorization": "Bearer " + TOKEN}


class TeacherAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stylesheets = []
        self.scripts = []
        self.icons = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.stylesheets.append(attrs["href"])
        elif tag == "link" and attrs.get("rel") == "icon":
            self.icons.append((attrs["href"], attrs["type"]))
        elif tag == "script" and "src" in attrs:
            self.scripts.append(attrs["src"])


def test_ui_assets_are_public_but_do_not_embed_credentials_or_profiles():
    with TestClient(create_app(backend="fake", teacher_token=TOKEN)) as client:
        page = client.get("/")
        assert page.status_code == 200 and "text/html" in page.headers["content-type"]
        assert "<title>MIRA — Trợ lý ôn tập Toán thích ứng</title>" in page.text
        brand = page.text.split('aria-label="MIRA — Dashboard">', 1)[1].split("</a>", 1)[0]
        assert "<span>MIRA</span>" in brand
        assert TOKEN not in page.text
        csp = page.headers["content-security-policy"]
        assert "frame-ancestors 'none'" in csp
        assert "img-src 'self' data:" in csp
        assert page.headers["cache-control"] == "no-store"
        for element_id in ("cf-student", "view-profile", "view-config", "view-draft", "view-grading"):
            assert f'id="{element_id}"' in page.text
        assert 'id="nav-grading" href="/grading"' in page.text
        assert 'id="nav-dashboard" href="#/dashboard"' in page.text
        assert 'aria-describedby="gr-actions-unavailable" disabled' in page.text
        assets = TeacherAssets()
        assets.feed(page.text)
        assert assets.icons == [("/ui/assets/favicon-mira.svg", "image/svg+xml")]
        icon = client.get(assets.icons[0][0])
        fallback_icon = client.get("/favicon.ico")
        for result in (icon, fallback_icon):
            assert result.status_code == 200
            assert result.headers["content-type"] == "image/svg+xml"
        assert icon.content == fallback_icon.content
        sidebar_logo = client.get("/ui/assets/logo-mira.svg")
        assert sidebar_logo.status_code == 200
        original_svg = ElementTree.fromstring(sidebar_logo.content)
        inline_svg = ElementTree.fromstring(brand.split("</svg>", 1)[0].strip() + "</svg>")
        paths = inline_svg.findall("{*}path")
        assert paths and all(path.get("fill") == "currentColor" for path in paths)
        assert [path.get("d") for path in paths] == [path.get("d") for path in original_svg.findall("{*}path")]
        assert assets.stylesheets == ["/ui/assets/style.css", "/ui/assets/figma.css"]
        assert assets.scripts == ["/ui/assets/theme.js", "/ui/assets/app.js", "/ui/assets/views.js"]
        for path in assets.stylesheets + assets.scripts:
            result = client.get(path)
            assert result.status_code == 200, path
            assert result.text.strip() and TOKEN not in result.text
            content_type = result.headers["content-type"].split(";")[0]
            if path.endswith(".css"):
                assert content_type == "text/css", path
            else:
                assert content_type in {"text/javascript", "application/javascript"}, path
        assert client.get("/ui/assets/does-not-exist.js").status_code == 404


def test_grading_page_loads_shared_mira_design_assets():
    with TestClient(create_app(backend="fake", teacher_token=TOKEN)) as client:
        page = client.get("/grading?exam_id=EX_ui&revision=2")
        assert page.status_code == 200
        assert "<h1>Chấm bài tự luận</h1>" in page.text
        assert 'id="approved-picker"' in page.text
        assert 'id="experimental-fields"' not in page.text
        assert client.get("/ui/grading/exams").status_code == 401
        assert client.get("/ui/grading/exams", headers=HEADERS).json() == {"items": []}
        assert 'class="teacher-shell"' in page.text and 'class="brand-mark"' in page.text
        assert 'id="grading-nav-grading" href="#grading-main" aria-current="page"' in page.text
        assets = TeacherAssets()
        assets.feed(page.text)
        assert assets.stylesheets == ["/ui/assets/style.css", "/ui/assets/figma.css", "/ui/assets/grading.css"]
        assert assets.scripts == ["/ui/assets/theme.js", "/ui/assets/grading.js"]
        for weight in ("Regular", "SemiBold"):
            font = client.get(f"/ui/assets/BeVietnamPro-{weight}.ttf")
            assert font.status_code == 200
            assert font.content.startswith(b"\x00\x01\x00\x00")


def test_ui_config_requires_teacher_access_and_exposes_no_secrets():
    with TestClient(create_app(backend="fake", teacher_token=TOKEN)) as client:
        assert client.get("/ui/config").status_code == 401
        assert client.get("/ui/config", headers={"Authorization": "Bearer wrong"}).status_code == 403
        response = client.get("/ui/config", headers=HEADERS)
        assert response.status_code == 200
        assert response.json() == {"backend": "fake", "profile_source": "json", "model": None,
                                   "generation_timeout_seconds": 180}
        assert TOKEN not in response.text
        # UI routes do not alter the published business API inventory.
        assert len(client.get("/openapi.json").json()["paths"]) == 15


def test_dashboard_auth_filters_and_read_without_starting_grading(tmp_path):
    from src.grading.config import GradingConfig

    grading_db = tmp_path / "grading.db"
    app = create_app(backend="fake", teacher_token=TOKEN,
                     grading_config=GradingConfig(db_path=grading_db))
    with TestClient(app) as client:
        assert client.get("/api/v1/dashboard").status_code == 401
        assert client.get("/api/v1/dashboard", headers={"Authorization": "Bearer wrong"}).status_code == 403
        assert client.get("/api/v1/dashboard?period=month", headers=HEADERS).status_code == 422
        assert client.get("/api/v1/dashboard?grade_level=oops", headers=HEADERS).status_code == 422
        result = client.get("/api/v1/dashboard", headers=HEADERS)
        assert result.status_code == 200, result.text
        body = result.json()
        assert body["total_students"] == len(client.get("/api/v1/students", headers=HEADERS).json()["items"])
        assert body["assigned_students"] == body["completed_students"] == 0
        assert body["automatic_assessment"] is False
        assert len(body["daily_completions"]) == 7
        assert result.headers["cache-control"] == "no-store"
        assert not grading_db.exists()
        assert app.state.grading.thread is None
        empty = client.get("/api/v1/dashboard?grade_level=12&period=last_week", headers=HEADERS).json()
        assert empty["total_students"] == empty["support_students"] == 0
        assert empty["weak_skills"] == empty["attention_students"] == []


def test_local_demo_can_select_real_sample_profiles_plan_and_generate():
    app = create_app(backend="fake", profile_source="m3", teacher_token=TOKEN)
    with TestClient(app, headers=HEADERS) as client:
        students = client.get("/api/v1/students").json()["items"]
        assert len(students) == 20
        student = students[0]
        assert client.get(f"/api/v1/students/{student['student_id']}/profile").status_code == 200
        payload = {"student_id": student["student_id"], "selected_topic_ids": ["combinatorics"],
                   "generation_mode": "adaptive", "total_questions": 4, "duration_minutes": 45,
                   "difficulty_distribution": None}
        assert client.post("/api/v1/exams/plan", json=payload).status_code == 200
        response = client.post("/api/v1/exams/generate", json=payload)
        assert response.status_code == 200
        exam = response.json()
        assert len(exam["questions"]) == 4 and exam["provenance"]["generator"] == "fake"
        assert client.get(f"/api/v1/exams/{exam['exam_id']}").json() == exam
