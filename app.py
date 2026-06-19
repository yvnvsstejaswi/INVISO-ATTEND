import os
from dotenv import load_dotenv
from datetime import datetime
import mysql.connector 
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, Response
from flask_login import UserMixin, LoginManager, login_user, login_required, current_user, logout_user

from capture.capture_faces import capture_lock, capture_state, generate_frames
from train.train_model import train_facenet
from recognize.recognize_faces import generate_recognition_frames, recognition_state, get_user_embeddings
from mark.mark_attendance import start_attendance_detection, attendance_started, save_today_attendance_to_csv_and_db
from report.generate_report import generate_excel_report
from flask_cors import CORS

app = Flask(__name__)
CORS(app) 
app.secret_key = 'a@123'  

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'index'

# Database configuration
load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME")
}

db = mysql.connector.connect(**DB_CONFIG)

class User(UserMixin):
    def __init__(self, user_id, username, full_name, password, role):
        self.id = user_id
        self.username = username
        self.full_name = full_name
        self.password = password
        self.role = role

@login_manager.user_loader
def load_user(user_id):
    try:
        with db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("SELECT * FROM users WHERE user_id = %s", (user_id,))
            user_data = cursor.fetchone()  
            
        if user_data:
            return User(user_data["user_id"], user_data["username"], user_data["full_name"], user_data["password"], user_data["role"])
        return None
    except mysql.connector.Error as err:
        print(f"Error loading user: {err}")
        return None


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        cursor = db.cursor(dictionary=True, buffered=True) 
        
        try:
            cursor.execute("SELECT * FROM users WHERE username = %s AND role = 'admin'", (username,))
            user = cursor.fetchone()  
            
            if user and user['password'] == password:
                user_obj = User(user['user_id'], user['username'], user['full_name'], user['password'], user['role'])
                login_user(user_obj)
                return redirect(url_for('admin'))
            else:
                flash('Invalid credentials')
        finally:
            cursor.close()  

    return render_template('admin_login.html')

@app.route('/student_login', methods=['GET', 'POST'])
def student_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username = %s AND role = 'student'", (username,))
        user = cursor.fetchone()
        if user and user['password'] == password:
            user_obj = User(user['user_id'], user['username'], user['full_name'], user['password'], user['role'])
            login_user(user_obj)
            return redirect(url_for('student'))
        else:
            flash('Invalid credentials')
    return render_template('student_login.html')

@app.route('/teacher_login', methods=['GET', 'POST'])
def teacher_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username = %s AND role = 'teacher'", (username,))
        user = cursor.fetchone()
        if user and user['password'] == password:
            user_obj = User(user['user_id'], user['username'], user['full_name'], user['password'], user['role'])
            login_user(user_obj)
            return redirect(url_for('teacher'))
        else:
            flash('Invalid credentials')
    return render_template('teacher_login.html')

def get_profile_pic(current_user, upload_folder):
    """Fetch and save profile picture from database"""
    from app import db  
    
    profile_pic = "default.jpg"
    
    try:
        with db.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT face_image FROM users WHERE user_id = %s", 
                (current_user.id,)
            )
            profile_data = cursor.fetchone()

            if profile_data and profile_data['face_image']:
                os.makedirs(upload_folder, exist_ok=True)
                image_filename = f"profile_{current_user.id}.jpg"
                image_path = os.path.join(upload_folder, image_filename)

                with open(image_path, "wb") as img_file:
                    img_file.write(profile_data['face_image'])

                profile_pic = image_filename

    except Exception as e:
        pass
        
    return profile_pic

