from datetime import datetime

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, Index,
    MetaData, Text, UniqueConstraint, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": "%(table_name)s_%(column_0_name)s_idx",
        "uq": "%(table_name)s_%(column_0_N_name)s_key",
        "ck": "%(table_name)s_%(constraint_name)s_check",
        "fk": "%(table_name)s_%(column_0_name)s_fkey",
        "pk": "%(table_name)s_pkey",
    })
    type_annotation_map = {str: Text(), datetime: DateTime(timezone=True)}


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = (
        CheckConstraint("credits > 0", name="credits"),
        CheckConstraint("likes >= 0", name="likes"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    title: Mapped[str]
    description: Mapped[str]
    credits: Mapped[int]
    is_elective: Mapped[bool] = mapped_column(server_default=text("false"))
    likes: Mapped[int] = mapped_column(server_default=text("0"))
    level: Mapped[str]
    enrollments: Mapped[list["Enrollment"]] = relationship(
        back_populates="course", passive_deletes="all",
    )


class Student(Base):
    __tablename__ = "students"
    __table_args__ = (CheckConstraint("char_length(name) >= 2", name="name"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)
    enrollments: Mapped[list["Enrollment"]] = relationship(
        back_populates="student", cascade="all, delete", passive_deletes=True,
    )


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint("course_id", "student_id"),
        Index("enrollments_student_id_idx", "student_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id", ondelete="RESTRICT"))
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    enrolled_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    course: Mapped[Course] = relationship(back_populates="enrollments")
    student: Mapped[Student] = relationship(back_populates="enrollments")
