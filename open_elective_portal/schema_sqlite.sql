-- Open Elective Selection Management System (OE-I), AY 2026-27
-- SQLite 3.24+ Compatible Normalized Schema

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS academic_sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_name TEXT NOT NULL UNIQUE,
  is_current INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS departments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  short_label TEXT NOT NULL,
  name TEXT NOT NULL UNIQUE,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  roll_number TEXT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'student' CHECK (role IN ('student', 'admin', 'faculty')),
  department_id INTEGER NULL REFERENCES departments(id) ON UPDATE CASCADE ON DELETE SET NULL,
  mdm TEXT NOT NULL DEFAULT 'None',
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_users_role_dept ON users (role, department_id);

CREATE TABLE IF NOT EXISTS electives (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON UPDATE CASCADE ON DELETE RESTRICT,
  department_id INTEGER NOT NULL REFERENCES departments(id) ON UPDATE CASCADE ON DELETE RESTRICT,
  course_code TEXT NOT NULL,
  title TEXT NOT NULL,
  intake INTEGER NOT NULL CHECK (intake > 0),
  is_active INTEGER NOT NULL DEFAULT 1,
  mdm_restricted_track TEXT NULL,
  mdm_future_restriction TEXT NULL,
  mdm_enforcement_enabled INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (session_id, title),
  UNIQUE (session_id, course_code)
);

CREATE INDEX IF NOT EXISTS idx_electives_session_active ON electives (session_id, is_active);

CREATE TABLE IF NOT EXISTS eligibility (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  elective_id INTEGER NOT NULL REFERENCES electives(id) ON UPDATE CASCADE ON DELETE CASCADE,
  department_id INTEGER NOT NULL REFERENCES departments(id) ON UPDATE CASCADE ON DELETE CASCADE,
  is_valid INTEGER NOT NULL DEFAULT 1,
  note TEXT NULL,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (elective_id, department_id)
);

CREATE INDEX IF NOT EXISTS idx_eligibility_lookup ON eligibility (department_id, elective_id, is_valid);

CREATE TABLE IF NOT EXISTS selections (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON UPDATE CASCADE ON DELETE RESTRICT,
  student_id INTEGER NOT NULL REFERENCES users(id) ON UPDATE CASCADE ON DELETE CASCADE,
  elective_id INTEGER NOT NULL REFERENCES electives(id) ON UPDATE CASCADE ON DELETE RESTRICT,
  selected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_by INTEGER NULL REFERENCES users(id) ON UPDATE CASCADE ON DELETE SET NULL,
  UNIQUE (session_id, student_id)
);

CREATE INDEX IF NOT EXISTS idx_selections_elective ON selections (session_id, elective_id);

CREATE TABLE IF NOT EXISTS faculty_profiles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON UPDATE CASCADE ON DELETE CASCADE,
  employee_code TEXT NOT NULL UNIQUE,
  department_id INTEGER NOT NULL REFERENCES departments(id) ON UPDATE CASCADE ON DELETE RESTRICT,
  designation TEXT NOT NULL DEFAULT 'Assistant Professor',
  assigned_elective_id INTEGER NULL REFERENCES electives(id) ON UPDATE CASCADE ON DELETE SET NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS selection_settings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id INTEGER NOT NULL UNIQUE REFERENCES academic_sessions(id) ON UPDATE CASCADE ON DELETE CASCADE,
  opens_at DATETIME NOT NULL,
  closes_at DATETIME NOT NULL,
  is_selection_open INTEGER NOT NULL DEFAULT 1,
  mdm_future_policy_note TEXT NULL,
  updated_by INTEGER NULL REFERENCES users(id) ON UPDATE CASCADE ON DELETE SET NULL,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS selection_audit_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON UPDATE CASCADE ON DELETE RESTRICT,
  student_id INTEGER NOT NULL REFERENCES users(id) ON UPDATE CASCADE ON DELETE CASCADE,
  old_elective_id INTEGER NULL REFERENCES electives(id) ON UPDATE CASCADE ON DELETE SET NULL,
  new_elective_id INTEGER NULL REFERENCES electives(id) ON UPDATE CASCADE ON DELETE SET NULL,
  changed_by INTEGER NOT NULL REFERENCES users(id) ON UPDATE CASCADE ON DELETE RESTRICT,
  action_type TEXT NOT NULL CHECK (action_type IN ('CREATE', 'ADMIN_UPDATE', 'ADMIN_REVOKE')),
  reason TEXT NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_audit_student_time ON selection_audit_logs (student_id, created_at);

-- Seed AY 2026-27
INSERT INTO academic_sessions (session_name, is_current)
VALUES ('2026-27', 1)
ON CONFLICT(session_name) DO UPDATE SET is_current = excluded.is_current;

