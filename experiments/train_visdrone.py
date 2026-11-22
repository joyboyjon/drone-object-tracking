from ultralytics import YOLO

MODEL_NAME = "models/yolo26n_visdrone_640.pt"
DATA = "VisDrone.yaml"
IMG_SIZE = 960

# Antrenarea completa: toate imaginile, limitata la un numar de ore
FRACTION = 1.0
EPOCHS = 100        # maxim teoretic; limita reala este TIME_HOURS
TIME_HOURS = 60     # antrenarea se opreste singura dupa acest numar de ore

# Reluarea unei antrenari intrerupte: RESUME = True si numele antrenarii
RESUME = False
RUN_NAME = "visdrone_960_rafinare"


def main():
    if RESUME:
        # Continuam de la ultima epoca terminata, cu aceleasi setari
        model = YOLO(f"runs/detect/visdrone/{RUN_NAME}/weights/last.pt")
        model.train(resume=True)
        return

    model = YOLO(MODEL_NAME)
    model.train(
        data=DATA,
        epochs=EPOCHS,
        time=TIME_HOURS,
        imgsz=IMG_SIZE,
        fraction=FRACTION,
        device="cpu",
        batch=16,
        workers=4,
        project="visdrone",
        name=RUN_NAME,
    )


if __name__ == "__main__":
    main()