@app.route('/admin')
@login_required
def admin():
    if current_user.role != 'admin':
        return redirect(url_for('index'))
    
    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True) 

    with db.cursor(dictionary=True) as cursor:
        cursor.execute("""
            SELECT 
                SUM(role = 'student') AS total_students, 
                SUM(role = 'teacher') AS total_teachers
            FROM users;
        """)
        counts = cursor.fetchone() or {}
        total_students = counts.get('total_students', 0)
        total_teachers = counts.get('total_teachers', 0)

        cursor.execute("""
            SELECT 
                SUM(gender = 'male' AND role = 'student') AS male_students,
                SUM(gender = 'female' AND role = 'student') AS female_students,
                SUM(gender = 'male' AND role = 'teacher') AS male_teachers,
                SUM(gender = 'female' AND role = 'teacher') AS female_teachers
            FROM users;
        """)
        gender_counts = cursor.fetchone() or {}
        male_students = gender_counts.get('male_students', 0)
        female_students = gender_counts.get('female_students', 0)
        male_teachers = gender_counts.get('male_teachers', 0)
        female_teachers = gender_counts.get('female_teachers', 0)

        cursor.execute("""
                SELECT 
                    COUNT(DISTINCT CASE WHEN u.role = 'student' THEN a.user_id END) as students_attended,
                    COUNT(DISTINCT CASE WHEN u.role = 'teacher' THEN a.user_id END) as teachers_attended
                FROM attendance a
                JOIN users u ON a.user_id = u.user_id
                WHERE a.timestamp >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
            """)
        attendance_stats = cursor.fetchone() or {}
        students_attended = attendance_stats.get('students_attended', 0)
        teachers_attended = attendance_stats.get('teachers_attended', 0)

        cursor.execute("""
            SELECT 
                COUNT(DISTINCT CASE WHEN u.role = 'student' AND u.gender = 'male' THEN a.user_id END) as male_students_attended,
                COUNT(DISTINCT CASE WHEN u.role = 'student' AND u.gender = 'female' THEN a.user_id END) as female_students_attended,
                COUNT(DISTINCT CASE WHEN u.role = 'teacher' AND u.gender = 'male' THEN a.user_id END) as male_teachers_attended,
                COUNT(DISTINCT CASE WHEN u.role = 'teacher' AND u.gender = 'female' THEN a.user_id END) as female_teachers_attended
            FROM attendance a
            JOIN users u ON a.user_id = u.user_id
            WHERE a.timestamp >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
        """)
        gender_attendance_stats = cursor.fetchone() or {}
        male_students_attended = gender_attendance_stats.get('male_students_attended', 0)
        female_students_attended = gender_attendance_stats.get('female_students_attended', 0)
        male_teachers_attended = gender_attendance_stats.get('male_teachers_attended', 0)
        female_teachers_attended = gender_attendance_stats.get('female_teachers_attended', 0)

        profile_pic = get_profile_pic(current_user, upload_folder)    
    return render_template('admin.html',
                           current_user=current_user,
                           profile_pic=profile_pic,
                           total_students=total_students,
                           total_teachers=total_teachers,
                           students_attended=students_attended,
                           teachers_attended=teachers_attended,
                           male_students=male_students,
                           female_students=female_students,
                           male_teachers=male_teachers,
                           female_teachers=female_teachers,
                           male_students_attended=male_students_attended,
                           female_students_attended=female_students_attended,
                           male_teachers_attended=male_teachers_attended,
                           female_teachers_attended=female_teachers_attended)

