import pandas as pd
import mysql.connector
from dotenv import load_dotenv
import os

# Database configuration
load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME")
}

def fetch_attendance_data():
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        query = """
            SELECT user_id, username, role, status, timestamp 
            FROM attendance  # <-- Fetch full timestamp
        """
        df = pd.read_sql(query, conn)
        conn.close()
        return df
    except Exception as e:
        print(f"Database error: {e}")
        return pd.DataFrame()

def process_data(df):
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df['date'] = df['timestamp'].dt.date

    df_sorted = df.sort_values(by=['user_id', 'date', 'timestamp'], ascending=[True, True, False])
    df_latest = df_sorted.drop_duplicates(subset=['user_id', 'date'], keep='first')

    grouped = df_latest.groupby(['user_id', 'username', 'role']).apply(
        lambda x: pd.Series({
            'present_dates': x[x['status'].str.strip().str.lower() == 'present']['date'].astype(str).tolist(),
            'absent_dates': x[x['status'].str.strip().str.lower() == 'absent']['date'].astype(str).tolist(),
            'total_present': (x['status'].str.strip().str.lower() == 'present').sum(),
            'total_absent': (x['status'].str.strip().str.lower() == 'absent').sum(),
        })
    ).reset_index()

    total_days = grouped['total_present'] + grouped['total_absent']
    grouped['attendance_percentage'] = (grouped['total_present'] / total_days.replace(0, 1) * 100).round(2)
    
    return grouped

def generate_excel_report():
    df = fetch_attendance_data()
    if df.empty:
        print("No attendance data found.")
        return

    processed_df = process_data(df)
    students = processed_df[processed_df['role'].str.strip().str.lower() == 'student']
    teachers = processed_df[processed_df['role'].str.strip().str.lower() == 'teacher']

    with pd.ExcelWriter('attendance_report.xlsx') as writer:
        students.to_excel(writer, sheet_name='Students', index=False,
                          columns=['user_id', 'username', 'role', 'present_dates', 
                                   'absent_dates', 'total_present', 'total_absent', 
                                   'attendance_percentage'])
        teachers.to_excel(writer, sheet_name='Teachers', index=False,
                          columns=['user_id', 'username', 'role', 'present_dates', 
                                   'absent_dates', 'total_present', 'total_absent', 
                                   'attendance_percentage'])

if __name__ == "__main__":
    generate_excel_report()
    print("Excel report generated successfully!")