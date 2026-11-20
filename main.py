import logging
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db import get_db
from models import Course, Enrollment, Student
from schemas import (
    CourseOut, CourseStats, EnrollmentDetail, EnrollmentIn, EnrollmentOut,
    StudentIn, StudentOut,
)

app = FastAPI(title="Course Catalog API")
app.add_middleware(
    CORSMiddleware, allow_origins=["http://localhost:3000"],
    allow_methods=["*"], allow_headers=["*"],
)
SessionDep = Annotated[Session, Depends(get_db)]
logger = logging.getLogger(__name__)
CONSTRAINT_ERRORS = {
    "students_email_key": (409, "Student with this email already exists"),
    "enrollments_course_id_student_id_key": (409, "Student is already enrolled in this course"),
    "enrollments_course_id_fkey": (404, "Course not found"),
    "enrollments_student_id_fkey": (404, "Student not found"),
}


def commit_or_raise(db: Session):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if name not in CONSTRAINT_ERRORS:
            logger.exception("Unexpected integrity error on constraint %s", name)
        status, detail = CONSTRAINT_ERRORS.get(name, (500, "Internal server error"))
        raise HTTPException(status, detail) from exc


@app.get("/")
def read_root():
    return {"message": "Course Catalog API is running"}


@app.get("/courses", response_model=list[CourseOut])
def list_courses(
    db: SessionDep,
    is_elective: bool | None = None,
    level: str | None = None,
    sort: str = "popular",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1)] = 20,
):
    stmt = select(Course)
    if is_elective is not None:
        stmt = stmt.where(Course.is_elective == is_elective)
    if level is not None:
        stmt = stmt.where(Course.level == level)
    order = Course.title if sort == "title" else Course.likes.desc()
    stmt = stmt.order_by(order, Course.id).limit(page_size).offset((page - 1) * page_size)
    return db.scalars(stmt).all()


@app.get("/courses/{course_id}", response_model=CourseOut)
def get_course(course_id: str, db: SessionDep):
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(404, "Course not found")
    return course


@app.post("/courses/{course_id}/like", response_model=CourseOut)
def like_course(course_id: str, db: SessionDep):
    stmt = (
        update(Course).where(Course.id == course_id)
        .values(likes=Course.likes + 1).returning(Course)
    )
    course = db.scalars(stmt).one_or_none()
    if course is None:
        raise HTTPException(404, "Course not found")
    db.commit()
    return course


@app.post("/students", response_model=StudentOut, status_code=201)
def create_student(data: StudentIn, db: SessionDep):
    student = Student(**data.model_dump())
    db.add(student)
    commit_or_raise(db)
    return student


@app.post("/enrollments", response_model=EnrollmentOut, status_code=201)
def create_enrollment(data: EnrollmentIn, db: SessionDep):
    enrollment = Enrollment(**data.model_dump())
    db.add(enrollment)
    commit_or_raise(db)
    db.refresh(enrollment)
    return enrollment


@app.get("/enrollments", response_model=list[EnrollmentDetail])
def list_enrollments(db: SessionDep):
    stmt = (
        select(Enrollment.id, Enrollment.course_id, Enrollment.student_id,
               Enrollment.enrolled_at, Course.title.label("course_title"),
               Student.name.label("student_name"))
        .join(Enrollment.course).join(Enrollment.student).order_by(Enrollment.id)
    )
    return db.execute(stmt).mappings().all()


@app.get("/stats/courses", response_model=list[CourseStats])
def course_stats(db: SessionDep):
    enrolled = func.count(Enrollment.id).label("enrolled")
    stmt = (
        select(Course.id.label("course_id"), enrolled)
        .outerjoin(Course.enrollments).group_by(Course.id)
        .order_by(enrolled.desc(), Course.id)
    )
    return db.execute(stmt).mappings().all()