@app.route('/admin_dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        return redirect(url_for('index'))
    
    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)  

    try:
        
        with db.cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT 
                    SUM(role = 'student') AS total_students, 
                    SUM(role = 'teacher') AS total_teachers
                FROM users;
            """)
            counts = cursor.fetchone() or {}
            total_students = counts.get('total_students', 0)
            total_teachers = counts.get('total_teachers', 0)

            cursor.execute("""
                SELECT 
                    SUM(gender = 'male' AND role = 'student') AS male_students,
                    SUM(gender = 'female' AND role = 'student') AS female_students,
                    SUM(gender = 'male' AND role = 'teacher') AS male_teachers,
                    SUM(gender = 'female' AND role = 'teacher') AS female_teachers
                FROM users;
            """)
            gender_counts = cursor.fetchone() or {}
            male_students = gender_counts.get('male_students', 0)
            female_students = gender_counts.get('female_students', 0)
            male_teachers = gender_counts.get('male_teachers', 0)
            female_teachers = gender_counts.get('female_teachers', 0)

            cursor.execute("""
                SELECT 
                    COUNT(DISTINCT CASE WHEN u.role = 'student' THEN a.user_id END) as students_attended,
                    COUNT(DISTINCT CASE WHEN u.role = 'teacher' THEN a.user_id END) as teachers_attended
                FROM attendance a
                JOIN users u ON a.user_id = u.user_id
                WHERE a.timestamp >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
            """)
            attendance_stats = cursor.fetchone() or {}
            students_attended = attendance_stats.get('students_attended', 0)
            teachers_attended = attendance_stats.get('teachers_attended', 0)

            cursor.execute("""
                SELECT 
                    COUNT(DISTINCT CASE WHEN u.role = 'student' AND u.gender = 'male' THEN a.user_id END) as male_students_attended,
                    COUNT(DISTINCT CASE WHEN u.role = 'student' AND u.gender = 'female' THEN a.user_id END) as female_students_attended,
                    COUNT(DISTINCT CASE WHEN u.role = 'teacher' AND u.gender = 'male' THEN a.user_id END) as male_teachers_attended,
                    COUNT(DISTINCT CASE WHEN u.role = 'teacher' AND u.gender = 'female' THEN a.user_id END) as female_teachers_attended
                FROM attendance a
                JOIN users u ON a.user_id = u.user_id
                WHERE a.timestamp >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
            """)
            gender_attendance_stats = cursor.fetchone() or {}
            male_students_attended = gender_attendance_stats.get('male_students_attended', 0)
            female_students_attended = gender_attendance_stats.get('female_students_attended', 0)
            male_teachers_attended = gender_attendance_stats.get('male_teachers_attended', 0)
            female_teachers_attended = gender_attendance_stats.get('female_teachers_attended', 0)

            cursor.execute("""
                SELECT 
                    DATE_FORMAT(a.timestamp, '%Y-%m') as month,
                    COUNT(DISTINCT CASE WHEN u.role = 'student' THEN a.user_id END) as student_attendance,
                    COUNT(DISTINCT CASE WHEN u.role = 'teacher' THEN a.user_id END) as teacher_attendance
                FROM attendance a
                JOIN users u ON a.user_id = u.user_id
                WHERE a.timestamp >= DATE_SUB(CURDATE(), INTERVAL 12 MONTH)
                GROUP BY DATE_FORMAT(a.timestamp, '%Y-%m')
                ORDER BY month
            """)
            attendance_data = cursor.fetchall()
            
            monthly_student_attendance = [0] * 12
            monthly_teacher_attendance = [0] * 12
            for row in attendance_data:
                month_index = datetime.strptime(row['month'], '%Y-%m').month - 1
                monthly_student_attendance[month_index] = row['student_attendance']
                monthly_teacher_attendance[month_index] = row['teacher_attendance']

        profile_pic = get_profile_pic(current_user, upload_folder)    

        return render_template(
            'admin_dashboard.html',
            total_students=total_students,
            total_teachers=total_teachers,
            students_attended=students_attended,
            teachers_attended=teachers_attended,
            male_students=male_students,
            female_students=female_students,
            male_teachers=male_teachers,
            female_teachers=female_teachers,
            male_students_attended=male_students_attended,
            female_students_attended=female_students_attended,
            male_teachers_attended=male_teachers_attended,
            female_teachers_attended=female_teachers_attended,
            monthly_student_attendance=monthly_student_attendance,
            monthly_teacher_attendance=monthly_teacher_attendance,
            profile_pic=profile_pic
        )
    
    except Exception as e:
        flash(f"Error loading dashboard: {str(e)}", "error")
        return redirect(url_for('index'))
    
# Admin Details
@app.route('/admin_details')
@login_required
def admin_details():
    if current_user.role != 'admin':
        return redirect(url_for('index'))
    
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE role = 'admin'")
    admins = cursor.fetchall()

    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)  
    
    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()

    return render_template('admin_details.html', admins=admins, profile_pic=profile_pic)

@app.route('/save_admin_details', methods=['POST'])
def save_admin_details():
    data = request.get_json()

    try:
        
        cursor = db.cursor()

        cursor.execute("SELECT id FROM admin_details_table WHERE id = %s", (data['id'],))
        existing = cursor.fetchone()

        if existing:
            query = """
            UPDATE admin_details_table SET
                first_name = %s, middle_name = %s, last_name = %s, gender = %s,
                father_name = %s, mother_name = %s, dob = %s, blood_group = %s, marital_status = %s,
                mother_tongue = %s, cast_category = %s, email = %s, alternate_email = %s, phone_number = %s,
                alternate_phone_number = %s, identification_mark = %s, disability = %s, height = %s, weight = %s,
                religion = %s, nationality = %s, qualification = %s, languages_known = %s, current_address = %s,
                permanent_address = %s, city = %s, state = %s, country = %s, postal_code = %s
            WHERE id = %s
            """
            values = (
                data['first_name'], data['middle_name'], data['last_name'], data['gender'],
                data['father_name'], data['mother_name'], data['dob'], data['blood_group'], data['marital_status'],
                data['mother_tongue'], data['cast_category'], data['email'], data['alternate_email'], data['phone_number'],
                data['alternate_phone_number'], data['identification_mark'], data['disability'], data['height'], data['weight'],
                data['religion'], data['nationality'], data['qualification'], data['languages_known'], data['current_address'],
                data['permanent_address'], data['city'], data['state'], data['country'], data['postal_code'],
                data['id']
            )
        else:
            query = """
            INSERT INTO admin_details_table (
                id,
                first_name, middle_name, last_name, gender,
                father_name, mother_name, dob, blood_group, marital_status,
                mother_tongue, cast_category, email, alternate_email, phone_number,
                alternate_phone_number, identification_mark, disability, height, weight,
                religion, nationality, qualification, languages_known, current_address,
                permanent_address, city, state, country, postal_code
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            """
            values = (
                data['id'],
                data['first_name'], data['middle_name'], data['last_name'], data['gender'],
                data['father_name'], data['mother_name'], data['dob'], data['blood_group'], data['marital_status'],
                data['mother_tongue'], data['cast_category'], data['email'], data['alternate_email'], data['phone_number'],
                data['alternate_phone_number'], data['identification_mark'], data['disability'], data['height'], data['weight'],
                data['religion'], data['nationality'], data['qualification'], data['languages_known'], data['current_address'],
                data['permanent_address'], data['city'], data['state'], data['country'], data['postal_code']
            )

        cursor.execute(query, values)
        db.commit()
        return jsonify({"message": "Details saved successfully"}), 200

    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        db.close()
    
# Students Details
@app.route('/student_details', methods=['GET'])
@login_required
def student_details():
    if current_user.role != 'admin':  
        return redirect(url_for('index'))

    cursor = db.cursor(dictionary=True)
    
    cursor.execute("SELECT * FROM students_details_table")
    students = cursor.fetchall()

    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)

    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()

    return render_template('students_details.html', students=students, profile_pic=profile_pic)

# Teacher Details
@app.route('/teacher_details')
@login_required
def teacher_details():
    if current_user.role != 'admin':  
        return redirect(url_for('index'))

    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM teachers_details_table")
    teachers = cursor.fetchall()

    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)

    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()

    return render_template('teachers_details.html', teachers=teachers, profile_pic=profile_pic)

# Attendance
@app.route('/attendance')
@login_required
def attendance():
    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True) 

    cursor = db.cursor(dictionary=True)
    
    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()

    return render_template('attendance.html', profile_pic=profile_pic)

# Settings
@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)

    # Fetch profile picture from DB
    cursor = db.cursor(dictionary=True)
    profile_pic = get_profile_pic(current_user, upload_folder)    

    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        full_name = request.form.get('full_name')
        phone = request.form.get('phone')
        gender = request.form.get('gender')
        password = request.form.get('password')
        confirmpassword = request.form.get('confirmpassword')

        if password != confirmpassword:
            flash("Passwords do not match!", "danger")
            return redirect(url_for('settings'))

        try:
            cursor2 = db.cursor()
            query = """
                UPDATE users 
                SET username = %s,
                    email = %s,
                    full_name = %s,
                    phone = %s,
                    gender = %s,
                    password = %s
                WHERE user_id = %s
            """
            values = (
                username,
                email,
                full_name,
                phone,
                gender,
                password,
                current_user.id
            )

            cursor2.execute(query, values)
            db.commit()
            cursor2.close()

            flash("Settings updated successfully!", "success")
            return redirect(url_for('settings'))

        except Exception as e:
            print("Error:", e)
            flash("Failed to update settings.", "danger")
            return redirect(url_for('settings'))

    cursor.close()
    return render_template('settings.html', profile_pic=profile_pic)

# Help
@app.route('/help')
@login_required
def help():

    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)

    profile_pic = get_profile_pic(current_user, upload_folder)    

    return render_template("help.html", profile_pic=profile_pic)

@app.route('/feedback_form', methods=['GET'])
def feedback_form():
    return render_template('feedback.html')  

@app.route('/feedback', methods=['GET', 'POST'])  
def feedback():
    if request.method == 'POST':
        username = request.form['username']
        user_id = request.form['user_id']
        role = request.form['role']
        message = request.form['message']

        cursor = db.cursor()
        cursor.execute("INSERT INTO feedback (username, user_id, role, message) VALUES (%s, %s, %s, %s)", (username, user_id, role, message))
        db.commit()
        cursor.close()

        flash('Thank you for your feedback!')
        return redirect(url_for('feedback_form'))  
    return render_template('feedback.html')  


@app.route('/student')
@login_required
def student():
    if current_user.role != 'student':
        return redirect(url_for('index'))

    today = datetime.now().strftime("%Y-%m-%d")
    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)  

    profile_pic = get_profile_pic(current_user, upload_folder)    

    return render_template('student.html', profile_pic=profile_pic)

# Student Profile
@app.route('/student_profile')
@login_required
def student_profile():
    if current_user.role != 'student':
        return redirect(url_for('index'))
    
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE role = 'student'")
    student = cursor.fetchall()

    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)  
    
    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()

    return render_template('student_profile.html', student=student, profile_pic=profile_pic)

@app.route('/save_student_profile', methods=['POST'])
def save_student_profile():
    data = request.get_json()

    try:
        
        cursor = db.cursor()

        cursor.execute("SELECT id FROM student_profile WHERE id = %s", (data['id'],))
        existing = cursor.fetchone()

        if existing:
            query = """
            UPDATE student_profile SET
                first_name = %s, middle_name = %s, last_name = %s, gender = %s,
                father_name = %s, mother_name = %s, dob = %s, blood_group = %s, marital_status = %s,
                mother_tongue = %s, cast_category = %s, email = %s, alternate_email = %s, phone_number = %s,
                alternate_phone_number = %s, identification_mark = %s, disability = %s, height = %s, weight = %s,
                religion = %s, nationality = %s, qualification = %s, languages_known = %s, current_address = %s,
                permanent_address = %s, city = %s, state = %s, country = %s, postal_code = %s
            WHERE id = %s
            """
            values = (
                data['first_name'], data['middle_name'], data['last_name'], data['gender'],
                data['father_name'], data['mother_name'], data['dob'], data['blood_group'], data['marital_status'],
                data['mother_tongue'], data['cast_category'], data['email'], data['alternate_email'], data['phone_number'],
                data['alternate_phone_number'], data['identification_mark'], data['disability'], data['height'], data['weight'],
                data['religion'], data['nationality'], data['qualification'], data['languages_known'], data['current_address'],
                data['permanent_address'], data['city'], data['state'], data['country'], data['postal_code'],
                data['id']
            )
        else:
            query = """
            INSERT INTO student_profile (
                id,
                first_name, middle_name, last_name, gender,
                father_name, mother_name, dob, blood_group, marital_status,
                mother_tongue, cast_category, email, alternate_email, phone_number,
                alternate_phone_number, identification_mark, disability, height, weight,
                religion, nationality, qualification, languages_known, current_address,
                permanent_address, city, state, country, postal_code
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            """
            values = (
                data['id'],
                data['first_name'], data['middle_name'], data['last_name'], data['gender'],
                data['father_name'], data['mother_name'], data['dob'], data['blood_group'], data['marital_status'],
                data['mother_tongue'], data['cast_category'], data['email'], data['alternate_email'], data['phone_number'],
                data['alternate_phone_number'], data['identification_mark'], data['disability'], data['height'], data['weight'],
                data['religion'], data['nationality'], data['qualification'], data['languages_known'], data['current_address'],
                data['permanent_address'], data['city'], data['state'], data['country'], data['postal_code']
            )

        cursor.execute(query, values)
        db.commit()
        return jsonify({"message": "Details saved successfully"}), 200

    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        db.close()

# Attendance Register
@app.route('/attendance_report')
@login_required
def attendance_report():
    if current_user.role not in ['student', 'teacher']:
        return redirect(url_for('index'))
    
    cursor = db.cursor(dictionary=True)
    if current_user.role == 'student':
        cursor.execute("""
            SELECT u.full_name, a.status, a.timestamp 
            FROM attendance a
            JOIN users u ON a.user_id = u.user_id 
            WHERE a.role = 'student' AND a.user_id = %s
            ORDER BY a.timestamp DESC
        """, (current_user.id,))
    
    else:
        cursor.execute("""
            SELECT u.full_name, a.status, a.timestamp 
            FROM attendance a
            JOIN users u ON a.user_id = u.user_id 
            WHERE a.role = 'teacher'
            ORDER BY a.timestamp DESC
        """)
        
    attendance_data = cursor.fetchall()

    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)  
    
    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()
    
    return render_template('attendance_register.html',
                         attendance_data=attendance_data,
                         profile_pic=profile_pic)

# Timetable
@app.route('/timetable')
@login_required
def timetable():
    if current_user.role != 'student':
        return redirect(url_for('index'))
    
    cursor = db.cursor(dictionary=True)
    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)  
    
    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()
    return render_template("timetable.html", profile_pic=profile_pic, current_user=current_user)

# Academic Calendar
@app.route('/academic_calendar')
@login_required
def academic_calendar():
    if current_user.role not in ['student', 'teacher']:
        return redirect(url_for('index'))

    cursor = db.cursor(dictionary=True)
    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)  

    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()
    return render_template("academic_calendar.html", profile_pic=profile_pic, current_user=current_user)

# Notifications
@app.route('/notifications')
@login_required
def notifications():
    if current_user.role not in ['student', 'teacher']:
        return redirect(url_for('index'))

    cursor = db.cursor(dictionary=True)
    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)  

    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()

    return render_template("notifications.html", profile_pic=profile_pic, current_user=current_user)

# Announcements
@app.route('/announcements')
@login_required
def announcements():
    if current_user.role not in ['student', 'teacher']:
        return redirect(url_for('index'))

    cursor = db.cursor(dictionary=True)
    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)  

    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()
    return render_template("announcements.html", profile_pic=profile_pic, current_user=current_user)

@app.route('/teacher')
@login_required
def teacher():
    if current_user.role != 'teacher':
        return redirect(url_for('index'))

    cursor = db.cursor(dictionary=True)
    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)  

    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()
    
    return render_template('teacher.html',
                           current_user=current_user,
                           profile_pic=profile_pic)

# Teacher Profile
@app.route('/teacher_profile')
@login_required
def teacher_profile():
    if current_user.role != 'teacher':
        return redirect(url_for('index'))
    
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE role = 'teacher'")
    student = cursor.fetchall()

    upload_folder = "static/uploads"
    os.makedirs(upload_folder, exist_ok=True)  
    
    profile_pic = get_profile_pic(current_user, upload_folder)    

    cursor.close()

    return render_template('teacher_profile.html', student=student, profile_pic=profile_pic)

@app.route('/save_teacher_profile', methods=['POST'])
def save_teacher_profile():
    data = request.get_json()

    try:

        cursor = db.cursor()

        cursor.execute("SELECT id FROM teacher_profile WHERE id = %s", (data['id'],))
        existing = cursor.fetchone()

        if existing:
            query = """
            UPDATE teacher_profile SET
                first_name = %s, middle_name = %s, last_name = %s, gender = %s,
                father_name = %s, mother_name = %s, dob = %s, blood_group = %s, marital_status = %s,
                mother_tongue = %s, cast_category = %s, email = %s, alternate_email = %s, phone_number = %s,
                alternate_phone_number = %s, identification_mark = %s, disability = %s, height = %s, weight = %s,
                religion = %s, nationality = %s, qualification = %s, languages_known = %s, current_address = %s,
                permanent_address = %s, city = %s, state = %s, country = %s, postal_code = %s
            WHERE id = %s
            """
            values = (
                data['first_name'], data['middle_name'], data['last_name'], data['gender'],
                data['father_name'], data['mother_name'], data['dob'], data['blood_group'], data['marital_status'],
                data['mother_tongue'], data['cast_category'], data['email'], data['alternate_email'], data['phone_number'],
                data['alternate_phone_number'], data['identification_mark'], data['disability'], data['height'], data['weight'],
                data['religion'], data['nationality'], data['qualification'], data['languages_known'], data['current_address'],
                data['permanent_address'], data['city'], data['state'], data['country'], data['postal_code'],
                data['id']
            )
        else:
            query = """
            INSERT INTO teacher_profile (
                id,
                first_name, middle_name, last_name, gender,
                father_name, mother_name, dob, blood_group, marital_status,
                mother_tongue, cast_category, email, alternate_email, phone_number,
                alternate_phone_number, identification_mark, disability, height, weight,
                religion, nationality, qualification, languages_known, current_address,
                permanent_address, city, state, country, postal_code
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            """
            values = (
                data['id'],
                data['first_name'], data['middle_name'], data['last_name'], data['gender'],
                data['father_name'], data['mother_name'], data['dob'], data['blood_group'], data['marital_status'],
                data['mother_tongue'], data['cast_category'], data['email'], data['alternate_email'], data['phone_number'],
                data['alternate_phone_number'], data['identification_mark'], data['disability'], data['height'], data['weight'],
                data['religion'], data['nationality'], data['qualification'], data['languages_known'], data['current_address'],
                data['permanent_address'], data['city'], data['state'], data['country'], data['postal_code']
            )

        cursor.execute(query, values)
        db.commit()
        return jsonify({"message": "Details saved successfully"}), 200

    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        db.close()

# Video Feed
@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/start_face_capture')
def start_face_capture():
    return render_template('capture_faces_form.html')

# Capture Faces
@app.route('/capture_faces', methods=['POST'])
def start_capture():
    try:
        user_id = request.form['user_id']
        user_name = request.form['user_name']
        samples = int(request.form.get('samples', 100))  

        with capture_lock:
            if capture_state['active']:
                return jsonify({'status': 'error', 'message': 'Capture already in progress'}), 400

            dataset_dir = os.path.join("Data", "dataset", f"user_{user_id}_{user_name}")
            
            try:
                os.makedirs(dataset_dir, exist_ok=True)  
            except Exception as e:
                return jsonify({'status': 'error', 'message': f'Storage setup failed: {str(e)}'}), 500

            # Update capture_state with dataset_dir
            capture_state.update({
                'active': True,
                'user_id': user_id,
                'user_name': user_name,
                'samples': samples,
                'count': 0,
                'dataset_dir': dataset_dir  
            })

        return jsonify({'status': 'success', 'message': 'Capture started'})

    except KeyError:
        return jsonify({'status': 'error', 'message': 'Missing user_id or user_name'}), 400
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500
    
@app.route('/stop_capture', methods=['POST'])
def stop_capture():
    try:
        with capture_lock:
            if not capture_state['active']:
                return jsonify({'status': 'error', 'message': 'No capture session active'}), 400

            capture_state['active'] = False
            capture_state['count'] = 0  
            return jsonify({'status': 'success', 'message': 'Capture stopped successfully'})

    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/capture_status')
def capture_status():
    try:
        with capture_lock:
            return jsonify({
                'active': capture_state['active'],
                'count': capture_state['count'],
                'samples': capture_state['samples']
            })
    except Exception as e:
        app.logger.error(f"Capture status error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/refresh_embeddings')
def refresh_embeddings():
    global user_embeddings
    user_embeddings = get_user_embeddings()
    return jsonify({
        "status": "success", 
        "user_count": len(user_embeddings),
        "message": "Face embeddings refreshed"
    })

# Train Model
@app.route('/train_model', methods=['GET'])
def train_model():
    try:
        dataset_path = os.path.join("Data", "dataset")
        train_facenet(dataset_dir=dataset_path)
        return "Model training completed successfully!"
    except Exception as e:
        return f"Model training failed: {str(e)}"

# Recognition    
@app.route('/recognition_feed')
def recognition_feed():
    return Response(generate_recognition_frames(), 
                   mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/start_recognition', methods=['POST'])
def start_recognition():
    with recognition_state['lock']:
        recognition_state['active'] = True
    return jsonify({'status': 'success'})

@app.route('/stop_recognition', methods=['POST'])
def stop_recognition():
    with recognition_state['lock']:
        recognition_state['active'] = False
    return jsonify({'status': 'success'})
        
# Recognize Face
@app.route('/recognize')
def recognize_route():
    return render_template('recognize_interface.html')

#Mark Attendance
@app.route('/mark_attendance')
@login_required
def mark_attendance_route():
    return render_template('mark_attendance.html')

@app.route('/attendance_feed')
def attendance_feed():
    return Response(start_attendance_detection(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/start_attendance', methods=['POST'])
@login_required
def start_attendance_route():
    try:
        if not attendance_started:
            return jsonify({'message': 'Attendance Detection Started'}), 200
        return jsonify({'message': 'Attendance already running'}), 200
    except Exception as e:
        return jsonify({'message': f'Error: {str(e)}'}), 500

@app.route('/stop_attendance', methods=['POST'])
def stop_attendance():
    global attendance_running
    attendance_running = False
    
    save_today_attendance_to_csv_and_db()  
    
    return 'Attendance Stopped'
    
# Generate Report
@app.route('/generate_report', methods=['GET', 'POST'])
def generate_report_route():
    generate_excel_report()  
    return "Report generated successfully! Close the window"

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role']
        full_name = request.form['full_name']
        email = request.form['email']
        phone = request.form['phone']
        gender = request.form['gender']

        face_image = request.files['face_image'].read() if 'face_image' in request.files else None

        cursor = db.cursor()
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        if cursor.fetchone():
            flash('Username already exists')
        else:
            cursor.execute("""
                INSERT INTO users (username, password, role, full_name, email, phone, gender, face_image) 
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (username, password, role, full_name, email, phone, gender, face_image))
            
            user_id = cursor.lastrowid

            if role == 'student':
                cursor.execute("""
                    INSERT INTO students (user_id, username, full_name, email, phone, face_image, gender) 
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """, (user_id, username, full_name, email, phone, face_image, gender))

            elif role == 'teacher':
                cursor.execute("""
                    INSERT INTO teachers (user_id, username, full_name, email, phone, face_image, gender) 
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """, (user_id, username, full_name, email, phone, face_image, gender))

            db.commit()
            cursor.close()

            flash('Signup successful! Please log in.')
            return redirect(url_for('index'))

    return render_template('signup.html')

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        username = request.form.get('username')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')

        if new_password != confirm_password:
            flash('Passwords do not match')
            return render_template('forgot_password.html')

        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        if user:
            cursor.execute("UPDATE users SET password = %s WHERE username = %s", 
                         (new_password, username))
            db.commit()
            flash('Password reset successful! Please log in.')
            return redirect(url_for('index'))
        else:
            flash('Username not found')
    return render_template('forgot_password.html')

# Logout
@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)