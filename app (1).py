import hashlib
import os
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

BASE = Path(__file__).parent
DB = BASE / "attendance_v3.db"


def connect():
    con = sqlite3.connect(DB)
    con.execute("PRAGMA foreign_keys = ON")
    return con


def run(sql, params=()):
    with closing(connect()) as con, con:
        con.execute(sql, params)


def query(sql, params=()):
    with closing(connect()) as con:
        return pd.read_sql_query(sql, con, params=params)


def hash_password(password, salt=None):
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)
    return salt.hex() + ":" + digest.hex()


def check_password(password, stored):
    salt = bytes.fromhex(stored.split(":")[0])
    return hash_password(password, salt) == stored


def setup():
    with closing(connect()) as con, con:
        con.executescript((BASE / "schema.sql").read_text())
    if query("SELECT 1 FROM teachers").empty:
        for i in range(1, 67):  # 66 sample students; password = register number
            reg = f"251AI{i:03d}"
            run("INSERT OR IGNORE INTO students VALUES (?, ?, ?, ?)",
                (reg, f"Student {i:02d}", "AI&ML", hash_password(reg)))
        run("INSERT INTO teachers VALUES (?, ?)", ("admin", hash_password("admin123")))


def login():
    st.subheader("Log in")
    role = st.radio("I am a", ["Teacher", "Student"], horizontal=True)
    with st.form("login"):
        user = st.text_input("Username" if role == "Teacher" else "Register number").strip()
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Log in"):
            sql = ("SELECT password FROM teachers WHERE username = ?" if role == "Teacher"
                   else "SELECT password FROM students WHERE reg_no = ?")
            if role == "Student":
                user = user.upper()  # accepts 251ai001 or 251AI001
            row = query(sql, (user,))
            if not row.empty and check_password(password, row.password[0]):
                st.session_state.user = (role, user)
                st.rerun()
            st.error("Wrong username or password.")


def dashboard():
    today = date.today().isoformat()
    total = query("SELECT COUNT(*) AS n FROM students").n[0]
    now = query("SELECT COUNT(DISTINCT CASE WHEN present = 1 THEN reg_no END) AS p, COUNT(DISTINCT reg_no) AS n FROM attendance WHERE day = ?", (today,))
    a, b, c = st.columns(3)
    a.metric("Students", int(total))
    b.metric("Attended today", int(now.p[0]))
    c.metric("Fully absent today", int(now.n[0] - now.p[0]))

    classes = query("""
        SELECT s.class_name AS "Class",
               ROUND(100.0 * SUM(a.present) / COUNT(*), 1) AS "Attendance %"
        FROM attendance a JOIN students s USING (reg_no)
        GROUP BY s.class_name""")
    if classes.empty:
        st.info("No attendance yet. Add students, then mark attendance.")
        return
    st.subheader("Class percentage")
    st.bar_chart(classes, x="Class", y="Attendance %")

    subjects = query("""
        SELECT sub.name AS "Subject",
               ROUND(100.0 * SUM(a.present) / COUNT(*), 1) AS "Attendance %"
        FROM attendance a JOIN subjects sub ON sub.id = a.subject_id
        GROUP BY sub.id""")
    st.subheader("Subject percentage")
    st.dataframe(subjects, hide_index=True)

    report = query("""
        SELECT s.reg_no AS "Reg no", s.name AS "Name", s.class_name AS "Class",
               SUM(a.present) AS "Present", COUNT(a.day) AS "Classes",
               ROUND(100.0 * SUM(a.present) / COUNT(a.day), 1) AS "Attendance %"
        FROM students s JOIN attendance a USING (reg_no)
        GROUP BY s.reg_no ORDER BY s.class_name, s.reg_no""")
    st.subheader("Student report")
    st.dataframe(report, hide_index=True)
    st.download_button("Download report (CSV)", report.to_csv(index=False), "attendance_report.csv")
    low = report[report["Attendance %"] < 75]
    if not low.empty:
        st.warning("Below 75%: " + ", ".join(low["Name"]))


