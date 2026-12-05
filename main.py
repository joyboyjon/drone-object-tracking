import math
import threading
import time

from ultralytics import YOLO

from drone_tracker.video_source import VideoSource
from drone_tracker.tracks import extract_tracks
from drone_tracker.target_selector import TargetSelector
from drone_tracker.drawing import (draw_tracks, draw_motion,
                                   draw_crosshair, draw_view_box)
from drone_tracker.motion import MotionAnalyzer
from drone_tracker.virtual_drone import VirtualDrone
from drone_tracker.web_server import SharedState, create_app

VIDEO_PATH = "videos/test1-Sinjuku-Tokyo.mp4"
MODEL_NAME = "models/yolo26n_visdrone_960.pt"
IMG_SIZE = 960
TRACKED_CLASSES = [0, 1, 3]  # VisDrone: 0 = pedestrian, 1 = people, 3 = car
TRACKER_CONFIG = "config/bytetrack_custom.yaml"

TARGET_CLASSES = [0, 1]      # tinta: persoane (pedestrian si people)
SIZE_RULE = "largest"
MAX_LOST_FRAMES = 60
MIN_TARGET_CONF = 0.4     # incredere minima la alegerea automata a tintei
EDGE_MARGIN = 30          # zona de langa marginea imaginii dronei, evitata la alegere
EDGE_LOST_FRAMES = 10     # cat asteptam o tinta disparuta langa margine

# Drona virtuala
VIEW_SIZE = (640, 303)            # marimea imaginii vazute de drona (px)
SCENE_BOUNDS = (102, 0, 1178, 606)  # zona utila a scenei (fara benzile negre); None = tot cadrul
PID_KP = 2.0              # cat de tare reactioneaza drona la distanta fata de centru
PID_KI = 0.0
PID_KD = 0.1              # franeaza miscarea, ca drona sa nu oscileze
MAX_SPEED = 300           # viteza maxima a dronei (px/s in scena)
DEAD_ZONE = 8             # erori mai mici de atat sunt ignorate (px)


def run_tracking(state):
    """Ruleaza teste unul dupa altul, la comenzile din pagina web."""
    while True:
        state.playing.wait()      # asteptam butonul Start sau Reia testul
        state.take_restart()      # stergem o eventuala cerere veche de reluare
        finished = run_test(state)
        if finished:
            state.add_event("Clip terminat. Apasa 'Reia testul' pentru o noua rulare.")
            state.playing.clear()


