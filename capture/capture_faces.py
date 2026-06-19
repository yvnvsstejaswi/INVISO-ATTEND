import cv2
import os
import threading
from ultralytics import YOLO
import numpy as np

# Global variables for capture state
capture_lock = threading.Lock()
capture_state = {
    'active': False,
    'user_id': None,
    'user_name': None,
    'samples': 100,
    'count': 0,
    'dataset_dir': None,
    'last_frame': None
}

# Initialize YOLO model
model_path = os.path.join("static", "models", "yolov8n-face.pt")
if not os.path.exists(model_path):
    raise FileNotFoundError(f"Model file missing at: {model_path}")

face_detector = YOLO(model_path)

# NEW: Helper function to auto-adjust lighting
def enhance_lighting(frame):
    # Convert to YCrCb for brightness normalization
    ycrcb = cv2.cvtColor(frame, cv2.COLOR_BGR2YCrCb)
    y, cr, cb = cv2.split(ycrcb)
    y_eq = cv2.equalizeHist(y)
    ycrcb_eq = cv2.merge((y_eq, cr, cb))
    return cv2.cvtColor(ycrcb_eq, cv2.COLOR_YCrCb2BGR)

# NEW: Helper function to estimate brightness
def is_dark(frame, threshold=50):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    avg_brightness = np.mean(gray)
    return avg_brightness < threshold

def generate_frames():
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print("Failed to open camera.")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    no_face_counter = 0  # NEW: Track how many frames had no face

    try:
        while True:
            success, frame = cap.read()
            if not success:
                break

            frame = cv2.resize(frame, (640, 480))

            # Auto-adjust brightness and contrast
            frame = enhance_lighting(frame)

            with capture_lock:
                capture_state['last_frame'] = frame.copy()

            if capture_state['active'] and capture_state['count'] < capture_state['samples']:
                process_frame(frame)
            else:
                # NEW: Check if lighting is too dark and show warning
                if is_dark(frame):
                    cv2.putText(frame, "Warning: Low lighting detected", (10, 30),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)

            # Detect faces for user feedback only (optional)
            results = face_detector.predict(source=frame, conf=0.7, verbose=False, show=False)
            if results[0].boxes:
                no_face_counter = 0
            else:
                no_face_counter += 1
                if no_face_counter > 30:
                    cv2.putText(frame, "No face detected. Adjust position/lighting.", (10, 60),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

            ret, buffer = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')

    finally:
        cap.release()
        
def process_frame(frame):
    try:
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = face_detector.predict(
            source=rgb_frame,
            conf=0.7,
            verbose=False,
            show=False
        )

        if results[0].boxes:
            boxes = results[0].boxes.xyxy.cpu().numpy()
            confidences = results[0].boxes.conf.cpu().numpy()

            for box, conf in zip(boxes, confidences):
                if conf < 0.7:
                    continue

                x1, y1, x2, y2 = map(int, box[:4])
                h, w = frame.shape[:2]

                face_width = x2 - x1
                face_height = y2 - y1
                pad_x = int(0.20 * face_width)  
                pad_y = int(0.25 * face_height)  

                x1 = max(0, x1 - pad_x)
                y1 = max(0, y1 - pad_y)
                x2 = min(w-1, x2 + pad_x)  
                y2 = min(h-1, y2 + pad_y)  

                if x2 <= x1 or y2 <= y1:
                    continue

                face_roi = rgb_frame[y1:y2, x1:x2]
                if face_roi.size == 0:
                    continue

                resized_face = cv2.resize(face_roi, (160, 160))
                
                with capture_lock:
                    if capture_state['count'] >= capture_state['samples']:
                        capture_state['active'] = False
                        break
                    
                    img_path = os.path.join(
                        capture_state['dataset_dir'],
                        f"{capture_state['user_id']}_{capture_state['count']}.jpg"
                    )
                    cv2.imwrite(img_path, cv2.cvtColor(resized_face, cv2.COLOR_RGB2BGR))
                    capture_state['count'] += 1

                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(frame, 
                          f"Captured: {capture_state['count']}/{capture_state['samples']}",
                          (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1,
                          (0, 255, 0), 2)

    except Exception as e:
        print(f"Frame processing error: {str(e)}")