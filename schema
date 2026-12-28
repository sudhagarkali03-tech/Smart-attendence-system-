CREATE TABLE IF NOT EXISTS teachers (
    username TEXT PRIMARY KEY,
    password TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS students (
    reg_no     TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    class_name TEXT NOT NULL,
    password   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subjects (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);

INSERT OR IGNORE INTO subjects VALUES
    (1, 'Tamil'), (2, 'English'), (3, 'Python'), (4, 'Digital Banking'),
    (5, 'Design and Analysis of Algorithms'),
    (6, 'Foundations of Artificial Intelligence');

CREATE TABLE IF NOT EXISTS attendance (
    reg_no     TEXT NOT NULL REFERENCES students(reg_no) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id),
    day        TEXT NOT NULL,
    present    INTEGER NOT NULL CHECK (present IN (0, 1)),
    PRIMARY KEY (reg_no, subject_id, day)
);

CREATE TABLE IF NOT EXISTS alerts (
    reg_no  TEXT NOT NULL REFERENCES students(reg_no) ON DELETE CASCADE,
    day     TEXT NOT NULL,
    message TEXT NOT NULL,
    UNIQUE (reg_no, message)
);