def run_test(state):
    """O rulare completa a clipului.
    Returneaza True daca clipul s-a terminat, False daca a fost intrerupt."""
    # Obiecte noi la fiecare test: clipul porneste de la inceput,
    # iar trackerul, tinta, traseele si drona sunt resetate
    model = YOLO(MODEL_NAME)
    source = VideoSource(VIDEO_PATH)
    bounds = SCENE_BOUNDS or (0, 0, source.width, source.height)
    drone = VirtualDrone(VIEW_SIZE, bounds, kp=PID_KP, ki=PID_KI, kd=PID_KD,
                         max_speed=MAX_SPEED, dead_zone=DEAD_ZONE)
    selector = TargetSelector(TARGET_CLASSES, SIZE_RULE, MAX_LOST_FRAMES,
                              min_confidence=MIN_TARGET_CONF,
                              edge_margin=EDGE_MARGIN,
                              edge_lost_frames=EDGE_LOST_FRAMES,
                              frame_size=VIEW_SIZE)
    motion = MotionAnalyzer(source.fps, history_size=None, speed_window=20)
    dt = 1 / source.fps        # timpul dintre doua cadre ale clipului (secunde)
    state.add_event(f"--- Test nou | sursa: {source.width}x{source.height}, "
                    f"{source.fps:.0f} FPS | imagine drona: {VIEW_SIZE[0]}x{VIEW_SIZE[1]} ---")

    prev_time = time.time()
    frame_index = 0           # numarul cadrului curent
    last_target_id = None     # tinta din cadrul anterior
    last_lost_frames = 0      # de cate cadre lipsea tinta in cadrul anterior
    frames_with_target = 0    # in cate cadre tinta a fost vizibila
    targets_chosen = 0        # cate tinte au fost alese in total
    last_confidence = 0.0     # increderea tintei in ultimul cadru in care a fost vazuta
    target_losses = 0         # de cate ori a fost pierduta tinta
    error_sum = 0.0           # suma distantelor tinta-centru (pentru eroarea medie)

    while True:
        state.playing.wait()      # pe pauza, bucla asteapta aici
        if state.take_restart():
            source.release()
            state.add_event(f"[cadru {frame_index}] Test intrerupt pentru reluare")
            return False

        frame = source.read()
        if frame is None:
            break
        frame_index += 1

        # Detectia si urmarirea ruleaza pe scena (coordonate fixe pentru tracker);
        # drona "vede" doar obiectele din fereastra ei
        results = model.track(
            frame,
            imgsz=IMG_SIZE,
            classes=TRACKED_CLASSES,
            persist=True,
            tracker=TRACKER_CONFIG,
            verbose=False,
        )
        scene_tracks = extract_tracks(results[0])
        view_tracks = drone.visible_tracks(scene_tracks)

        # Alegere manuala: click primit din pagina web (pe imaginea dronei)
        point = state.pop_click()
        if point is not None:
            x, y = point
            chosen = selector.select_at(x, y, view_tracks)
            if chosen is not None:
                state.add_event(f"[cadru {frame_index}] Click la ({x}, {y}): "
                                f"tinta aleasa manual id {chosen.track_id}")
            else:
                state.add_event(f"[cadru {frame_index}] Click la ({x}, {y}): "
                                f"niciun obiect in apropiere")

        target = selector.update(view_tracks)                  # coordonatele dronei
        scene_target = None
        if target is not None:
            scene_target = next(t for t in scene_tracks if t.track_id == target.track_id)
        motion.update(scene_tracks, scene_target, frame_index)

        # Pozitia dronei, inainte de miscare (pentru desenare)
        offset = drone.offset
        error = drone.update(target, dt)                       # PID: misca drona
        if error is not None:
            error_sum += math.hypot(*error)

        # 1. Tinta veche a fost abandonata (a lipsit prea mult)
        if last_target_id is not None and selector.target_id != last_target_id:
            state.add_event(f"[cadru {frame_index}] Tinta id {last_target_id} abandonata")
            last_target_id = None

        # 2. Tinta este vizibila: este noua sau a fost regasita
        if target is not None:
            frames_with_target += 1
            if target.track_id != last_target_id:
                targets_chosen += 1
                state.add_event(f"[cadru {frame_index}] Tinta noua: id {target.track_id} | "
                                f"arie {target.area} px | centru {target.center} | "
                                f"incredere {target.confidence:.2f}")
            elif last_lost_frames > 0:
                state.add_event(f"[cadru {frame_index}] Tinta id {target.track_id} "
                                f"regasita dupa {last_lost_frames} cadre | "
                                f"incredere {target.confidence:.2f}")
            last_target_id = target.track_id
            last_confidence = target.confidence

        # 3. Tinta tocmai a disparut in acest cadru
        elif selector.target_id is not None and selector.lost_frames == 1:
            target_losses += 1
            state.add_event(f"[cadru {frame_index}] Tinta id {selector.target_id} pierduta | "
                            f"ultima incredere {last_confidence:.2f}")

        last_lost_frames = selector.lost_frames

        # Imaginea dronei: decupajul ferestrei, cu obiectele vizibile si crucea
        x0, y0 = offset
        drone_img = frame[y0:y0 + VIEW_SIZE[1], x0:x0 + VIEW_SIZE[0]].copy()
        draw_tracks(drone_img, view_tracks, target)
        if target is not None:
            trajectory = [(px - x0, py - y0) for px, py in motion.trajectory()]
            draw_motion(drone_img, trajectory, target.center, motion.velocity())
        draw_crosshair(drone_img)

        # Scena completa: toate obiectele, traseul si zona vazuta de drona
        scene_img = frame.copy()
        draw_tracks(scene_img, scene_tracks, scene_target)
        if scene_target is not None:
            draw_motion(scene_img, motion.trajectory(), scene_target.center,
                        motion.velocity())
        draw_view_box(scene_img, offset, VIEW_SIZE)

        now = time.time()
        fps = 1 / (now - prev_time)
        prev_time = now

        if target is not None:
            status = f"Tinta: id {target.track_id}"
        elif selector.target_id is not None:
            status = f"Tinta pierduta ({selector.lost_frames} cadre)"
        else:
            status = "Caut tinta..."

        if error is not None:
            drone_text = (f"| Drona: eroare centrare {math.hypot(*error):.0f} px, "
                          f"viteza ({drone.vx:.0f}, {drone.vy:.0f}) px/s")
        else:
            drone_text = "| Drona: pe loc"

        state.set_frame("drone", drone_img)
        state.set_frame("scene", scene_img)
        state.set_status({
            "fps": round(fps, 1),
            "objects": len(view_tracks),
            "frame": frame_index,
            "target": status,
            "motion": motion.describe() if target is not None else "",
            "drone": drone_text,
        })

    source.release()
    state.add_event("--- Rezumat ---")
    state.add_event(f"Cadre procesate: {frame_index}")
    state.add_event(f"Tinte alese: {targets_chosen}")
    state.add_event(f"Pierderi ale tintei: {target_losses}")
    if frame_index > 0:
        percent = 100 * frames_with_target / frame_index
        state.add_event(f"Cadre cu tinta vizibila: {frames_with_target} ({percent:.0f}%)")
    if frames_with_target > 0:
        state.add_event(f"Eroare medie de centrare: {error_sum / frames_with_target:.0f} px")
    return True


if __name__ == "__main__":
    state = SharedState()
    worker = threading.Thread(target=run_tracking, args=(state,), daemon=True)
    worker.start()

    app = create_app(state)
    print("Deschide in browser: http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, threaded=True)