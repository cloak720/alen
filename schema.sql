-- ------------------------------------------------------------
--  SkillSwap — Student Skill Exchange Platform
--  MySQL 8.0 schema
--
--  Run with:   python init_db.py           (schema + sample data)
--  or in MySQL Workbench / CLI:  SOURCE schema.sql;
-- ------------------------------------------------------------

CREATE DATABASE IF NOT EXISTS skill_exchange
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE skill_exchange;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS messages;
DROP TABLE IF EXISTS sessions;
DROP TABLE IF EXISTS requests;
DROP TABLE IF EXISTS skills;
DROP TABLE IF EXISTS users;
SET FOREIGN_KEY_CHECKS = 1;

-- ------------------------------------------------------------
-- users
-- ------------------------------------------------------------
CREATE TABLE users (
  user_id        INT UNSIGNED  NOT NULL AUTO_INCREMENT,
  full_name      VARCHAR(100)  NOT NULL,
  email          VARCHAR(150)  NOT NULL,
  password       VARCHAR(255)  NOT NULL,
  college        VARCHAR(150)  NOT NULL,
  department     VARCHAR(100)  NOT NULL,
  bio            VARCHAR(500)  NULL,
  profile_image  VARCHAR(255)  NULL,
  created_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id),
  UNIQUE KEY uq_users_email (email),
  KEY idx_users_department (department)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- skills  (one row per skill a student TEACHES or wants to LEARN)
