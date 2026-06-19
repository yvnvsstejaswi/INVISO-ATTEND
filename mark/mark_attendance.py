import cv2
import mysql.connector
import os
from dotenv import load_dotenv
import pandas as pd
from recognize.recognize_faces import recognize_faces
from datetime import datetime
from collections import deque, defaultdict
import logging

logging.basicConfig(level=logging.DEBUG)

RECOGNITION_HISTORY_LENGTH = 10
recognition_history = defaultdict(lambda: deque(maxlen=RECOGNITION_HISTORY_LENGTH))
attendance_started = False

# Database configuration

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME")
}

db = mysql.connector.connect(**DB_CONFIG)

CSV_FILE_PATH = "attendance/attendance.csv"
os.makedirs('attendance', exist_ok=True)

today_attendance = {}

def initialize_attendance_file():
    if not os.path.exists(CSV_FILE_PATH):
        pd.DataFrame(columns=['user_id', 'username', 'role', 'status', 'timestamp']).to_csv(CSV_FILE_PATH, index=False)

initialize_attendance_file()

def load_all_students():
    """Load all registered students"""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        cursor.execute("SELECT user_id, username, role FROM users")
        students = cursor.fetchall()
        cursor.close()
        conn.close()
        return students
    except mysql.connector.Error as err:
        logging.error(f"Database error while loading students: {err}")
        return []

def initialize_today_attendance():
    """Initialize attendance with status Absent and proper timestamp."""
    students = load_all_students()
    today_attendance.clear()
    for user_id, username, role in students:
        today_attendance[user_id] = {
            'user_id': user_id,
            'username': username,
            'role': role,
            'status': 'Absent',
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S') 
        }
    logging.info("Initialized today's attendance with all students marked absent.")

def mark_user_present(user_id):
    """Mark a recognized user as present."""
    if user_id in today_attendance:
        today_attendance[user_id]['status'] = 'Present'
        today_attendance[user_id]['timestamp'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        logging.info(f"Marked user {user_id} as Present: {today_attendance[user_id]}")  

        save_today_attendance_to_csv_and_db()

def save_today_attendance_to_csv_and_db():
    """Save today's full attendance (both Present and Absent) properly."""
    try:
        logging.info(f"Attendance data before saving: {today_attendance}")
        
        today_df = pd.DataFrame(today_attendance.values())
        
        logging.info(f"Updated attendance data: {today_df[['user_id', 'username', 'status']]}")
        
        today_df.to_csv(CSV_FILE_PATH, mode='a', header=not os.path.exists(CSV_FILE_PATH), index=False)
        logging.info("Today's Attendance saved to CSV successfully.")

        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()

        for record in today_attendance.values():
            user_id = record['user_id']
            username = record['username']
            role = record['role']
            status = record['status']
            timestamp = record['timestamp']

            cursor.execute("""
                SELECT COUNT(*) FROM attendance 
                WHERE user_id = %s AND DATE(timestamp) = CURDATE()
            """, (user_id,))
            count = cursor.fetchone()[0]

            if count > 0:
                cursor.execute("""
                    UPDATE attendance 
                    SET status = %s, timestamp = %s
                    WHERE user_id = %s AND DATE(timestamp) = CURDATE()
                """, (status, timestamp, user_id))
            else:
                cursor.execute("""
                    INSERT INTO attendance (user_id, username, role, status, timestamp)
                    VALUES (%s, %s, %s, %s, %s)
                """, (user_id, username, role, status, timestamp))

        conn.commit()
        cursor.close()
        conn.close()
        logging.info("Today's Attendance saved to Database successfully.")

    except Exception as e:
        logging.error(f"Error saving today's attendance: {e}")
        if 'conn' in locals() and conn.is_connected():
            conn.rollback()  

def start_attendance_detection():
    """Video streaming generator function with attendance marking"""
    global attendance_started
    attended_users = set()

    initialize_today_attendance()  
    
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        logging.error("Error: Camera could not be opened.")
        return

    try:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        attendance_started = True

        while attendance_started:
            success, frame = cap.read()
            if not success:
                logging.warning("Failed to capture frame")
                break

            try:
                processed_frame, face_data = recognize_faces(frame)

                for (box, label) in face_data:
                    if " - " in label and label != "Unknown":
                        user_id_str, username, role = label.split(" - ", 2)
                        try:
                            user_id = int(user_id_str)
                        except ValueError:
                            continue
                        recognition_history[user_id].append(label)

                for user_id, labels in recognition_history.copy().items():
                    if len(labels) >= RECOGNITION_HISTORY_LENGTH:
                        most_common = max(set(labels), key=labels.count)
                        if most_common != "Unknown" and user_id not in attended_users:
                            try:
                                _, username, role = most_common.split(" - ")
                                mark_user_present(user_id)
                                attended_users.add(user_id)
                                recognition_history.pop(user_id, None)
                                logging.info(f"{username} marked as Present.")
                            except Exception as e:
                                logging.error(f"Error processing {most_common}: {e}")
                ret, buffer = cv2.imencode('.jpg', processed_frame)
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')

            except Exception as e:
                logging.error(f"Frame processing error: {e}")
                continue

    finally:
        attendance_started = False
        save_today_attendance_to_csv_and_db() 
        cap.release()
