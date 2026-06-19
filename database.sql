CREATE DATABASE attendance_db;
USE attendance_db;

CREATE TABLE users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    password VARCHAR(100) NOT NULL,
    role ENUM('admin', 'student', 'teacher') NOT NULL,
    full_name VARCHAR(100),
    email VARCHAR(100) UNIQUE,
    phone VARCHAR(20),
    face_image LONGBLOB,  -- Store user's face image
    gender ENUM('male', 'female') NOT NULL
);

CREATE TABLE students (
    user_id INT UNIQUE,
    username VARCHAR(100) NOT NULL,
    full_name VARCHAR(100),
    email VARCHAR(100) UNIQUE NOT NULL,
    phone VARCHAR(20),
    face_image LONGBLOB,  -- Store student's face image
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    gender ENUM('male', 'female') NOT NULL
);

CREATE TABLE teachers (
    user_id INT UNIQUE,
    username VARCHAR(100) NOT NULL,
    full_name VARCHAR(100),
    email VARCHAR(100) UNIQUE NOT NULL,
    phone VARCHAR(20),
    face_image LONGBLOB,  -- Store teacher's face image
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    gender ENUM('male', 'female') NOT NULL
);

CREATE TABLE attendance (
    attendance_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,  -- NULL for unknown persons
    username VARCHAR(100),  -- NULL for unknown persons
    role ENUM('student', 'teacher', 'admin', 'unknown') DEFAULT 'unknown',  -- 'unknown' for unknown persons
    unknown_id INT,  -- NULL for known users
    unknown_name VARCHAR(100),  -- NULL for known users
    status ENUM('present', 'absent', 'late') DEFAULT 'present',
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL,
    FOREIGN KEY (unknown_id) REFERENCES unknown_persons(unknown_id) ON DELETE CASCADE
);

CREATE TABLE unknown_persons (
    unknown_id INT AUTO_INCREMENT PRIMARY KEY,
    unknown_name VARCHAR(100) DEFAULT NULL,
    face_image LONGBLOB,  -- Store unknown person's face image
    gender ENUM('male', 'female', 'unknown') DEFAULT 'unknown'
);

CREATE TABLE unknown_attendance (
    attendance_id INT AUTO_INCREMENT PRIMARY KEY,
    unknown_id INT NOT NULL,
    unknown_name VARCHAR(100) DEFAULT NULL,
    status ENUM('present', 'absent', 'late') DEFAULT 'present',
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (unknown_id) REFERENCES unknown_persons(unknown_id) ON DELETE CASCADE
);

CREATE TABLE reports (
    report_id INT PRIMARY KEY AUTO_INCREMENT,
    user_id INT,
    generated_date DATETIME DEFAULT CURRENT_TIMESTAMP,
    report_data BLOB,
    report_type ENUM('daily', 'weekly', 'monthly'),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE admin_details_table (
    id INT AUTO_INCREMENT PRIMARY KEY,

    -- Personal Information
    first_name VARCHAR(100),
    middle_name VARCHAR(100),
    last_name VARCHAR(100),
    gender VARCHAR(10),
    father_name VARCHAR(100),
    mother_name VARCHAR(100),
    dob DATE,
    blood_group VARCHAR(5),
    marital_status VARCHAR(20),
    mother_tongue VARCHAR(50),
    cast_category VARCHAR(50),

    -- Contact Information
    email VARCHAR(120) UNIQUE,
    alternate_email VARCHAR(120),
    phone_number VARCHAR(20),
    alternate_phone_number VARCHAR(20),

    -- Address Information
    current_address TEXT,
    permanent_address TEXT,
    city VARCHAR(100),
    state VARCHAR(100),
    country VARCHAR(100),
    postal_code VARCHAR(20),

    -- Additional Information
    identification_mark VARCHAR(200),
    disability VARCHAR(100),
    height VARCHAR(20),
    weight VARCHAR(20),
    religion VARCHAR(50),
    nationality VARCHAR(50),
    qualification VARCHAR(100),
    languages_known VARCHAR(200),

    -- Profile Photo
    profile_pic VARCHAR(255),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE student_profile (
    id INT AUTO_INCREMENT PRIMARY KEY,

    -- Personal Information
    first_name VARCHAR(100),
    middle_name VARCHAR(100),
    last_name VARCHAR(100),
    gender VARCHAR(10),
    father_name VARCHAR(100),
    mother_name VARCHAR(100),
    dob DATE,
    blood_group VARCHAR(5),
    marital_status VARCHAR(20),
    mother_tongue VARCHAR(50),
    cast_category VARCHAR(50),

    -- Contact Information
    email VARCHAR(120) UNIQUE,
    alternate_email VARCHAR(120),
    phone_number VARCHAR(20),
    alternate_phone_number VARCHAR(20),

    -- Address Information
    current_address TEXT,
    permanent_address TEXT,
    city VARCHAR(100),
    state VARCHAR(100),
    country VARCHAR(100),
    postal_code VARCHAR(20),

    -- Additional Information
    identification_mark VARCHAR(200),
    disability VARCHAR(100),
    height VARCHAR(20),
    weight VARCHAR(20),
    religion VARCHAR(50),
    nationality VARCHAR(50),
    qualification VARCHAR(100),
    languages_known VARCHAR(200),

    -- Profile Photo
    profile_pic VARCHAR(255),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE feedback (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(100) NOT NULL,
    user_id INT NOT NULL,
    role VARCHAR(50) NOT NULL,
    message TEXT NOT NULL,
    submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE teacher_profile (
    id INT AUTO_INCREMENT PRIMARY KEY,

    -- Personal Information
    first_name VARCHAR(100),
    middle_name VARCHAR(100),
    last_name VARCHAR(100),
    gender VARCHAR(10),
    father_name VARCHAR(100),
    mother_name VARCHAR(100),
    dob DATE,
    blood_group VARCHAR(5),
    marital_status VARCHAR(20),
    mother_tongue VARCHAR(50),
    cast_category VARCHAR(50),

    -- Contact Information
    email VARCHAR(120) UNIQUE,
    alternate_email VARCHAR(120),
    phone_number VARCHAR(20),
    alternate_phone_number VARCHAR(20),

    -- Address Information
    current_address TEXT,
    permanent_address TEXT,
    city VARCHAR(100),
    state VARCHAR(100),
    country VARCHAR(100),
    postal_code VARCHAR(20),

    -- Additional Information
    identification_mark VARCHAR(200),
    disability VARCHAR(100),
    height VARCHAR(20),
    weight VARCHAR(20),
    religion VARCHAR(50),
    nationality VARCHAR(50),
    qualification VARCHAR(100),
    languages_known VARCHAR(200),

    -- Profile Photo
    profile_pic VARCHAR(255),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE students_details_table (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE,
    dob DATE,
    gender VARCHAR(20),
    phone VARCHAR(20),
    program VARCHAR(100),
    admission_date DATE,
    campus VARCHAR(100),
    address TEXT,
    father_name VARCHAR(100),
    mother_name VARCHAR(100),
    qualification VARCHAR(100)
);

CREATE TABLE teachers_details_table (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE,
    dob DATE,
    gender VARCHAR(20),
    phone VARCHAR(20),
    address TEXT,
    qualification VARCHAR(100)
);