"""Monitor MQTT: un program separat care asculta tot ce trimite drona.

Arata ca orice program nou se poate abona la date fara sa modifici drona
sau panoul de control. Telemetria (multe mesaje pe secunda) este afisata
cel mult o data pe secunda, ca sa ramana lizibila.
"""
import json
import time

import paho.mqtt.client as mqtt

MQTT_HOST = "localhost"
MQTT_PORT = 1883
TELEMETRY_INTERVAL = 1.0   # secunde intre doua afisari ale telemetriei

last_telemetry = 0.0


def on_connect(client, userdata, flags, *args):
    client.subscribe("drona/#")   # "#" = toate topicurile care incep cu "drona/"
    print(f"Conectat la {MQTT_HOST}:{MQTT_PORT}, ascult drona/# ...")


def on_message(client, userdata, message):
    global last_telemetry
    now = time.time()
    if message.topic == "drona/telemetrie":
        if now - last_telemetry < TELEMETRY_INTERVAL:
            return
        last_telemetry = now
    data = json.loads(message.payload)
    print(f"{time.strftime('%H:%M:%S')}  {message.topic:<18} {data}")


if hasattr(mqtt, "CallbackAPIVersion"):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="monitor")
else:
    client = mqtt.Client(client_id="monitor")
client.on_connect = on_connect
client.on_message = on_message
client.connect(MQTT_HOST, MQTT_PORT)
client.loop_forever()