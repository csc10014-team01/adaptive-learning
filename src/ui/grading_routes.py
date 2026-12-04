"""Separate grading page; content APIs use the existing workspace authentication."""

from pathlib import Path

from fastapi import Depends, Request
from fastapi.responses import FileResponse

ASSETS = Path(__file__).resolve().parent / "static"


def mount_grading_ui(app, require_teacher):
    @app.get("/ui/grading/exams", dependencies=[Depends(require_teacher)], include_in_schema=False)
    def approved_exams(request: Request):
        return {"items": [
            {
                "exam_id": exam.exam_id,
                "exam_revision": exam.revision,
                "student_id": exam.student_id,
                "title": exam.title,
            }
            for exam in request.app.state.exams.list_gradable_revisions(50)
        ]}

    @app.get("/grading", include_in_schema=False)
    def grading_page():
        return FileResponse(
            ASSETS / "grading.html",
            headers={
                "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
            },
        )
