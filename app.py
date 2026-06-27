from flask import Flask, render_template, request, redirect, session
from db import db
from models import Student
import config
import subprocess
import pandas as pd
import os
from datetime import datetime

app = Flask(__name__)
app.config.from_object(config)

db.init_app(app)
app.secret_key = "secret123"


# ✅ -------- NEW FUNCTION (ABSENT MARKING) --------
def mark_absentees():
    import csv

    file = "attendance/attendance.csv"
    today = datetime.now().strftime("%Y-%m-%d")

    if not os.path.exists(file):
        return

    present_students = set()

    try:
        df = pd.read_csv(file, on_bad_lines='skip')

        if "Name" not in df.columns:
            df.columns = ["Name", "Date", "Period", "Time"][:len(df.columns)]

        df["Name"] = df["Name"].astype(str).str.strip()
        df["Date"] = pd.to_datetime(df["Date"], errors='coerce')
        df = df.dropna()

        today_df = df[df["Date"].dt.strftime("%Y-%m-%d") == today]

        present_students = set(today_df["Name"])

    except:
        return

    # GET ALL STUDENTS FROM DB
    all_students = Student.query.all()

    with open(file, "a", newline="") as f:
        writer = csv.writer(f)

        for s in all_students:
            name = s.name.strip()

            if name not in present_students:
                writer.writerow([name, today, "Absent"])


# -------- LOGIN --------
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if username == "admin" and password == "admin123":
            session['user'] = username
            return redirect('/dashboard')
        else:
            return "Invalid Login ❌"

    return render_template('login.html')


# -------- DASHBOARD --------
@app.route('/dashboard')
def dashboard():

    if 'user' not in session:
        return redirect('/')

    file = "attendance/attendance.csv"
    students_file = "students/students.csv"

    names = []
    percentages = []
    today_data = []

    total_students = 0
    present_today = 0
    absent_today = 0

    # If attendance file not exists
    if not os.path.exists(file) or os.path.getsize(file) == 0:

        # Get total registered students
        if os.path.exists(students_file) and os.path.getsize(students_file) > 0:

            students_df = pd.read_csv(
                students_file,
                on_bad_lines='skip'
            )

            # Remove empty rows
            students_df = students_df.dropna(how='all')

            # Count total students
            total_students = students_df.shape[0]

        return render_template(
            "dashboard.html",
            names=[],
            percentages=[],
            total_students=total_students,
            present_today=0,
            absent_today=total_students,
            today_data=[]
        )

    # Read attendance file
    df = pd.read_csv(file, on_bad_lines='skip')

    # Create Status column if not exists
    if "Status" not in df.columns:
        df["Status"] = "Present"

    # Clean data
    df["Name"] = df["Name"].astype(str).str.strip()

    df["Date"] = pd.to_datetime(
        df["Date"],
        errors='coerce'
    )

    df = df.dropna()

    today = datetime.now().strftime("%Y-%m-%d")

    # Today's attendance
    today_df = df[
        df["Date"].dt.strftime("%Y-%m-%d") == today
    ]

    # Remove duplicate attendance
    today_df = today_df.drop_duplicates(
        subset=["Name"],
        keep='last'
    )

    # Total registered students
    if os.path.exists(students_file) and os.path.getsize(students_file) > 0:

        students_df = pd.read_csv(
            students_file,
            on_bad_lines='skip'
        )

        # Remove empty rows
        students_df = students_df.dropna(how='all')

        # Count total students
        total_students = students_df.shape[0]

    else:
        total_students = len(df["Name"].unique())

    # Present count
    present_today = len(
        today_df[today_df["Status"] == "Present"]
    )

    # Absent count
    absent_today = total_students - present_today

    # Today's attendance data
    for _, row in today_df.iterrows():

        today_data.append({
            "name": row["Name"],
            "status": row["Status"]
        })

    # Monthly attendance %
    current_month = datetime.now().month

    monthly_df = df[
        df["Date"].dt.month == current_month
    ]

    total_days = monthly_df["Date"].dt.date.nunique()

    monthly_days = monthly_df[
        monthly_df["Status"] == "Present"
    ].groupby("Name")["Date"].nunique()

    students = df["Name"].unique()

    for name in students:

        present_days = monthly_days.get(name, 0)

        percentage = round(
            (present_days / total_days) * 100,
            2
        ) if total_days > 0 else 0

        names.append(name)
        percentages.append(percentage)

    return render_template(
        "dashboard.html",
        names=names,
        percentages=percentages,
        total_students=total_students,
        present_today=present_today,
        absent_today=absent_today,
        today_data=today_data
    )   

# -------- START ATTENDANCE --------
@app.route('/start')
def start():
    if 'user' not in session:
        return redirect('/')

    subprocess.run(["python", "recognize_faces.py"])

    # ✅ ONLY ADDED LINE
    with app.app_context():
        mark_absentees()

    return redirect('/dashboard')


# -------- REGISTER STUDENT --------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user' not in session:
        return redirect('/')

    if request.method == 'POST':
        name = request.form['name']

        existing = Student.query.filter_by(name=name).first()
        if existing:
            return f"{name} already registered ❌"

        student = Student(name=name)
        db.session.add(student)
        db.session.commit()

        subprocess.run(["python", "capture_faces.py", name])
        subprocess.run(["python", "train_model.py"])

        return "Student Registered Successfully ✅"

    return render_template('register.html')


