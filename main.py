import math
import threading
import time

import numpy as np
from ultralytics import YOLO

from drone_tracker.video_source import VideoSource
from drone_tracker.tracks import extract_tracks
from drone_tracker.target_selector import TargetSelector
from drone_tracker.drawing import (draw_tracks, draw_motion,
                                   draw_crosshair, draw_view_box)
from drone_tracker.motion import MotionAnalyzer
from drone_tracker.virtual_drone import VirtualDrone
from drone_tracker.web_server import SharedState, create_app
from drone_tracker.mqtt_link import (MqttLink, TOPIC_TELEMETRY, TOPIC_EVENTS,
                                     TOPIC_STATE, TOPIC_COMMANDS)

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

# Modul de rulare:
#   "test"    = fiecare cadru este procesat; pauza si reluare (rezultate repetabile)
#   "misiune" = imagine in timp real, ca de la o camera reala: cadrele pe care
#               procesarea nu le poate prinde sunt sarite; fara pauza si reluare
MODE = "misiune"

# Comunicatia MQTT (brokerul Mosquitto)
MQTT_HOST = "localhost"
MQTT_PORT = 1883


# ---------- Partea dronei: trimite date si primeste comenzi prin MQTT ----------

def report(link, text):
    """Trimite un eveniment (mesaj pentru consola) catre statia de la sol."""
    link.publish(TOPIC_EVENTS, {"text": text})


def publish_running(state, link):
    """Anunta statia de la sol daca drona ruleaza sau e pe pauza."""
    link.publish(TOPIC_STATE, {"running": state.playing.is_set()}, retain=True)


def handle_command(state, link, data):
    """Executa o comanda primita de la statia de la sol."""
    action = data.get("action")
    if action == "start":
        state.playing.set()
    elif action in ("pause", "restart") and MODE == "misiune":
        # In misiune timpul nu poate fi oprit sau dat inapoi
        report(link, f"[{time.strftime('%H:%M:%S')}] Comanda '{action}' "
                     f"nu este disponibila in modul misiune")
    elif action == "pause":
        state.playing.clear()
    elif action == "restart":
        state.request_restart()
    elif action == "click":
        with state.lock:
            state.click = (int(data["x"]), int(data["y"]))
    elif action in ("mode", "move", "zoom", "release"):
        # Comenzile de zbor sunt executate in bucla de procesare, la cadrul urmator
        state.push_drone_command(data)
    publish_running(state, link)


def run_tracking(state, link):
    """Ruleaza teste unul dupa altul, la comenzile primite prin MQTT."""
    while True:
        state.playing.wait()      # asteptam butonul Start sau Reia testul
        state.take_restart()      # stergem o eventuala cerere veche de reluare
        finished = run_test(state, link)
        if finished:
            if MODE == "misiune":
                report(link, "Misiune incheiata. Apasa 'Start misiune' pentru o misiune noua.")
            else:
                report(link, "Clip terminat. Apasa 'Reia testul' pentru o noua rulare.")
            state.playing.clear()
            publish_running(state, link)


