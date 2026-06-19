# INVISO ATTEND

## Revolutionizing Attendance Tracking with Intelligent Facial Recognition

INVISO ATTEND is an AI-powered Attendance Management System that automates attendance tracking using facial recognition technology. The system identifies individuals in real time and records attendance automatically, eliminating manual attendance processes and reducing proxy attendance.

This project was developed as part of the Master of Computer Applications (MCA) program.

---

## Features

* Real-time face detection and recognition
* Automated attendance marking
* Student management module
* Teacher management module
* Attendance report generation
* Secure MySQL database integration
* Web-based dashboard
* Contactless attendance system
* Attendance history tracking

---

## Technologies Used

### Frontend

* HTML5
* CSS3
* JavaScript

### Backend

* Python
* Flask

### Database

* MySQL

### Artificial Intelligence & Computer Vision

* OpenCV
* FaceNet
* YOLO
* TensorFlow
* NumPy
* Pandas

---

## Project Structure

```text
PROJECT/
│
├── app.py
├── requirements.txt
├── database.sql
├── .env.example
├── .gitignore
│
├── attendance/
├── capture/
├── mark/
├── recognize/
├── report/
├── static/
├── templates/
├── train/
│
└── Data/
    └── dataset/
        └── sample_user/
```

---

## Installation

### 1. Clone the Repository

```bash
git clone https://github.com/your-username/INVISO-ATTEND.git
cd INVISO-ATTEND
```

### 2. Create Virtual Environment

```bash
python -m venv venv
```

### 3. Activate Virtual Environment

Windows:

```bash
venv\Scripts\activate
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure Environment Variables

Create a `.env` file in the project root.

```env
DB_HOST=localhost
DB_USER=your_username
DB_PASSWORD=your_password
DB_NAME=attendance_db
```

### 6. Import Database

Import `database.sql` into MySQL Workbench.


## Model Files

Due to GitHub file size limitations, FaceNet model files are not included in this repository.

Download the required model files and place them in:

static/models/

Required files:
- facenet_model.h5
- facenet_weights.h5
- facenet_keras.h5


### 7. Run the Application

```bash
python app.py
```

### 8. Open in Browser

```text
http://127.0.0.1:5000
```

---

## Modules

### Admin Module

* Login
* Dashboard
* Manage Students
* Manage Teachers
* Attendance Monitoring

### Student Module

* Profile Management
* Attendance Tracking

### Teacher Module

* Student Monitoring
* Attendance Verification

### Face Recognition Module

* Face Detection
* Face Recognition
* Automatic Attendance Marking

---

## Database

The project uses MySQL for storing:

* Student Details
* Teacher Details
* Attendance Records
* User Information
* Face Recognition Data


## Future Enhancements

* Cloud Database Integration
* Mobile Application Support
* Real-time Notifications
* Multi-Camera Support
* Advanced Analytics Dashboard
* Face Mask Detection

---

## Privacy Notice

The original training dataset and personal user images used during development are not included in this repository for privacy and security reasons. Sample images and database schema are provided for demonstration purposes only.

---

## Author

**Yarasuri V N V Sai Sri Tejaswi**

Master of Computer Applications (MCA)

KL University

---

## License

This project is developed for educational and academic purposes.
