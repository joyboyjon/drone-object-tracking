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

    def set_frame(self, name, frame):
        ok, buffer = cv2.imencode(".jpg", frame)
        if ok:
            with self.lock:
                self.frames[name] = buffer.tobytes()

    def set_status(self, status):
        with self.lock:
            self.status = status

    def add_event(self, text):
        print(text)
        with self.lock:
            self.events.append(text)
            self.events = self.events[-self.max_events:]

    def set_running(self, running):
        with self.lock:
            self.running = running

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


def create_app(state, link):
    """Serverul web al statiei de la sol. link = conexiunea MQTT a statiei."""
    app = Flask(__name__)
    # Ascundem mesajele serverului pentru fiecare cerere, ca sa nu acopere consola
    logging.getLogger("werkzeug").setLevel(logging.ERROR)

    @app.route("/")
    def index():
        return render_template("index.html")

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
                           running=state.running)

    @app.route("/click", methods=["POST"])
    def click():
        data = request.get_json()
        # Comanda pleaca spre drona prin brokerul MQTT
        link.publish(TOPIC_COMMANDS, {"action": "click",
                                      "x": int(data["x"]), "y": int(data["y"])})
        return jsonify(ok=True)

    @app.route("/control", methods=["POST"])
    def control():
        action = request.get_json()["action"]
        if action in ("start", "pause", "restart"):
            link.publish(TOPIC_COMMANDS, {"action": action})
        return jsonify(ok=True)

    return app