def mark():
    classes = query("SELECT DISTINCT class_name FROM students ORDER BY class_name")
    if classes.empty:
        st.info("Add students first.")
        return
    class_name = st.selectbox("Class", classes.class_name)
    subjects = query("SELECT id, name FROM subjects ORDER BY id")
    names = dict(zip(subjects.id.tolist(), subjects.name))
    subject = st.selectbox("Subject", list(names), format_func=names.get)
    day = st.date_input("Date", date.today(), max_value=date.today()).isoformat()
    rows = query("""
        SELECT s.reg_no, s.name, COALESCE(a.present, 1) AS present
        FROM students s LEFT JOIN attendance a ON a.reg_no = s.reg_no AND a.day = ? AND a.subject_id = ?
        WHERE s.class_name = ? ORDER BY s.reg_no""", (day, subject, class_name))
    rows["present"] = rows["present"].astype(bool)
    edited = st.data_editor(
        rows, hide_index=True, disabled=["reg_no", "name"], key=f"{class_name}-{subject}-{day}",
        column_config={"reg_no": "Reg no", "name": "Name", "present": "Present"})
    if st.button("Save attendance", type="primary"):
        for r in edited.itertuples():
            run("""INSERT INTO attendance VALUES (?, ?, ?, ?)
                   ON CONFLICT(reg_no, subject_id, day) DO UPDATE SET present = excluded.present""",
                (r.reg_no, subject, day, int(r.present)))
        st.success(f"Saved. {edited.present.mean():.0%} present.")


def students():
    with st.form("add", clear_on_submit=True):
        reg = st.text_input("Register number").strip()
        name = st.text_input("Name").strip()
        class_name = st.text_input("Class (e.g. III AI&ML)").strip()
        password = st.text_input("Student password", type="password")
        if st.form_submit_button("Add student"):
            if not all([reg, name, class_name, password]):
                st.error("Fill in all four fields.")
            else:
                try:
                    run("INSERT INTO students VALUES (?, ?, ?, ?)",
                        (reg, name, class_name, hash_password(password)))
                    st.success(f"Added {name}.")
                except sqlite3.IntegrityError:
                    st.error("That register number already exists.")

    file = st.file_uploader("Upload real details (CSV: reg_no,name,class_name)", type="csv")
    replace = st.checkbox("Remove the sample students first")
    if file and st.button("Import students"):
        data = pd.read_csv(file, dtype=str, encoding="utf-8-sig").dropna()
        if not {"reg_no", "name", "class_name"} <= set(data.columns):
            st.error("The first line must be: reg_no,name,class_name")
        else:
            if replace:
                run("DELETE FROM students WHERE name LIKE 'Student __' AND reg_no LIKE '251AI0%'")
            for r in data.itertuples():
                reg = r.reg_no.strip()
                run("""INSERT INTO students VALUES (?, ?, ?, ?)
                       ON CONFLICT(reg_no) DO UPDATE SET name = excluded.name,
                       class_name = excluded.class_name""",
                    (reg, r.name.strip(), r.class_name.strip(), hash_password(reg)))
            st.success(f"Imported {len(data)} students.")

    everyone = query('SELECT reg_no AS "Reg no", name AS "Name", class_name AS "Class" FROM students')
    st.dataframe(everyone, hide_index=True)
    if not everyone.empty:
        reg = st.selectbox("Remove a student", everyone["Reg no"])
        sure = st.checkbox("Also delete their attendance records")
        if st.button("Remove student", disabled=not sure):
            run("DELETE FROM students WHERE reg_no = ?", (reg,))
            st.rerun()


def get_absentees(day):
    return query("""
        SELECT s.reg_no AS "Roll no", s.name AS "Name", s.class_name AS "Class",
               GROUP_CONCAT(sub.name, ', ') AS "Absent in"
        FROM attendance a JOIN students s USING (reg_no)
        JOIN subjects sub ON sub.id = a.subject_id
        WHERE a.day = ? AND a.present = 0
        GROUP BY s.reg_no ORDER BY s.reg_no""", (day,))


def absentees():
    day = st.date_input("Date", date.today(), key="abs_day").isoformat()
    if query("SELECT 1 FROM attendance WHERE day = ?", (day,)).empty:
        st.info("No attendance marked on this date.")
        return
    rows = get_absentees(day)
    st.metric("Absentees", len(rows))
    st.dataframe(rows, hide_index=True)
    st.download_button("Download list (CSV)", rows.to_csv(index=False), f"absentees_{day}.csv")


