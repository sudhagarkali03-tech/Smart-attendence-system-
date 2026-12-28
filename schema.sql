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

CREATE TABLE IF NOT EXISTS attendance (
    reg_no  TEXT NOT NULL REFERENCES students(reg_no) ON DELETE CASCADE,
    day     TEXT NOT NULL,
    present INTEGER NOT NULL CHECK (present IN (0, 1)),
    PRIMARY KEY (reg_no, day)
);
