"""REST adapters for RFC 9457 Problem Details."""
from http import HTTPStatus
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from services import ServiceError

BASE = "https://example.com/problems/"
PROBLEMS = {
    "EMAIL_TAKEN": (409, "email-taken", "Email already in use"),
    "ALREADY_ENROLLED": (409, "already-enrolled", "Already enrolled"),
    "COURSE_NOT_FOUND": (404, "course-not-found", "Course not found"),
    "STUDENT_NOT_FOUND": (404, "student-not-found", "Student not found"),
}

def problem(request: Request, status: int, title: str, detail=None,
            type="about:blank", headers=None, **extra):
    body = {"type": type, "title": title, "status": status, "instance": request.url.path, **extra}
    if detail is not None:
        body["detail"] = detail
    return JSONResponse(body, status_code=status, headers=headers, media_type="application/problem+json")

def install(app: FastAPI):
    @app.exception_handler(ServiceError)
    async def on_service_error(request: Request, exc: ServiceError):
        status, slug, title = PROBLEMS[exc.code]
        return problem(request, status, title, exc.message, BASE + slug)

    @app.exception_handler(StarletteHTTPException)
    async def on_http_error(request: Request, exc: StarletteHTTPException):
        title = HTTPStatus(exc.status_code).phrase
        return problem(request, exc.status_code, title,
                       exc.detail if exc.detail != title else None, headers=exc.headers)
