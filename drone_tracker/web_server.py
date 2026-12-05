import logging
import threading
import time

import cv2
from flask import Flask, Response, jsonify, render_template, request

from drone_tracker.mqtt_link import TOPIC_COMMANDS


class SharedState:
    """Datele comune din program.

    Imaginile trec direct (HTTP). Starea, mesajele si comenzile trec prin MQTT:
    drona le publica, statia de la sol le primeste si le pune aici.
    """

    def __init__(self, max_events=200):
        self.lock = threading.Lock()
        self.playing = threading.Event()       # setat = clipul ruleaza, sters = pauza
        self.restart_requested = False         # s-a apasat "Reia testul"
        self.frames = {"drone": None, "scene": None}   # ultimele imagini, JPEG
        self.status = {"fps": 0, "objects": 0, "frame": 0,
                       "target": "Apasa Start", "motion": "", "drone": ""}
        self.events = []                       # mesajele din consola
        self.max_events = max_events
        self.click = None                      # ultimul click primit (partea dronei)
        self.running = False                   # starea dronei, primita prin MQTT
        self.last_telemetry = 0.0              # cand a sosit ultima telemetrie
        self.drone_commands = []               # comenzi de zbor (partea dronei)

    def set_frame(self, name, frame):
        ok, buffer = cv2.imencode(".jpg", frame)
        if ok:
            with self.lock:
                self.frames[name] = buffer.tobytes()

    def set_status(self, status):
        with self.lock:
            self.status = status
            self.last_telemetry = time.time()

    def add_event(self, text):
        print(text)
        with self.lock:
            self.events.append(text)
            self.events = self.events[-self.max_events:]

    def set_running(self, running):
        with self.lock:
            self.running = running

    def push_drone_command(self, command):
        with self.lock:
            self.drone_commands.append(command)

    def pop_drone_commands(self):
        """Returneaza comenzile de zbor primite (si le sterge)."""
        with self.lock:
            commands = self.drone_commands
            self.drone_commands = []
            return commands

    def pop_click(self):
        with self.lock:
            point = self.click
            self.click = None
            return point

    def request_restart(self):
        with self.lock:
            self.restart_requested = True
        self.playing.set()

    def take_restart(self):
        """Returneaza True daca s-a cerut reluarea (si sterge cererea)."""
        with self.lock:
            requested = self.restart_requested
            self.restart_requested = False
            return requested


def generate_frames(state, name):
    """Trimite continuu ultima imagine cu numele dat (format MJPEG)."""
    while True:
        with state.lock:
            jpeg = state.frames[name]
        if jpeg is not None:
            yield (b"--frame\r\n"
                   b"Content-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n")
        time.sleep(0.05)


def create_app(state, link, mode="test"):
    """Serverul web al statiei de la sol.
    link = conexiunea MQTT a statiei; mode = "test" sau "misiune"."""
    app = Flask(__name__)
    # Ascundem mesajele serverului pentru fiecare cerere, ca sa nu acopere consola
    logging.getLogger("werkzeug").setLevel(logging.ERROR)

    @app.route("/")
    def index():
        page = "misiune.html" if mode == "misiune" else "index.html"
        return render_template(page)

    @app.route("/video/<name>")
    def video(name):
        if name not in state.frames:
            return "Flux necunoscut", 404
        return Response(generate_frames(state, name),
                        mimetype="multipart/x-mixed-replace; boundary=frame")

    @app.route("/status")
    def status():
        with state.lock:
            return jsonify(status=state.status, events=state.events,
                           running=state.running,
                           # starea legaturii: conexiunea MQTT si vechimea datelor
                           mqtt_connected=link.client.is_connected(),
                           data_age=round(time.time() - state.last_telemetry, 1))

    @app.route("/click", methods=["POST"])
    def click():
        data = request.get_json()
        # Comanda pleaca spre drona prin brokerul MQTT
        link.publish(TOPIC_COMMANDS, {"action": "click",
                                      "x": int(data["x"]), "y": int(data["y"])})
        return jsonify(ok=True)

    @app.route("/control", methods=["POST"])
    def control():
        data = request.get_json()
        # Comenzile acceptate: test (start, pauza, reluare) si zbor
        # (mod AUTO/MANUAL, miscare manuala, zoom, eliberarea tintei)
        if data.get("action") in ("start", "pause", "restart",
                                  "mode", "move", "zoom", "release"):
            link.publish(TOPIC_COMMANDS, data)
        return jsonify(ok=True)

    return app