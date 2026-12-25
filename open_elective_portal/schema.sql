-- Open Elective Selection Management System (OE-I), AY 2026-27
-- MySQL 8.0 / MariaDB 10.4+ Compatible Normalized Schema

CREATE DATABASE IF NOT EXISTS open_elective_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE open_elective_db;

-- 1. Academic Sessions
CREATE TABLE IF NOT EXISTS academic_sessions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  session_name VARCHAR(20) NOT NULL UNIQUE,
  is_current TINYINT(1) NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 2. Departments (9 Engineering Branches)
CREATE TABLE IF NOT EXISTS departments (
  id INT AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(20) NOT NULL UNIQUE,
  short_label VARCHAR(20) NOT NULL,
  name VARCHAR(150) NOT NULL UNIQUE,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 3. Users (Students, Admins, Faculty)
CREATE TABLE IF NOT EXISTS users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  full_name VARCHAR(120) NOT NULL,
  email VARCHAR(150) NOT NULL UNIQUE,
  roll_number VARCHAR(40) NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('student', 'admin', 'faculty') NOT NULL DEFAULT 'student',
  department_id INT NULL,
  mdm VARCHAR(60) NOT NULL DEFAULT 'None',
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_users_department
    FOREIGN KEY (department_id) REFERENCES departments(id)
    ON UPDATE CASCADE ON DELETE SET NULL,
  INDEX idx_users_role_dept (role, department_id)
) ENGINE=InnoDB;

-- 4. Electives
CREATE TABLE IF NOT EXISTS electives (
  id INT AUTO_INCREMENT PRIMARY KEY,
  session_id INT NOT NULL,
  department_id INT NOT NULL,
  course_code VARCHAR(30) NOT NULL,
  title VARCHAR(180) NOT NULL,
  intake INT NOT NULL,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  mdm_restricted_track VARCHAR(60) NULL,
  mdm_future_restriction VARCHAR(120) NULL,
  mdm_enforcement_enabled TINYINT(1) NOT NULL DEFAULT 1,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT chk_electives_intake CHECK (intake > 0),
  CONSTRAINT uq_electives_session_title UNIQUE (session_id, title),
  CONSTRAINT uq_electives_session_code UNIQUE (session_id, course_code),
  CONSTRAINT fk_electives_session
    FOREIGN KEY (session_id) REFERENCES academic_sessions(id)
    ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_electives_department
    FOREIGN KEY (department_id) REFERENCES departments(id)
    ON UPDATE CASCADE ON DELETE RESTRICT,
  INDEX idx_electives_session_active (session_id, is_active)
) ENGINE=InnoDB;

-- 5. Eligibility Matrix (Dynamic Branch x Elective Valid/Invalid Rules)
CREATE TABLE IF NOT EXISTS eligibility (
  id INT AUTO_INCREMENT PRIMARY KEY,
  elective_id INT NOT NULL,
  department_id INT NOT NULL,
  is_valid TINYINT(1) NOT NULL DEFAULT 1,
  note VARCHAR(255) NULL,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT uq_eligibility_pair UNIQUE (elective_id, department_id),
  CONSTRAINT fk_eligibility_elective
    FOREIGN KEY (elective_id) REFERENCES electives(id)
    ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_eligibility_department
    FOREIGN KEY (department_id) REFERENCES departments(id)
    ON UPDATE CASCADE ON DELETE CASCADE,
  INDEX idx_eligibility_lookup (department_id, elective_id, is_valid)
) ENGINE=InnoDB;

-- 6. Student Elective Selections (One Selection Per Student Per Session)
CREATE TABLE IF NOT EXISTS selections (
  id INT AUTO_INCREMENT PRIMARY KEY,
  session_id INT NOT NULL,
  student_id INT NOT NULL,
  elective_id INT NOT NULL,
  selected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  updated_by INT NULL,
  CONSTRAINT uq_selections_student_session UNIQUE (session_id, student_id),
  CONSTRAINT fk_selections_session
    FOREIGN KEY (session_id) REFERENCES academic_sessions(id)
    ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_selections_student
    FOREIGN KEY (student_id) REFERENCES users(id)
    ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_selections_elective
    FOREIGN KEY (elective_id) REFERENCES electives(id)
    ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_selections_updated_by
    FOREIGN KEY (updated_by) REFERENCES users(id)
    ON UPDATE CASCADE ON DELETE SET NULL,
  INDEX idx_selections_elective (session_id, elective_id)
) ENGINE=InnoDB;

