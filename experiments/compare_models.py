import cv2
from ultralytics import YOLO

VIDEO_PATH = "videos/test1-Sinjuku-Tokyo.mp4"
OUTPUT_PATH = "videos/comparatie_modele.mp4"
SNAPSHOT_FRAMES = {100, 300, 500}        # cadre salvate si ca imagini
SNAPSHOT_PREFIX = "docs/comparatie_cadru"
CONF_THRESHOLD = 0.4

# (eticheta afisata, fisierul modelului, rezolutia de rulare)
MODELS = [
    ("1. yolo11n COCO, 1280", "yolo11n.pt", 1280),
    ("2. yolo26n COCO, 1280", "yolo26n.pt", 1280),
    ("3. yolo26n VisDrone rafinat, 960", "models/yolo26n_visdrone_960.pt", 960),
]

PERSON_NAMES = {"person", "pedestrian", "people"}


def combine(panels):
    """Aseaza imaginile: 4 imagini intr-o grila 2x2, altfel una langa alta."""
    if len(panels) == 4:
        top = cv2.hconcat(panels[:2])
        bottom = cv2.hconcat(panels[2:])
        return cv2.vconcat([top, bottom])
    return cv2.hconcat(panels)


def main():
    # Incarcam modelele si aflam clasele de persoane pentru fiecare
    loaded = []
    for label, path, imgsz in MODELS:
        model = YOLO(path)
        person_ids = [i for i, n in model.names.items() if n in PERSON_NAMES]
        loaded.append((label, model, imgsz, person_ids))

    video = cv2.VideoCapture(VIDEO_PATH)
    if not video.isOpened():
        print(f"Nu pot deschide videoclipul: {VIDEO_PATH}")
        return
    fps = video.get(cv2.CAP_PROP_FPS)

    writer = None                        # se creeaza la primul cadru
    totals = [0] * len(loaded)           # total persoane pentru fiecare model
    frame_index = 0
    cv2.namedWindow("Comparatie", cv2.WINDOW_NORMAL)

    while True:
        ok, frame = video.read()
        if not ok:
            break
        frame_index += 1

        panels = []
        for k, (label, model, imgsz, person_ids) in enumerate(loaded):
            result = model(frame, imgsz=imgsz, conf=CONF_THRESHOLD, verbose=False)[0]
            classes = result.boxes.cls.int().tolist()
            persons = sum(1 for c in classes if c in person_ids)
            totals[k] += persons

            panel = result.plot(labels=False)   # doar chenarele, fara text
            # Banda neagra sus, ca textul sa se citeasca bine
            cv2.rectangle(panel, (0, 0), (panel.shape[1], 60), (0, 0, 0), -1)
            cv2.putText(panel, f"{label} | persoane: {persons}", (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
            panels.append(panel)

        combined = combine(panels)

        if writer is None:
            height, width = combined.shape[:2]
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(OUTPUT_PATH, fourcc, fps, (width, height))
        writer.write(combined)

        if frame_index in SNAPSHOT_FRAMES:
            cv2.imwrite(f"{SNAPSHOT_PREFIX}_{frame_index}.jpg", combined)

        if frame_index % 50 == 0:
            print(f"Cadru {frame_index}")

        cv2.imshow("Comparatie", combined)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    video.release()
    if writer is not None:
        writer.release()
    cv2.destroyAllWindows()

    print(f"\nVideo salvat in {OUTPUT_PATH}")
    print(f"Prag de incredere: {CONF_THRESHOLD}")
    for (label, _, _, _), total in zip(loaded, totals):
        print(f"{label}: {total / frame_index:.1f} persoane/cadru")


if __name__ == "__main__":
    main()