# -------- STUDENT LIST --------
@app.route('/students')
def students():
    if 'user' not in session:
        return redirect('/')

    file = "attendance/attendance.csv"

    attendance_map = {}

    if os.path.exists(file) and os.path.getsize(file) > 0:
        df = pd.read_csv(file, on_bad_lines='skip')

        if "Name" not in df.columns:
            df.columns = ["Name", "Date", "Period", "Time"][:len(df.columns)]

        df["Name"] = df["Name"].astype(str).str.strip()
        df["Date"] = pd.to_datetime(df["Date"], errors='coerce')
        df = df.dropna()

        current_month = datetime.now().month
        monthly_df = df[df["Date"].dt.month == current_month]

        if monthly_df.empty:
            monthly_df = df

        total_days = monthly_df["Date"].dt.date.nunique()
        monthly_days = monthly_df.groupby("Name")["Date"].nunique()

        for name, count in monthly_days.items():
            attendance_map[name] = round((count / total_days) * 100, 2)

    all_students = Student.query.all()

    for s in all_students:
        s.attendance = attendance_map.get(s.name.strip(), 0)

    return render_template('students.html', students=all_students)


# -------- REPORT --------
@app.route('/report')
def report():
    if 'user' not in session:
        return redirect('/')

    file = "attendance/attendance.csv"

    if not os.path.exists(file):
        return "No attendance data ❌"

    if os.path.getsize(file) == 0:
        return "No attendance recorded yet ❌"

    try:
        df = pd.read_csv(file, on_bad_lines='skip')
    except:
        return "Error reading attendance file ❌"

    if df.empty:
        return "No records ❌"

    if "Name" not in df.columns:
        df.columns = ["Name", "Date", "Period", "Time"][:len(df.columns)]

    df = df[["Name", "Date", "Period"]]

    df["Name"] = df["Name"].astype(str).str.strip()
    df["Date"] = pd.to_datetime(df["Date"], errors='coerce')
    df = df.dropna()

    if df.empty:
        return "No valid records ❌"

    today = datetime.now().strftime("%Y-%m-%d")

    today_df = df[df["Date"].dt.strftime("%Y-%m-%d") == today]
    today_names = set(today_df["Name"])

    current_month = datetime.now().month
    monthly_df = df[df["Date"].dt.month == current_month]

    total_days = monthly_df["Date"].dt.date.nunique()
    monthly_days = monthly_df.groupby("Name")["Date"].nunique()

    report_data = []

    students = df["Name"].unique()

    for name in students:
        present_days = monthly_days.get(name, 0)

        percentage = round((present_days / total_days) * 100, 2) if total_days > 0 else 0

        report_data.append({
            "name": name,
            "today": "Present" if name in today_names else "Absent",
            "present_days": present_days,
            "total_days": total_days,
            "percentage": percentage
        })

    return render_template("report.html", report=report_data)


# -------- EXPORT EXCEL --------
@app.route('/export')
def export():
    file = "attendance/attendance.csv"

    if not os.path.exists(file):
        return "No data ❌"

    if os.path.getsize(file) == 0:
        return "No data to export ❌"

    df = pd.read_csv(file, on_bad_lines='skip')

    if "Name" not in df.columns:
        df.columns = ["Name", "Date", "Period", "Time"][:len(df.columns)]

    df = df[["Name", "Date", "Period"]]

    df["Name"] = df["Name"].astype(str).str.strip()
    df["Date"] = pd.to_datetime(df["Date"], errors='coerce')
    df = df.dropna()

    current_month = datetime.now().month
    monthly_df = df[df["Date"].dt.month == current_month]

    total_days = monthly_df["Date"].dt.date.nunique()
    monthly_days = monthly_df.groupby("Name")["Date"].nunique()

    report = []

    for name, count in monthly_days.items():
        percentage = round((count / total_days) * 100, 2) if total_days > 0 else 0

        report.append({
            "Name": name,
            "Present Days": count,
            "Total Days": total_days,
            "Percentage": percentage
        })

    report_df = pd.DataFrame(report)

    if not os.path.exists("attendance"):
        os.makedirs("attendance")

    report_df.to_excel("attendance/report.xlsx", index=False)

    return "Excel report generated ✅"


@app.route('/edit_student/<int:id>/<new_name>')
def edit_student(id, new_name):
    import sqlite3

    conn = sqlite3.connect("students.db")
    cursor = conn.cursor()

    cursor.execute("UPDATE students SET name=? WHERE id=?", (new_name, id))

    conn.commit()
    conn.close()

    return redirect('/students')
@app.route('/delete_student/<int:id>', methods=['GET'])
def delete_student(id):
    import sqlite3

    conn = sqlite3.connect("students.db")
    cursor = conn.cursor()

    cursor.execute("DELETE FROM students WHERE id=?", (id,))

    conn.commit()
    conn.close()

    return "success"

# -------- LOGOUT --------
@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect('/')


# -------- RUN --------
if __name__ == "__main__":
    with app.app_context():
        db.create_all()

    app.run(debug=True)