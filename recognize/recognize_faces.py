import cv2
import os
from dotenv import load_dotenv
import numpy as np
import mysql.connector
import tensorflow as tf
import tensorflow_addons as tfa
from tensorflow.keras.models import load_model
from ultralytics import YOLO
from deep_sort_realtime.deepsort_tracker import DeepSort
from collections import deque, defaultdict
from train.train_model import TripletSemiHardLoss
from tensorflow.keras.applications.inception_resnet_v2 import preprocess_input
import threading

RECOGNITION_HISTORY_LENGTH = 10
recognition_history = defaultdict(lambda: deque(maxlen=RECOGNITION_HISTORY_LENGTH))

recognition_state = {
    'active': False,
    'processed_users': set(),
    'lock': threading.Lock()
}

custom_objects = {
    'TripletSemiHardLoss': TripletSemiHardLoss,
    'triplet_semihard_loss': tfa.losses.triplet_semihard_loss,
    'Adam': tf.keras.optimizers.Adam
}

model_path = 'static/models/facenet_model.h5'
yolo_path = 'static/models/yolov8n-face.pt'

if not os.path.exists(model_path) or not os.path.exists(yolo_path):
    raise FileNotFoundError("Required model files missing")

facenet = load_model(model_path, custom_objects=custom_objects)
face_detector = YOLO(yolo_path)
tracker = DeepSort(max_age=30)

def get_user_embeddings():
    

    load_dotenv()

    DB_CONFIG = {
        "host": os.getenv("DB_HOST"),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
        "database": os.getenv("DB_NAME")
    }

    db = mysql.connector.connect(**DB_CONFIG)
    
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT user_id, username, role FROM users")
    users = cursor.fetchall()
    cursor.close()
    conn.close()

    embeddings = []
    dataset_dir = os.path.join("Data", "dataset")
    for user in users:
        user_dir = os.path.join(dataset_dir, f"user_{user['user_id']}_{user['username']}")
        if not os.path.exists(user_dir):
            continue
        user_embeddings = []
        for img_file in os.listdir(user_dir):
            img_path = os.path.join(user_dir, img_file)
            img = cv2.imread(img_path)
            if img is None:
                continue
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            img = cv2.resize(img, (160, 160))
            img = preprocess_input(img) 
            input_array = np.expand_dims(img, axis=0)
            embedding = facenet.predict(input_array, verbose=0)[0]
            user_embeddings.append(embedding)
        if user_embeddings:
            avg_embedding = np.mean(user_embeddings, axis=0)
            avg_embedding = avg_embedding / np.linalg.norm(avg_embedding)
            embeddings.append({
                **user,
                'embedding': avg_embedding
            })
    return embeddings

user_embeddings = get_user_embeddings()

def compute_iou(boxA, boxB):
    xA = max(boxA[0], boxB[0])
    yA = max(boxA[1], boxB[1])
    xB = min(boxA[2], boxB[2])
    yB = min(boxA[3], boxB[3])
    interArea = max(0, xB - xA) * max(0, yB - yA)
    boxAArea = (boxA[2] - boxA[0]) * (boxA[3] - boxA[1])
    boxBArea = (boxB[2] - boxB[0]) * (boxB[3] - boxB[1])
    iou = interArea / float(boxAArea + boxBArea - interArea + 1e-5)
    return iou

def filter_overlapping_boxes(boxes, labels, iou_threshold=0.5):
    indices = sorted(range(len(boxes)), key=lambda i: (boxes[i][2]-boxes[i][0])*(boxes[i][3]-boxes[i][1]), reverse=True)
    
    filtered_boxes = []
    filtered_labels = []
    used = set()
    
    for i in indices:
        if i in used:
            continue
        current_box = boxes[i]
        current_label = labels[i]
        filtered_boxes.append(current_box)
        filtered_labels.append(current_label)
        used.add(i)
        
        for j in indices:
            if j in used or j == i:
                continue
            other_box = boxes[j]
            if compute_iou(current_box, other_box) > iou_threshold:
                used.add(j)
    
    return list(zip(filtered_boxes, filtered_labels))