-- 7. Faculty Profiles
CREATE TABLE IF NOT EXISTS faculty_profiles (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL UNIQUE,
  employee_code VARCHAR(40) NOT NULL UNIQUE,
  department_id INT NOT NULL,
  designation VARCHAR(100) NOT NULL DEFAULT 'Assistant Professor',
  assigned_elective_id INT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_faculty_user
    FOREIGN KEY (user_id) REFERENCES users(id)
    ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_faculty_department
    FOREIGN KEY (department_id) REFERENCES departments(id)
    ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_faculty_elective
    FOREIGN KEY (assigned_elective_id) REFERENCES electives(id)
    ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;

-- 8. Selection Window & Global Settings
CREATE TABLE IF NOT EXISTS selection_settings (
  id INT AUTO_INCREMENT PRIMARY KEY,
  session_id INT NOT NULL UNIQUE,
  opens_at DATETIME NOT NULL,
  closes_at DATETIME NOT NULL,
  is_selection_open TINYINT(1) NOT NULL DEFAULT 1,
  mdm_future_policy_note VARCHAR(255) NULL,
  updated_by INT NULL,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_settings_session
    FOREIGN KEY (session_id) REFERENCES academic_sessions(id)
    ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_settings_updated_by
    FOREIGN KEY (updated_by) REFERENCES users(id)
    ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;

-- 9. Selection Audit Logs (Admin Corrections & Tracking)
CREATE TABLE IF NOT EXISTS selection_audit_logs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  session_id INT NOT NULL,
  student_id INT NOT NULL,
  old_elective_id INT NULL,
  new_elective_id INT NULL,
  changed_by INT NOT NULL,
  action_type ENUM('CREATE', 'ADMIN_UPDATE', 'ADMIN_REVOKE') NOT NULL,
  reason VARCHAR(255) NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_audit_session
    FOREIGN KEY (session_id) REFERENCES academic_sessions(id)
    ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_audit_student
    FOREIGN KEY (student_id) REFERENCES users(id)
    ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_audit_old_elective
    FOREIGN KEY (old_elective_id) REFERENCES electives(id)
    ON UPDATE CASCADE ON DELETE SET NULL,
  CONSTRAINT fk_audit_new_elective
    FOREIGN KEY (new_elective_id) REFERENCES electives(id)
    ON UPDATE CASCADE ON DELETE SET NULL,
  CONSTRAINT fk_audit_changed_by
    FOREIGN KEY (changed_by) REFERENCES users(id)
    ON UPDATE CASCADE ON DELETE RESTRICT,
  INDEX idx_audit_student_time (student_id, created_at)
) ENGINE=InnoDB;

-- =====================================================================
-- Seed Official Data: Academic Year 2026-27 (OE-I)
-- =====================================================================

INSERT INTO academic_sessions (session_name, is_current)
VALUES ('2026-27', 1)
ON DUPLICATE KEY UPDATE is_current = VALUES(is_current);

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
ON DUPLICATE KEY UPDATE
  short_label = VALUES(short_label),
  name = VALUES(name);

INSERT INTO electives (
  session_id, department_id, course_code, title, intake, is_active,
  mdm_restricted_track, mdm_future_restriction, mdm_enforcement_enabled
)
SELECT
  s.id,
  d.id,
  v.course_code,
  v.title,
  v.intake,
  1,
  v.mdm_track,
  v.mdm_note,
  1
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
ON DUPLICATE KEY UPDATE
  intake = VALUES(intake),
  mdm_restricted_track = VALUES(mdm_restricted_track),
  mdm_future_restriction = VALUES(mdm_future_restriction),
  mdm_enforcement_enabled = VALUES(mdm_enforcement_enabled);

-- Populate 9x9 Compact Valid/Invalid Matrix
INSERT INTO eligibility (elective_id, department_id, is_valid, note)
SELECT
  e.id AS elective_id,
  d.id AS department_id,
  CASE
    WHEN e.title = 'Prompt Engineering' AND d.code = 'AIDS' THEN 0
    WHEN e.title = 'Disaster Management' AND d.code = 'Civil' THEN 0
    WHEN e.title = 'Information Security' AND d.code = 'CSE' THEN 0
    WHEN e.title = 'Sustainable Power Generation' AND d.code = 'ECE' THEN 0
    WHEN e.title = 'Industrial Economics' AND d.code = 'Instru' THEN 0
    WHEN e.title = 'Industrial Safety' AND d.code = 'Mech' THEN 0
    ELSE 1
  END AS is_valid,
  CASE
    WHEN (e.title = 'Prompt Engineering' AND d.code = 'AIDS')
      OR (e.title = 'Disaster Management' AND d.code = 'Civil')
      OR (e.title = 'Information Security' AND d.code = 'CSE')
      OR (e.title = 'Sustainable Power Generation' AND d.code = 'ECE')
      OR (e.title = 'Industrial Economics' AND d.code = 'Instru')
      OR (e.title = 'Industrial Safety' AND d.code = 'Mech')
    THEN 'Home branch restriction per OE-I AY 2026-27 matrix'
    ELSE 'Eligible per OE-I AY 2026-27 matrix'
  END AS note
FROM electives e
JOIN academic_sessions s ON s.id = e.session_id AND s.session_name = '2026-27'
CROSS JOIN departments d
WHERE d.is_active = 1
ON DUPLICATE KEY UPDATE
  is_valid = VALUES(is_valid),
  note = VALUES(note);

-- Default selection window covering AY 2026-27
INSERT INTO selection_settings (session_id, opens_at, closes_at, is_selection_open, mdm_future_policy_note)
SELECT
  id,
  '2026-01-01 00:00:00',
  '2027-06-30 23:59:59',
  1,
  'MDM restrictions (AI for Prompt Engineering and Cyber Security for Information Security) are stored as administrator-confirmed future configuration and do not represent engineering branches.'
FROM academic_sessions
WHERE session_name = '2026-27'
ON DUPLICATE KEY UPDATE
  mdm_future_policy_note = VALUES(mdm_future_policy_note);
