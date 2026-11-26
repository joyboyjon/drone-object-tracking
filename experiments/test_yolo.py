import time

import cv2
from ultralytics import YOLO

VIDEO_PATH = "videos/test1-Sinjuku-Tokyo.mp4"
MODEL_NAME = "models/yolo26n_visdrone_960.pt"
IMG_SIZE = 960
CONF_THRESHOLD = 0.4   # pragul de incredere (implicit in YOLO: 0.25)

# Numele claselor numarate; acopera atat modelele COCO, cat si VisDrone
PERSON_NAMES = {"person", "pedestrian", "people"}
CAR_NAMES = {"car"}

model = YOLO(MODEL_NAME)

# Aflam ce numere au aceste clase in modelul incarcat
person_ids = [i for i, name in model.names.items() if name in PERSON_NAMES]
car_ids = [i for i, name in model.names.items() if name in CAR_NAMES]
print(f"Clase persoane: {person_ids} | clase masini: {car_ids}")

video = cv2.VideoCapture(VIDEO_PATH)
if not video.isOpened():
    print(f"Nu pot deschide videoclipul: {VIDEO_PATH}")
    exit()

cv2.namedWindow("Test YOLO", cv2.WINDOW_NORMAL)

frame_count = 0
total_persons = 0
total_cars = 0
person_conf_sum = 0.0
start_time = time.time()
prev_time = start_time

while True:
    ok, frame = video.read()
    if not ok:
        break

    results = model(frame, imgsz=IMG_SIZE, conf=CONF_THRESHOLD, verbose=False)
    annotated = results[0].plot()

    classes = results[0].boxes.cls.int().tolist()
    confidences = results[0].boxes.conf.tolist()

    persons = 0
    cars = 0
    for cls, conf in zip(classes, confidences):
        if cls in person_ids:
            persons += 1
            person_conf_sum += conf
        elif cls in car_ids:
            cars += 1

    frame_count += 1
    total_persons += persons
    total_cars += cars

    now = time.time()
    fps = 1 / (now - prev_time)
    prev_time = now

    text = f"FPS: {fps:.1f} | Persoane: {persons} | Masini: {cars}"
    cv2.putText(annotated, text, (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

    cv2.imshow("Test YOLO", annotated)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

total_time = time.time() - start_time
video.release()
cv2.destroyAllWindows()

print(f"Model: {MODEL_NAME}, imgsz: {IMG_SIZE}, prag: {CONF_THRESHOLD}")
print(f"Cadre procesate: {frame_count}")
print(f"Medie persoane/cadru: {total_persons / frame_count:.1f}")
print(f"Medie masini/cadru: {total_cars / frame_count:.1f}")
if total_persons > 0:
    print(f"Incredere medie persoane: {person_conf_sum / total_persons:.2f}")
print(f"FPS mediu: {frame_count / total_time:.1f}")