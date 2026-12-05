import json

import paho.mqtt.client as mqtt

# Topicurile (canalele) pe care comunica drona si statia de la sol
TOPIC_TELEMETRY = "drona/telemetrie"   # drona -> statie: FPS, tinta, miscare, eroare
TOPIC_EVENTS = "drona/evenimente"      # drona -> statie: tinta noua, pierduta etc.
TOPIC_STATE = "drona/stare"            # drona -> statie: ruleaza sau e pe pauza
TOPIC_COMMANDS = "drona/comenzi"       # statie -> drona: start, pauza, reluare, click


class MqttLink:
    """Conexiune la brokerul MQTT: trimite si primeste mesaje in format JSON."""

    def __init__(self, client_id, host="localhost", port=1883):
        self.client_id = client_id
        if hasattr(mqtt, "CallbackAPIVersion"):      # paho-mqtt 2.x
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                      client_id=client_id)
        else:                                         # paho-mqtt 1.x
            self.client = mqtt.Client(client_id=client_id)
        self.topics = []
        self.client.on_connect = self._on_connect

        try:
            self.client.connect(host, port)
        except OSError as error:
            raise RuntimeError(f"Nu ma pot conecta la brokerul MQTT {host}:{port}. "
                               f"Este pornit Mosquitto? ({error})")
        # Comunicatia ruleaza intr-un fir de executie separat, in fundal
        self.client.loop_start()

    def _on_connect(self, client, userdata, flags, *args):
        # La (re)conectare ne abonam din nou la toate topicurile
        for topic in self.topics:
            client.subscribe(topic)
        print(f"[MQTT] {self.client_id}: conectat la broker")

    def publish(self, topic, data, retain=False):
        """Trimite un dictionar Python ca mesaj JSON pe topicul dat."""
        self.client.publish(topic, json.dumps(data), retain=retain)

    def subscribe(self, topic, handler):
        """La fiecare mesaj primit pe topic, apeleaza handler(dictionar)."""
        self.topics.append(topic)
        self.client.message_callback_add(topic, self._make_callback(handler))
        self.client.subscribe(topic)

    def _make_callback(self, handler):
        def callback(client, userdata, message):
            try:
                handler(json.loads(message.payload))
            except Exception as error:
                # O eroare intr-un mesaj nu trebuie sa opreasca toata comunicatia
                print(f"[MQTT] eroare la mesajul de pe {message.topic}: {error}")
        return callback

    def close(self):
        self.client.loop_stop()
        self.client.disconnect()