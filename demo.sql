-- Run in pgAdmin Query Tool connected to course_catalog.
SELECT current_database(), current_user;

-- Lab 6: the original data and the many-to-many relationship.
SELECT * FROM courses ORDER BY id;
SELECT * FROM students ORDER BY id;
SELECT e.id, s.name AS student, c.title AS course, e.enrolled_at
FROM enrollments e
JOIN students s ON s.id = e.student_id
JOIN courses c ON c.id = e.course_id
ORDER BY e.id;

-- Include courses that have no enrollments.
SELECT c.id, count(e.id) AS enrolled
FROM courses c LEFT JOIN enrollments e ON e.course_id = c.id
GROUP BY c.id ORDER BY enrolled DESC, c.id;

-- Lab 7: migration state and the added column.
SELECT * FROM alembic_version;
SELECT id, is_elective, level FROM courses ORDER BY id;

-- Constraints and indexes are still present after the migration.
SELECT conname, pg_get_constraintdef(oid) AS definition
FROM pg_constraint
WHERE conrelid IN ('courses'::regclass, 'students'::regclass, 'enrollments'::regclass)
ORDER BY conname;
SELECT tablename, indexname, indexdef FROM pg_indexes
WHERE schemaname = 'public' ORDER BY tablename, indexname;