def statements():
    start = st.date_input("From", date.today().replace(day=1)).isoformat()
    end = st.date_input("To", date.today()).isoformat()
    regs = query("SELECT reg_no FROM students ORDER BY reg_no").reg_no.tolist()
    reg = st.selectbox("Student", ["All students"] + regs)
    rows = query("""
        SELECT s.reg_no AS "Roll no", s.name AS "Name", sub.name AS "Subject",
               SUM(a.present) AS "Present", COUNT(*) - SUM(a.present) AS "Absent",
               ROUND(100.0 * SUM(a.present) / COUNT(*), 1) AS "Attendance %"
        FROM attendance a JOIN students s USING (reg_no)
        JOIN subjects sub ON sub.id = a.subject_id
        WHERE a.day BETWEEN ? AND ? AND (? = 'All students' OR s.reg_no = ?)
        GROUP BY s.reg_no, sub.id ORDER BY s.reg_no, sub.id""", (start, end, reg, reg))
    if rows.empty:
        st.info("No attendance in this period.")
        return
    st.dataframe(rows, hide_index=True)
    st.download_button("Download statement (CSV)", rows.to_csv(index=False), f"statement_{start}_to_{end}.csv")


def alerts():
    kind = st.radio("Alert type", ["Absent on a date", "Below 75%"])
    if kind == "Below 75%":
        rows = query("""SELECT reg_no, ROUND(100.0 * SUM(present) / COUNT(*), 1) AS pct
            FROM attendance GROUP BY reg_no HAVING SUM(present) * 100 < 75 * COUNT(*)""")
        messages = [(r.reg_no, f"Your attendance is {r.pct}%, below 75% (as of {date.today()}).")
                    for r in rows.itertuples()]
    else:
        day = st.date_input("Date", date.today(), key="alert_day").isoformat()
        rows = get_absentees(day)
        messages = [(reg, f"You were absent on {day}: {subjects}.")
                    for reg, subjects in zip(rows["Roll no"], rows["Absent in"])]
    if not messages:
        st.info("No students to alert.")
        return
    text = "Attendance alert\n" + "\n".join(f"{reg}: {msg}" for reg, msg in messages)
    st.dataframe(pd.DataFrame(messages, columns=["Roll no", "Message"]), hide_index=True)
    if st.button("Send to student logins", type="primary"):
        for reg, message in messages:
            run("INSERT OR IGNORE INTO alerts VALUES (?, ?, ?)", (reg, date.today().isoformat(), message))
        st.success(f"Sent {len(messages)} alerts.")
    st.text_area("Message to copy and send on WhatsApp or SMS", text, height=200)


def student_view(reg):
    me = query("SELECT name, class_name FROM students WHERE reg_no = ?", (reg,))
    st.subheader(f"{me.name[0]}, {me.class_name[0]}")
    for a in query("SELECT day, message FROM alerts WHERE reg_no = ? ORDER BY day DESC LIMIT 5", (reg,)).itertuples():
        st.error(f"{a.day}: {a.message}")
    days = query("""SELECT a.day AS "Date", sub.name AS "Subject", a.present
        FROM attendance a JOIN subjects sub ON sub.id = a.subject_id
        WHERE a.reg_no = ? ORDER BY a.day DESC, sub.id""", (reg,))
    if days.empty:
        st.info("No attendance marked yet.")
        return
    percent = 100 * days.present.mean()
    st.metric("Your attendance", f"{percent:.1f}%")
    st.progress(int(percent))
    if percent < 75:
        st.warning("You are below 75%.")
    by_subject = (days.groupby("Subject")["present"].mean() * 100).round(1)
    st.dataframe(by_subject.rename("Attendance %").reset_index(), hide_index=True)
    days["Status"] = days.pop("present").map({1: "Present", 0: "Absent"})
    st.dataframe(days, hide_index=True)


st.set_page_config(page_title="Smart Attendance", page_icon="✅")
st.title("Smart Attendance Management System")
setup()

if "user" not in st.session_state:
    login()
else:
    role, username = st.session_state.user
    if st.sidebar.button("Log out"):
        del st.session_state.user
        st.rerun()
    if role == "Student":
        student_view(username)
    else:
        page = st.sidebar.radio("Menu", ["Dashboard", "Mark attendance", "Absentees", "Statements", "Alerts", "Students"])
        {"Dashboard": dashboard, "Mark attendance": mark,
         "Absentees": absentees, "Statements": statements, "Alerts": alerts,
         "Students": students}[page]()
