import cv2
import os
import numpy as np
import pandas as pd
from datetime import datetime

# -------- PERIOD DETECTION --------
def get_current_period():
    now = datetime.now()
    current_time = now.hour * 60 + now.minute

    if 9*60 <= current_time <= 9*60+50:
        return "1"
    elif 10*60 <= current_time <= 10*60+50:
        return "2"
    elif 11*60 <= current_time <= 11*60+50:
        return "3"
    elif 12*60 <= current_time <= 12*60+50:
        return "4"
    elif 13*60 <= current_time <= 13*60+50:
        return "5"
    elif 14*60 <= current_time <= 14*60+50:
        return "6"
    elif 15*60 <= current_time <= 15*60+50:
        return "7"
    else:
        return "8"

# -------- CHECK PERIOD END --------
def is_period_over():
    now = datetime.now()
    return now.minute >= 50

# -------- LOAD MODEL --------
recognizer = cv2.face.LBPHFaceRecognizer_create()

if not os.path.exists("trainer/trainer.yml"):
    print("❌ trainer.yml not found!")
    exit()

recognizer.read("trainer/trainer.yml")

face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
)

# -------- LOAD NAMES --------
dataset_path = "dataset"

if not os.path.exists(dataset_path):
    print("❌ dataset folder not found!")
    exit()

names = {i: name for i, name in enumerate(sorted(os.listdir(dataset_path)))}
all_students = list(names.values())
present_students = set()

print("Loaded Names:", names)

# -------- CAMERA --------
cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)

if not cam.isOpened():
    print("❌ Camera not opening")
    exit()

print("🎥 Camera started successfully")

# -------- CSV SETUP --------
attendance_folder = "attendance"
attendance_file = os.path.join(attendance_folder, "attendance.csv")

if not os.path.exists(attendance_folder):
    os.makedirs(attendance_folder)

# -------- SAFE CSV LOAD --------
try:
    if not os.path.exists(attendance_file):
        raise Exception("File not found")

    df_existing = pd.read_csv(attendance_file, encoding='utf-8', on_bad_lines='skip')

    if list(df_existing.columns) != ["Name", "Date", "Period", "Time", "Status"]:
        raise Exception("Invalid format")

except:
    print("⚠ Creating new attendance file...")
    df_existing = pd.DataFrame(columns=["Name", "Date", "Period", "Time", "Status"])
    df_existing.to_csv(attendance_file, index=False)

# -------- PREVENT DUPLICATES --------
if not df_existing.empty:
    recorded = set(zip(
        df_existing["Name"],
        df_existing["Date"],
        df_existing["Period"].astype(str)
    ))
else:
    recorded = set()

print("📸 System Started... Detecting faces...")

# -------- AUTO EXIT CONTROL --------
marked_anyone = False
exit_timer = None

# -------- MAIN LOOP --------
while True:
    ret, frame = cam.read()

    if not ret:
        print("❌ Camera frame not received")
        break

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.3, 5)

    period = get_current_period()
    now = datetime.now()
    date_today = now.strftime("%Y-%m-%d")
    time_now = now.strftime("%H:%M:%S")

    for (x, y, w, h) in faces:
        id, confidence = recognizer.predict(gray[y:y+h, x:x+w])

        if confidence < 95:
            name = names.get(id, "Unknown")
        else:
            name = "Unknown"

        print(f"Detected: {name} (Confidence: {confidence})")

        if name != "Unknown":
            if (name, date_today, period) not in recorded:

                new_row = pd.DataFrame(
                    [[name, date_today, period, time_now, "Present"]],
                    columns=["Name", "Date", "Period", "Time", "Status"]
                )

                new_row.to_csv(attendance_file, mode='a', header=False, index=False)

                recorded.add((name, date_today, period))
                present_students.add(name)

                print(f"✅ {name} marked PRESENT for Period {period}")

                marked_anyone = True
                exit_timer = datetime.now()

        # Draw box + name
        cv2.rectangle(frame, (x, y), (x+w, y+h), (0,255,0), 2)
        cv2.putText(frame, name, (x, y-10),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0,255,0), 2)

    cv2.imshow("Face Recognition Attendance", frame)

    # -------- AUTO ABSENT MARKING --------
    if is_period_over():
        print("⏰ Period ended. Marking absentees...")

        for student in all_students:
            if student not in present_students:

                if (student, date_today, period) not in recorded:

                    new_row = pd.DataFrame(
                        [[student, date_today, period, "00:00:00", "Absent"]],
                        columns=["Name", "Date", "Period", "Time", "Status"]
                    )

                    new_row.to_csv(attendance_file, mode='a', header=False, index=False)

                    print(f"❌ {student} marked ABSENT")

        break

    # -------- AUTO EXIT AFTER DETECTION --------
    if marked_anyone and exit_timer:
        if (datetime.now() - exit_timer).seconds >= 3:
            print("🎉 Attendance completed. Auto exiting...")
            break

    if cv2.waitKey(1) == ord('q'):
        break

# -------- CLEANUP --------
cam.release()
cv2.destroyAllWindows()