INSERT INTO departments (code, short_label, name, is_active) VALUES
  ('AIDS', 'AIDS', 'CSE - Artificial and Data Science Engineering', 1),
  ('Civil', 'Civil', 'Civil Engineering', 1),
  ('Chem', 'Chem', 'Chemical Engineering', 1),
  ('CSE', 'CSE', 'Computer Science and Engineering', 1),
  ('ECE', 'ECE', 'Electrical and Computer Engineering', 1),
  ('ECS', 'ECS', 'Electronics and Computer Science Engineering', 1),
  ('E&TC', 'EnTC', 'Electronics and Telecommunication Engineering', 1),
  ('Instru', 'Instru', 'Instrumentation and Control Engineering', 1),
  ('Mech', 'Mech', 'Mechanical Engineering', 1)
ON CONFLICT(code) DO UPDATE SET
  short_label = excluded.short_label,
  name = excluded.name;

INSERT INTO electives (
  session_id, department_id, course_code, title, intake, is_active,
  mdm_restricted_track, mdm_future_restriction, mdm_enforcement_enabled
)
SELECT
  s.id, d.id, v.course_code, v.title, v.intake, 1, v.mdm_track, v.mdm_note, 1
FROM academic_sessions s
JOIN (
  SELECT 'AIDS' AS dept_code, 'OE1-AIDS' AS course_code, 'Prompt Engineering' AS title, 75 AS intake, 'Artificial Intelligence' AS mdm_track, 'Invalid for Artificial Intelligence MDM' AS mdm_note
  UNION ALL SELECT 'Civil', 'OE1-CIV', 'Disaster Management', 150, NULL, NULL
  UNION ALL SELECT 'Chem', 'OE1-CHE', 'Introduction to AI in Process Industry', 75, NULL, NULL
  UNION ALL SELECT 'CSE', 'OE1-CSE', 'Information Security', 150, 'Cyber Security', 'Invalid for Cyber Security MDM'
  UNION ALL SELECT 'ECE', 'OE1-ECE', 'Sustainable Power Generation', 75, NULL, NULL
  UNION ALL SELECT 'ECS', 'OE1-ECS', 'Intellectual Property Rights', 150, NULL, NULL
  UNION ALL SELECT 'E&TC', 'OE1-ENTC', 'Digital Marketing', 75, NULL, NULL
  UNION ALL SELECT 'Instru', 'OE1-INST', 'Industrial Economics', 75, NULL, NULL
  UNION ALL SELECT 'Mech', 'OE1-MECH', 'Industrial Safety', 150, NULL, NULL
) v
JOIN departments d ON d.code = v.dept_code
WHERE s.session_name = '2026-27'
ON CONFLICT(session_id, course_code) DO UPDATE SET
  intake = excluded.intake,
  mdm_restricted_track = excluded.mdm_restricted_track,
  mdm_future_restriction = excluded.mdm_future_restriction,
  mdm_enforcement_enabled = excluded.mdm_enforcement_enabled;

INSERT INTO eligibility (elective_id, department_id, is_valid, note)
SELECT
  e.id,
  d.id,
  CASE
    WHEN e.title = 'Prompt Engineering' AND d.code = 'AIDS' THEN 0
    WHEN e.title = 'Disaster Management' AND d.code = 'Civil' THEN 0
    WHEN e.title = 'Information Security' AND d.code = 'CSE' THEN 0
    WHEN e.title = 'Sustainable Power Generation' AND d.code = 'ECE' THEN 0
    WHEN e.title = 'Industrial Economics' AND d.code = 'Instru' THEN 0
    WHEN e.title = 'Industrial Safety' AND d.code = 'Mech' THEN 0
    ELSE 1
  END,
  CASE
    WHEN (e.title = 'Prompt Engineering' AND d.code = 'AIDS')
      OR (e.title = 'Disaster Management' AND d.code = 'Civil')
      OR (e.title = 'Information Security' AND d.code = 'CSE')
      OR (e.title = 'Sustainable Power Generation' AND d.code = 'ECE')
      OR (e.title = 'Industrial Economics' AND d.code = 'Instru')
      OR (e.title = 'Industrial Safety' AND d.code = 'Mech')
    THEN 'Home branch restriction per OE-I AY 2026-27 matrix'
    ELSE 'Eligible per OE-I AY 2026-27 matrix'
  END
FROM electives e
JOIN academic_sessions s ON s.id = e.session_id AND s.session_name = '2026-27'
CROSS JOIN departments d
WHERE d.is_active = 1
ON CONFLICT(elective_id, department_id) DO UPDATE SET
  is_valid = excluded.is_valid,
  note = excluded.note;

INSERT INTO selection_settings (session_id, opens_at, closes_at, is_selection_open, mdm_future_policy_note)
SELECT
  id,
  '2026-01-01 00:00:00',
  '2027-06-30 23:59:59',
  1,
  'MDM restrictions (AI for Prompt Engineering and Cyber Security for Information Security) are enforced for students and configurable by Admin.'
FROM academic_sessions
WHERE session_name = '2026-27'
ON CONFLICT(session_id) DO UPDATE SET
  mdm_future_policy_note = excluded.mdm_future_policy_note;