def recognize_faces(frame):
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = face_detector.predict(rgb_frame, conf=0.5, iou=0.5, verbose=False)
    boxes = results[0].boxes.xyxy.cpu().numpy() if results and results[0].boxes is not None else []
    
    yolo_boxes = []
    confidences = []
    for box in boxes:
        x1, y1, x2, y2 = map(int, box)
        conf = results[0].boxes.conf.cpu().numpy()[0]  
        yolo_boxes.append((x1, y1, x2, y2))
        confidences.append(conf)

    detections = [([x1, y1, x2, y2], conf, 'face') for (x1, y1, x2, y2), conf in zip(yolo_boxes, confidences)]
    tracks = tracker.update_tracks(detections, frame=frame)

    face_imgs = []
    face_positions = []
    track_ids = []

    for track, (x1, y1, x2, y2) in zip(tracks, yolo_boxes):  
        if not track.is_confirmed():
            continue
        track_id = track.track_id
        face_img = rgb_frame[y1:y2, x1:x2]
        if face_img.size == 0:
            continue
        processed_face = cv2.resize(face_img, (160, 160))
        processed_face = preprocess_input(processed_face)
        face_imgs.append(processed_face)
        face_positions.append((x1, y1, x2, y2))  
        track_ids.append(track_id)

    labels = []
    draw_boxes = []
    draw_labels = []

    if not face_imgs:
        return frame, []

    face_imgs = np.array(face_imgs)
    embeddings = facenet.predict(face_imgs, verbose=0)
    embeddings = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)

    for embedding, (x1, y1, x2, y2), track_id in zip(embeddings, face_positions, track_ids):
        best_similarity = -1
        best_user = None
        for user in user_embeddings:
            stored_embedding = user['embedding']
            similarity = np.dot(embedding, stored_embedding)
            if similarity > best_similarity:
                best_similarity = similarity
                best_user = user

        threshold = 0.65
        if best_user is not None:
            if best_user['role'] == 'student':
                threshold = 0.55
            elif best_user['role'] == 'teacher':
                threshold = 0.7
            else:
                threshold = 0.65  

            if best_similarity >= threshold:
                user_id = best_user['user_id']
                username = best_user['username']
                role = best_user['role']
                label = f"{user_id} - {username} - {role}"
                color = (0, 255, 0)
            else:
                label = "Unknown"
                color = (0, 0, 255)
        else:
            label = "Unknown"
            color = (0, 0, 255)

        label += f" ({best_similarity:.2f})"
        print(f"Best similarity for track {track_id}: {best_similarity:.2f} - {label}")

        cv2.putText(frame, f"DB Users: {len(user_embeddings)}", (10, 30), 
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 2)

        recognition_history[track_id].append(label)
        # Smoothing
        if recognition_history[track_id]:
            label_counts = defaultdict(int)
            for lbl in recognition_history[track_id]:
                label_counts[lbl] += 1
            smoothed_label = max(label_counts, key=label_counts.get)
            if label_counts[smoothed_label] < 3:
                smoothed_label = label
        else:
            smoothed_label = recognition_history[track_id][-1]

        draw_boxes.append((x1, y1, x2, y2))
        draw_labels.append(smoothed_label)

    # Filter overlapping boxes/labels
    filtered = filter_overlapping_boxes(draw_boxes, draw_labels, iou_threshold=0.3)
    for (x1, y1, x2, y2), smoothed_label in filtered:
        color = (0, 255, 0) if smoothed_label != "Unknown" else (0, 0, 255)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.putText(frame, smoothed_label, (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        labels.append(((x1, y1, x2, y2), smoothed_label))

    return frame, labels

def generate_recognition_frames():
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    try:
        while True:
            success, frame = cap.read()
            if not success:
                break
            
            with recognition_state['lock']:
                if recognition_state['active']:
                    processed_frame, labels = recognize_faces(frame)
                    frame = processed_frame

            ret, buffer = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
    
    finally:
        cap.release()