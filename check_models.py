from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from db import engine
from models import Base, Course, Enrollment, Student

inspector = inspect(engine)
for table in Base.metadata.sorted_tables:
    expected = {constraint.name for constraint in table.constraints}
    reflected = [inspector.get_pk_constraint(table.name)]
    reflected += inspector.get_unique_constraints(table.name)
    reflected += inspector.get_foreign_keys(table.name)
    reflected += inspector.get_check_constraints(table.name)
    actual = {constraint["name"] for constraint in reflected}
    if actual != expected:
        raise SystemExit(f"{table.name}: missing {expected - actual}; extra {actual - expected}")

with Session(engine) as session:
    for model in (Course, Student, Enrollment):
        session.scalars(select(model).limit(1)).first()
print("No model/constraint mismatches.")
