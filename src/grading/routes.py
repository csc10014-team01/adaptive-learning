"""Protected API using the workspace's existing teacher bearer dependency."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from src.api.data_adapter import ApiFailure
from src.grading.pcm import Review
from src.grading.schemas import JobEnvelope, JobRequest


def mount_grading(app, require_teacher):
    router = APIRouter(
        prefix="/api/v1/grading",
        tags=["grading"],
        dependencies=[Depends(require_teacher)],
    )

    @router.post("/jobs", status_code=202, response_model=JobEnvelope)
    def submit(payload: JobRequest, request: Request):
        return request.app.state.grading.submit(payload)

    @router.get("/jobs/{job_id}", response_model=JobEnvelope)
    def get_job(job_id: str, request: Request):
        return request.app.state.grading.get(job_id)

    @router.get("/jobs")
    def list_jobs(request: Request, exam_id: str | None = None, limit: Annotated[int, Query(ge=1, le=50)] = 20):
        return request.app.state.grading.list_jobs(exam_id, limit)

    @router.get("/jobs/{job_id}/result", response_model=JobEnvelope)
    def get_result(job_id: str, request: Request):
        envelope = request.app.state.grading.get(job_id)
        if envelope["metadata"]["state"] != "COMPLETED":
            raise ApiFailure(
                409,
                "GRADING_RESULT_NOT_COMPLETE",
                "Job chưa xử lý hết các câu; xem tiến độ và kết quả đã lưu tại GET job.",
            )
        return envelope

    @router.post("/jobs/{job_id}/assessment/retry")
    def retry_assessment(job_id: str, request: Request):
        service = request.app.state.grading
        service.start()
        saved = service.store.get(job_id)
        if saved["metadata"]["state"] != "COMPLETED":
            raise ApiFailure(409, "PCM_JOB_NOT_READY", "Grading must complete before updating the assessment")
        return service.finalize(job_id)

    def confirm_pcm(job_id: str, payload: Review, request: Request):
        state = request.app.state
        if state.pcm_registry is None or state.profile_source != "m3":
            raise ApiFailure(409, "PCM_NOT_CONFIGURED", "Configure PCM_REGISTRY_FILE and M3 profiles.")
        state.grading.start()
        return state.grading.store.confirm_pcm(job_id, payload, state.pcm_registry)

    if app.state.pcm_registry is not None:
        router.put("/jobs/{job_id}/pcm")(confirm_pcm)

    app.include_router(router)
