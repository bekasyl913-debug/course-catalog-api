# Course Catalog API — Lab 8

FastAPI REST and Strawberry GraphQL share PostgreSQL, SQLAlchemy models and a
single services layer. This project continues the supplied Lab 7 implementation.

## How to run

Python 3.11+, PostgreSQL 16+, and Git are required. Create a development database:

```sql
CREATE ROLE catalog_app LOGIN PASSWORD 'change-me';
CREATE DATABASE course_catalog OWNER catalog_app;
```

From this directory, in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Set DATABASE_URL in .env to your database.
.venv\Scripts\python.exe -m alembic upgrade head
psql -h localhost -U catalog_app -d course_catalog -v ON_ERROR_STOP=1 -f seed.sql
.venv\Scripts\python.exe -m alembic check
.venv\Scripts\python.exe -m uvicorn main:app --reload
```

The local prepared copy uses PostgreSQL on 127.0.0.1:5548 to avoid modifying other
databases. Run `../start-lab8.ps1` to start the prepared demo. The launcher uses
the installed PostgreSQL libpq driver on Windows. In a fresh environment,
`psycopg[binary]` provides its own driver. Credentials shown here are training only.

REST docs: http://localhost:8000/docs. GraphiQL: http://localhost:8000/graphql.
The frontend runs separately on http://localhost:3000.
`seed.sql` resets only the database selected by the connection; it clears the
catalog tables and restores 6 courses, 3 students and 6 enrollments.

## What changed in the API

- `services.py` owns writes and expected constraint errors. An unsuccessful commit
  rolls back the session; unknown integrity errors remain internal failures.
- `problem.py` translates service errors and HTTP 404/405 to RFC 9457
  `application/problem+json`. Pydantic validation keeps the core lab's 422 JSON format.
- `/graphql` provides typed queries, `enroll` and atomic `likeCourse` mutations.
  Expected rule failures appear in `data.*.userErrors`; execution/validation
  failures appear in `errors`. Clients must inspect the JSON even with HTTP 200.
- Four request-scoped DataLoaders batch relationships. Keys retain their order,
  absent records map to null/empty lists, and mutation writes invalidate caches.
- `X-SQL-Queries` counts cursor executions inside each request, including work
  in FastAPI threads. It does not count transaction BEGIN/COMMIT/ROLLBACK.
- Protections: depth 5, at most 10 aliases, limits 1–100, explicit integer ID
  parsing and masking of unexpected errors. Extension factories create fresh
  state per request. `GRAPHQL_INTROSPECTION=false` disables schema introspection.
- REST now includes `/students/{id}` and `/students/{id}/enrollments`.

## Example queries

```graphql
query MyCourses($id: ID!) {
  student(id: $id) {
    name
    enrollments { id course { title credits level } }
  }
}
```

Variables: `{"id":"2"}`.

```graphql
mutation Enroll($input: EnrollInput!) {
  enroll(input: $input) {
    enrollment { id course { title } }
    userErrors { code message }
  }
}
```

Variables: `{"input":{"courseId":"web-security","studentId":"3"}}`.
The first request returns an enrollment and `userErrors: []`. Repeating it returns
`enrollment: null` and code `ALREADY_ENROLLED`, without top-level `errors`.

```graphql
mutation { likeCourse(id:"api-design") { course { id likes } userErrors { code } } }
```

## REST vs GraphQL comparison

Measured against freshly seeded PostgreSQL 18, using the same three-course screen.
Response bytes count bodies only; timing and transport headers are not included.

| Metric | REST | GraphQL | Interpretation |
|---|---:|---:|---|
| HTTP requests | 5 | 1 | One nested query replaces separate resource fetches |
| Sequential rounds | 2 | 1 | REST needs enrollment IDs before fetching courses |
| Response body bytes | 1145 | 339 | GraphQL selects only screen fields |
| SQL statements | 5 | 3 | Related courses are batched |
| Response shape | Route-defined | Client-selected | GraphQL avoids unused fields |
| Expected rule errors | 404/409 Problem Details | 200 and userErrors | Both originate in the same service |
| Caching | Resource URLs; ordinary HTTP caching possible | Query/variables need an explicit strategy | Both personal pages use no-store |
| Complexity and protection | Fixed route queries | Schema, loaders, depth and alias checks | GraphQL needs deliberate cost controls |

## Experiment log

Experiments 1–7 were actually executed with FastAPI TestClient and PostgreSQL.
Temporary schema variants are isolated modules; production files are not left
broken. Full observed JSON is in `verification-results.json`. Experiment 8 uses
the actual TypeScript helper with deterministic mocked HTTP/network responses;
it does not claim a browser screenshot of a crashed page.

| # | Change | Observed result | Explanation and restoration |
|---|---|---|---|
| 1 | Request `titel` instead of `title` | HTTP 200, data null, validation errors with a field hint | HTTP success is insufficient; corrected title |
| 2 | Make course non-null and ask for missing course alongside an existing one | Whole data null; nullable version preserves the valid alias | Non-null failure propagates to its nearest nullable parent; restored optional course |
| 3 | Send a mutation using GET | HTTP 400 | Writes require POST; used POST again |
| 4 | Compare lazy relationships and loaders at 3 and 20 students | 3 students: [7, 7] → [3, 3]; 20 students: [27, 24] → [3, 3] | Batching removes query growth; restored seed data |
| 5 | Return flat enrollment rows from the batch function | WrongNumberOfResultsReturned and null data | Exactly one result per requested key is required; restored grouped lists |
| 6 | Run cycles, 12 aliases, negative limits, invalid/huge IDs and 12 likes before/after protection | Unprotected likes 11→23; protected flood rejected with 0 SQL | Limits prevent execution and masking hides SQL details; restored likes and seed |
| 7 | Disable introspection | __schema rejected; normal queries work; typo hints remain | Introspection controls tooling, not authorization; restored true |
| 8 | Query typo, remove errors check, fail network | GraphQLRequestError; null-destructuring TypeError; fetch failed | Preserve GraphQL errors and distinguish network failures; production helper keeps both checks |

The unprotected flood used 12 SQL statements, rather than the handout's 24,
because the inherited Lab 7 session uses `expire_on_commit=False`; no refresh
SELECT is needed after each UPDATE RETURNING. This is a measured difference.

## Decisions

**Why keep REST?** Existing consumers retain their routes and predictable resource
responses. GraphQL adds a second entry point for screens that need nested data.

**Why shared services?** A duplicate enrollment must mean the same thing in both
APIs. Constraint-to-code translation and rollback happen once; only presentation
differs. Adding a new code also requires adding its REST Problem Details mapping.

**Why loaders and safeguards?** Flexible client selection can cause excessive SQL
or deeply nested work. Loaders control database round trips; validation limits
query shape. Alias limiting is not authentication or per-user rate limiting.
Synchronous database work in async resolvers can block the event loop for slow
queries; this teaching application follows the lab's short-query architecture.

Fresh schema validation passed: migrations `0001` then `0002`, `alembic current`
reports `0002 (head)` and `alembic check` finds no new operations. Extra checks
cover successful writes, HTTP 405 headers, batch key order/missing/duplicate keys
and eight concurrent requests with independent SQL counters.

## Verification

With the API running and seed data loaded:

```powershell
python try_errors.py
python try_graphql.py
python try_n_plus_1.py
python try_protection.py
python flood_likes.py
python measure.py
python print_schema.py
```

Full automated experiments, on a disposable lab database only (resets its data):

```powershell
python verify.py --reset-lab-data
```

`verify.py` needs this repository's Git history for the before/after checkpoints.
The provided Git bundle preserves that history if using the source archive.

## Submission

Both repositories have local commits. No GitHub push has been performed.
Create your repositories and configure their remotes before pushing:

```bash
git remote add origin YOUR_REPOSITORY_URL
git push -u origin main
```

Official implementation reference: [Strawberry schema extensions](https://beta.strawberry.rocks/docs/guides/custom-extensions).
