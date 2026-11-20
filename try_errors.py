from fastapi.testclient import TestClient

from main import app

cases = [
    ("/students", {"name": "A", "email": "a@example.com"}, 422),
    ("/students", {"name": "Duplicate", "email": "aigerim@example.com"}, 409),
    ("/enrollments", {"courseId": "modern-frontend", "studentId": 1}, 409),
    ("/enrollments", {"courseId": "no-such-course", "studentId": 1}, 404),
    ("/enrollments", {"courseId": "web-security", "studentId": 999}, 404),
]

passed = 0
with TestClient(app) as client:
    for route, body, expected in cases:
        response = client.post(route, json=body)
        passed += response.status_code == expected
        print(route, response.status_code, "expected", expected, response.text)
print(f"{passed} of {len(cases)} as expected")
raise SystemExit(0 if passed == len(cases) else 1)