def run_test(state, link):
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
    # Incalzirea modelului: prima detectie dureaza mult (biblioteca isi pregateste
    # calculele). O facem pe o imagine goala, inainte sa porneasca ceasul misiunii,
    # ca primul cadru real sa nu fie intarziat.
    blank = np.zeros((source.height, source.width, 3), dtype=np.uint8)
    model.track(blank, imgsz=IMG_SIZE, classes=TRACKED_CLASSES, persist=True,
                tracker=TRACKER_CONFIG, verbose=False)

    # Stergem comenzile si click-urile ramase din rularea anterioara
    state.pop_drone_commands()
    state.pop_click()
    title = "Misiune noua" if MODE == "misiune" else "Test nou"
    report(link, f"--- {title} | sursa: {source.width}x{source.height}, "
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
    error_frames = 0          # in cate cadre a fost masurata eroarea (mod AUTO)
    flight_mode = "auto"      # "auto" = drona urmareste tinta; "manual" = operatorul
    processed_frames = 0      # cate cadre au fost procesate (in misiune, unele sunt sarite)
    frames_skipped = 0        # cadre sarite in modul misiune
    prev_frame_index = 0      # ultimul cadru procesat (pentru timpul dintre cadre)
    target_since = None       # cadrul de la care este urmarita tinta curenta
    mission_start = time.time()

    def prefix():
        """Inceputul mesajelor: ora reala in misiune, numarul cadrului in test."""
        if MODE == "misiune":
            return f"[{time.strftime('%H:%M:%S')}]"
        return f"[cadru {frame_index}]"

    while True:
        state.playing.wait()      # pe pauza, bucla asteapta aici
        if state.take_restart():
            source.release()
            report(link, f"{prefix()} Test intrerupt pentru reluare")
            return False

        if MODE == "misiune":
            # Timp real: cadrul care ar trebui afisat acum, dupa timpul scurs.
            # Cadrele ramase in urma sunt sarite (citite, dar neprocesate).
            due = int((time.time() - mission_start) * source.fps) + 1
            ended = False
            while frame_index + 1 < due:
                if not source.capture.grab():
                    ended = True
                    break
                frame_index += 1
                frames_skipped += 1
            if ended:
                break

        frame = source.read()
        if frame is None:
            break
        frame_index += 1
        processed_frames += 1
        # Timpul (in clip) scurs de la cadrul procesat anterior
        dt = (frame_index - prev_frame_index) / source.fps
        prev_frame_index = frame_index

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

        # Comenzi de zbor primite de la statia de la sol (prin MQTT)
        for cmd in state.pop_drone_commands():
            action = cmd["action"]
            if action == "mode":
                flight_mode = "manual" if cmd.get("value") == "manual" else "auto"
                report(link, f"{prefix()} Mod de zbor: {flight_mode.upper()}")
            elif action == "move":
                if flight_mode == "auto":
                    # Operatorul preia controlul: trecem automat in modul manual
                    flight_mode = "manual"
                    report(link, f"{prefix()} Mod de zbor: MANUAL")
                drone.move(int(cmd.get("dx", 0)), int(cmd.get("dy", 0)))
            elif action == "zoom":
                old_zoom = drone.zoom
                zoom = drone.change_zoom(int(cmd.get("value", 0)))
                if zoom != old_zoom:                 # doar daca zoom-ul s-a schimbat
                    report(link, f"{prefix()} Zoom: {zoom:.2f}x")
            elif action == "release":
                released = selector.release()
                if released is not None:
                    report(link, f"{prefix()} Tinta id {released} "
                                 f"eliberata de operator")
                    last_target_id = None

        # Ce vede drona in acest cadru (pozitia de dinainte de miscare)
        view_tracks = drone.visible_tracks(scene_tracks)
        drone_img = drone.view(frame)
        offset, window_size, zoom = drone.offset, drone.window_size, drone.zoom

        # Alegere manuala: click primit din pagina web (pe imaginea dronei)
        point = state.pop_click()
        if point is not None:
            x, y = point
            chosen = selector.select_at(x, y, view_tracks)
            if chosen is not None:
                report(link, f"{prefix()} Click la ({x}, {y}): "
                             f"tinta aleasa manual id {chosen.track_id}")
            else:
                report(link, f"{prefix()} Click la ({x}, {y}): "
                             f"niciun obiect in apropiere")

        target = selector.update(view_tracks)                  # coordonatele dronei
        scene_target = None
        if target is not None:
            scene_target = next(t for t in scene_tracks if t.track_id == target.track_id)
        motion.update(scene_tracks, scene_target, frame_index)

        # 1. Tinta veche a fost abandonata (a lipsit prea mult)
        if last_target_id is not None and selector.target_id != last_target_id:
            report(link, f"{prefix()} Tinta id {last_target_id} abandonata")
            last_target_id = None

        # 2. Tinta este vizibila: este noua sau a fost regasita
        if target is not None:
            frames_with_target += 1
            if target.track_id != last_target_id:
                targets_chosen += 1
                target_since = frame_index
                report(link, f"{prefix()} Tinta noua: id {target.track_id} | "
                             f"arie {target.area} px | centru {target.center} | "
                             f"incredere {target.confidence:.2f}")
            elif last_lost_frames > 0:
                report(link, f"{prefix()} Tinta id {target.track_id} "
                             f"regasita dupa {last_lost_frames} cadre | "
                             f"incredere {target.confidence:.2f}")
            last_target_id = target.track_id
            last_confidence = target.confidence

        # 3. Tinta tocmai a disparut in acest cadru
        elif selector.target_id is not None and selector.lost_frames == 1:
            target_losses += 1
            report(link, f"{prefix()} Tinta id {selector.target_id} pierduta | "
                         f"ultima incredere {last_confidence:.2f}")

        last_lost_frames = selector.lost_frames

        # Imaginea dronei: obiectele vizibile, traseul tintei si crucea din centru
        velocity = motion.velocity()
        draw_tracks(drone_img, view_tracks, target)
        if target is not None:
            trajectory = [drone.to_view(p) for p in motion.trajectory()]
            view_velocity = None if velocity is None else (velocity[0] * zoom,
                                                           velocity[1] * zoom)
            draw_motion(drone_img, trajectory, target.center, view_velocity)
        draw_crosshair(drone_img)

        # Scena completa: toate obiectele, traseul si zona vazuta de drona
        scene_img = frame.copy()
        draw_tracks(scene_img, scene_tracks, scene_target)
        if scene_target is not None:
            draw_motion(scene_img, motion.trajectory(), scene_target.center, velocity)
        draw_view_box(scene_img, offset, window_size,
                      f"DRONA {flight_mode.upper()} {zoom:.2f}x")

        # Miscarea dronei: automat (PID) sau la comenzile operatorului
        error = None
        if flight_mode == "auto":
            error = drone.update(target, dt)
            if error is not None:
                error_sum += math.hypot(*error)
                error_frames += 1
        else:
            drone.hold()

        now = time.time()
        fps = 1 / (now - prev_time)
        prev_time = now

        if target is not None:
            status = f"Tinta: id {target.track_id}"
        elif selector.target_id is not None:
            status = f"Tinta pierduta ({selector.lost_frames} cadre)"
        else:
            status = "Caut tinta..."

        tracked_s = 0.0
        if target is not None and target_since is not None:
            tracked_s = (frame_index - target_since) / source.fps

        mode_text = f"| Drona {flight_mode.upper()} {zoom:.2f}x"
        if error is not None:
            drone_text = (f"{mode_text}: eroare centrare {math.hypot(*error):.0f} px, "
                          f"viteza ({drone.vx:.0f}, {drone.vy:.0f}) px/s")
        elif flight_mode == "manual":
            drone_text = f"{mode_text}: controlata de operator"
        else:
            drone_text = f"{mode_text}: pe loc"

        state.set_frame("drone", drone_img)
        state.set_frame("scene", scene_img)
        # Telemetria pleaca spre statia de la sol prin brokerul MQTT
        link.publish(TOPIC_TELEMETRY, {
            "fps": round(fps, 1),
            "objects": len(view_tracks),
            "frame": frame_index,
            "target": status,
            "motion": motion.describe() if target is not None else "",
            "drone": drone_text,
            "mode": flight_mode,
            "zoom": zoom,
            # Campuri separate, pentru panoul de misiune
            "target_id": target.track_id if target is not None else None,
            "target_conf": round(target.confidence, 2) if target is not None else None,
            "target_lost": target is None and selector.target_id is not None,
            "lost_frames": selector.lost_frames,
            "tracked_s": round(tracked_s, 1),
            "error_px": round(math.hypot(*error)) if error is not None else None,
            "mission_s": round(time.time() - mission_start, 1),
            "skipped": frames_skipped,
            "run_mode": MODE,
        })

    source.release()
    report(link, "--- Rezumat ---")
    if MODE == "misiune":
        report(link, f"Durata misiunii: {time.time() - mission_start:.0f} s")
        report(link, f"Cadre procesate: {processed_frames} din {frame_index} "
                     f"({frames_skipped} sarite pentru timp real)")
    else:
        report(link, f"Cadre procesate: {processed_frames}")
    report(link, f"Tinte alese: {targets_chosen}")
    report(link, f"Pierderi ale tintei: {target_losses}")
    if processed_frames > 0:
        percent = 100 * frames_with_target / processed_frames
        report(link, f"Cadre cu tinta vizibila: {frames_with_target} ({percent:.0f}%)")
    if error_frames > 0:
        report(link, f"Eroare medie de centrare (mod AUTO): {error_sum / error_frames:.0f} px")
    return True


if __name__ == "__main__":
    state = SharedState()

    # Doua conexiuni separate la broker, ca doua dispozitive diferite:
    # "drona" (procesarea) si "statia de la sol" (panoul web)
    drone_link = MqttLink("drona", MQTT_HOST, MQTT_PORT)
    ground_link = MqttLink("statie-sol", MQTT_HOST, MQTT_PORT)

    # Drona asculta comenzile
    drone_link.subscribe(TOPIC_COMMANDS,
                         lambda data: handle_command(state, drone_link, data))

    # Statia de la sol asculta telemetria, evenimentele si starea dronei
    ground_link.subscribe(TOPIC_TELEMETRY, state.set_status)
    ground_link.subscribe(TOPIC_EVENTS, lambda data: state.add_event(data["text"]))
    ground_link.subscribe(TOPIC_STATE, lambda data: state.set_running(data["running"]))

    worker = threading.Thread(target=run_tracking, args=(state, drone_link),
                              daemon=True)
    worker.start()
    publish_running(state, drone_link)

    app = create_app(state, ground_link, MODE)
    print("Deschide in browser: http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, threaded=True)