-- ------------------------------------------------------------
CREATE TABLE skills (
  skill_id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id            INT UNSIGNED NOT NULL,
  skill_name         VARCHAR(60)  NOT NULL,
  skill_type         ENUM('TEACH','LEARN') NOT NULL,
  proficiency_level  ENUM('Beginner','Intermediate','Advanced','Expert') NOT NULL DEFAULT 'Beginner',
  PRIMARY KEY (skill_id),
  UNIQUE KEY uq_skill_per_user (user_id, skill_name, skill_type),
  KEY idx_skills_lookup (skill_type, skill_name),
  CONSTRAINT fk_skills_user FOREIGN KEY (user_id)
    REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- requests  (a learning request from sender to receiver for one
--            of the receiver's TEACH skills)
--
--  skill_label keeps the skill name even if the skill row is later
--  removed from the teacher's profile. active_key is only filled
--  while a request is PENDING or ACCEPTED, so the unique index on it
--  blocks duplicate active requests at the database level.
-- ------------------------------------------------------------
CREATE TABLE requests (
  request_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
  sender_id     INT UNSIGNED NOT NULL,
  receiver_id   INT UNSIGNED NOT NULL,
  skill_id      INT UNSIGNED NULL,
  skill_label   VARCHAR(60)  NOT NULL,
  message       VARCHAR(600) NULL,
  proposed_at   DATETIME     NULL,
  status        ENUM('PENDING','ACCEPTED','REJECTED','CANCELLED') NOT NULL DEFAULT 'PENDING',
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  responded_at  DATETIME     NULL,
  active_key    VARCHAR(90) GENERATED ALWAYS AS (
                  CASE WHEN status IN ('PENDING','ACCEPTED')
                       THEN CONCAT(sender_id, ':', receiver_id, ':', skill_label)
                  END) STORED,
  PRIMARY KEY (request_id),
  UNIQUE KEY uq_requests_active (active_key),
  KEY idx_requests_receiver (receiver_id, status),
  KEY idx_requests_sender (sender_id, status),
  CONSTRAINT chk_requests_not_self CHECK (sender_id <> receiver_id),
  CONSTRAINT fk_requests_sender   FOREIGN KEY (sender_id)   REFERENCES users (user_id),
  CONSTRAINT fk_requests_receiver FOREIGN KEY (receiver_id) REFERENCES users (user_id),
  CONSTRAINT fk_requests_skill    FOREIGN KEY (skill_id)    REFERENCES skills (skill_id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- sessions  (scheduled learning sessions for an accepted request)
-- ------------------------------------------------------------
CREATE TABLE sessions (
  session_id        INT UNSIGNED NOT NULL AUTO_INCREMENT,
  request_id        INT UNSIGNED NOT NULL,
  created_by        INT UNSIGNED NOT NULL,
  topic             VARCHAR(150) NOT NULL,
  scheduled_at      DATETIME     NOT NULL,
  duration_minutes  SMALLINT UNSIGNED NOT NULL DEFAULT 60,
  mode              ENUM('Online','In person') NOT NULL DEFAULT 'Online',
  location          VARCHAR(200) NULL,
  status            ENUM('SCHEDULED','COMPLETED','CANCELLED') NOT NULL DEFAULT 'SCHEDULED',
  completed_at      DATETIME     NULL,
  created_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (session_id),
  KEY idx_sessions_request (request_id, status),
  KEY idx_sessions_time (scheduled_at),
  CONSTRAINT chk_sessions_duration CHECK (duration_minutes BETWEEN 15 AND 240),
  CONSTRAINT fk_sessions_request FOREIGN KEY (request_id)
    REFERENCES requests (request_id) ON DELETE CASCADE,
  CONSTRAINT fk_sessions_creator FOREIGN KEY (created_by) REFERENCES users (user_id)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- reviews  (one review per reviewer per session)
-- ------------------------------------------------------------
CREATE TABLE reviews (
  review_id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  session_id        INT UNSIGNED NOT NULL,
  reviewer_id       INT UNSIGNED NOT NULL,
  reviewed_user_id  INT UNSIGNED NOT NULL,
  rating            TINYINT UNSIGNED NOT NULL,
  feedback          VARCHAR(800) NULL,
  created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (review_id),
  UNIQUE KEY uq_review_once (session_id, reviewer_id),
  KEY idx_reviews_reviewed (reviewed_user_id),
  CONSTRAINT chk_reviews_rating   CHECK (rating BETWEEN 1 AND 5),
  CONSTRAINT chk_reviews_not_self CHECK (reviewer_id <> reviewed_user_id),
  CONSTRAINT fk_reviews_session  FOREIGN KEY (session_id)       REFERENCES sessions (session_id),
  CONSTRAINT fk_reviews_reviewer FOREIGN KEY (reviewer_id)      REFERENCES users (user_id),
  CONSTRAINT fk_reviews_reviewed FOREIGN KEY (reviewed_user_id) REFERENCES users (user_id)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- messages  (private chat, scoped to an accepted request)
-- ------------------------------------------------------------
CREATE TABLE messages (
  message_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
  request_id    INT UNSIGNED NOT NULL,
  sender_id     INT UNSIGNED NOT NULL,
  message_text  VARCHAR(2000) NOT NULL,
  sent_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  is_read       TINYINT(1) NOT NULL DEFAULT 0,
  PRIMARY KEY (message_id),
  KEY idx_messages_thread (request_id, message_id),
  KEY idx_messages_unread (request_id, is_read),
  CONSTRAINT fk_messages_request FOREIGN KEY (request_id)
    REFERENCES requests (request_id) ON DELETE CASCADE,
  CONSTRAINT fk_messages_sender FOREIGN KEY (sender_id) REFERENCES users (user_id)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- Integrity triggers
-- These repeat the application's checks inside the database, so the
-- rules hold even for rows inserted from Workbench or another client.
-- ------------------------------------------------------------
DROP TRIGGER IF EXISTS trg_requests_before_insert;
DROP TRIGGER IF EXISTS trg_sessions_before_insert;
DROP TRIGGER IF EXISTS trg_messages_before_insert;
DROP TRIGGER IF EXISTS trg_reviews_before_insert;

DELIMITER $$

-- A request must target a TEACH skill owned by the receiver.
CREATE TRIGGER trg_requests_before_insert
BEFORE INSERT ON requests
FOR EACH ROW
BEGIN
  DECLARE owner_id INT UNSIGNED;
  DECLARE kind VARCHAR(5);
  IF NEW.skill_id IS NOT NULL THEN
    SELECT user_id, skill_type INTO owner_id, kind
      FROM skills WHERE skill_id = NEW.skill_id;
    IF owner_id IS NULL OR owner_id <> NEW.receiver_id OR kind <> 'TEACH' THEN
      SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'The requested skill is not taught by the receiver';
    END IF;
  END IF;
END$$

-- Sessions can only be scheduled for accepted requests.
CREATE TRIGGER trg_sessions_before_insert
BEFORE INSERT ON sessions
FOR EACH ROW
BEGIN
  DECLARE req_status VARCHAR(10);
  DECLARE s_id INT UNSIGNED;
  DECLARE r_id INT UNSIGNED;
  SELECT status, sender_id, receiver_id INTO req_status, s_id, r_id
    FROM requests WHERE request_id = NEW.request_id;
  IF req_status IS NULL OR req_status <> 'ACCEPTED' THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Sessions need an accepted request';
  END IF;
  IF NEW.created_by <> s_id AND NEW.created_by <> r_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Only participants can schedule a session';
  END IF;
END$$

-- Only the two participants of an accepted request may chat.
CREATE TRIGGER trg_messages_before_insert
BEFORE INSERT ON messages
FOR EACH ROW
BEGIN
  DECLARE req_status VARCHAR(10);
  DECLARE s_id INT UNSIGNED;
  DECLARE r_id INT UNSIGNED;
  SELECT status, sender_id, receiver_id INTO req_status, s_id, r_id
    FROM requests WHERE request_id = NEW.request_id;
  IF req_status IS NULL OR req_status <> 'ACCEPTED' THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Chat is only open for accepted requests';
  END IF;
  IF NEW.sender_id <> s_id AND NEW.sender_id <> r_id THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Sender is not part of this exchange';
  END IF;
END$$

-- Reviews: session must be completed, and reviewer / reviewed user
-- must be the two people who took part in it.
CREATE TRIGGER trg_reviews_before_insert
BEFORE INSERT ON reviews
FOR EACH ROW
BEGIN
  DECLARE sess_status VARCHAR(10);
  DECLARE s_id INT UNSIGNED;
  DECLARE r_id INT UNSIGNED;
  SELECT se.status, rq.sender_id, rq.receiver_id INTO sess_status, s_id, r_id
    FROM sessions se
    JOIN requests rq ON rq.request_id = se.request_id
   WHERE se.session_id = NEW.session_id;
  IF sess_status IS NULL OR sess_status <> 'COMPLETED' THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Only completed sessions can be reviewed';
  END IF;
  IF NOT ((NEW.reviewer_id = s_id AND NEW.reviewed_user_id = r_id)
       OR (NEW.reviewer_id = r_id AND NEW.reviewed_user_id = s_id)) THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Reviewer did not take part in this session';
  END IF;
END$$

DELIMITER ;
