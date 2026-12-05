import cv2
from dataclasses import replace

from drone_tracker.pid import PID


class VirtualDrone:
    """Camera unei drone simulate: o fereastra care se misca peste scena.

    Drona este descrisa de centrul ferestrei (cx, cy), in coordonatele scenei,
    si de zoom. Imaginea dronei are mereu marimea view_size: la zoom mare,
    fereastra din scena este mai mica si este marita (drona "coboara");
    la zoom mic, fereastra este mai mare (drona "urca").
    """

    def __init__(self, view_size, bounds, kp=2.0, ki=0.0, kd=0.1,
                 max_speed=300, dead_zone=8,
                 zoom_levels=(1.0, 1.25, 1.5, 2.0), move_step=10):
        self.view_w, self.view_h = view_size
        # Zona in care se poate deplasa fereastra: (x_min, y_min, x_max, y_max)
        self.x_min, self.y_min, self.x_max, self.y_max = bounds
        self.dead_zone = dead_zone      # erori mai mici de atat sunt ignorate (px)
        self.move_step = move_step      # pasul unei comenzi manuale (px pe imaginea dronei)

        # Nivelurile de zoom; pastram doar cele la care fereastra incape in zona
        zoom_min = max(self.view_w / (self.x_max - self.x_min),
                       self.view_h / (self.y_max - self.y_min))
        self.zoom_levels = [z for z in zoom_levels if z >= zoom_min] or [1.0]
        self.zoom_index = (self.zoom_levels.index(1.0) if 1.0 in self.zoom_levels
                           else 0)

        # Pornim din centrul zonei
        self.cx = (self.x_min + self.x_max) / 2
        self.cy = (self.y_min + self.y_max) / 2

        # Cate un regulator pentru fiecare axa; comanda = viteza in px/s
        # (masurata pe imaginea dronei)
        self.pid_x = PID(kp, ki, kd, limit=max_speed)
        self.pid_y = PID(kp, ki, kd, limit=max_speed)
        self.vx = 0.0
        self.vy = 0.0

    # ---------- Pozitia si marimea ferestrei ----------

    @property
    def zoom(self):
        return self.zoom_levels[self.zoom_index]

    @property
    def window_size(self):
        """Marimea ferestrei din scena, in pixeli (depinde de zoom)."""
        return int(round(self.view_w / self.zoom)), int(round(self.view_h / self.zoom))

    @property
    def offset(self):
        """Coltul din stanga-sus al ferestrei, in coordonatele scenei."""
        w, h = self.window_size
        return int(round(self.cx - w / 2)), int(round(self.cy - h / 2))

    def _clamp(self):
        """Pastreaza fereastra in interiorul zonei permise."""
        w, h = self.view_w / self.zoom, self.view_h / self.zoom
        self.cx = min(max(self.cx, self.x_min + w / 2), self.x_max - w / 2)
        self.cy = min(max(self.cy, self.y_min + h / 2), self.y_max - h / 2)

    # ---------- Ce vede drona ----------

    def view(self, frame):
        """Imaginea vazuta de drona: decupajul ferestrei, adus la view_size."""
        x0, y0 = self.offset
        w, h = self.window_size
        crop = frame[y0:y0 + h, x0:x0 + w]
        return cv2.resize(crop, (self.view_w, self.view_h))

    def to_view(self, point):
        """Transforma un punct din coordonatele scenei in cele ale imaginii dronei."""
        x0, y0 = self.offset
        return (int((point[0] - x0) * self.zoom), int((point[1] - y0) * self.zoom))

    def visible_tracks(self, tracks):
        """Obiectele cu centrul in fereastra, mutate in coordonatele imaginii dronei."""
        x0, y0 = self.offset
        w, h = self.window_size
        visible = []
        for t in tracks:
            cx, cy = t.center
            if x0 <= cx < x0 + w and y0 <= cy < y0 + h:
                x1, y1 = self.to_view((t.x1, t.y1))
                x2, y2 = self.to_view((t.x2, t.y2))
                visible.append(replace(t, x1=x1, y1=y1, x2=x2, y2=y2))
        return visible

    # ---------- Miscarea dronei ----------

    def hold(self):
        """Drona sta pe loc (fara tinta sau in modul manual)."""
        self.pid_x.reset()
        self.pid_y.reset()
        self.vx = 0.0
        self.vy = 0.0

    def update(self, target, dt):
        """Mod automat: misca drona ca tinta sa ajunga in centrul imaginii.

        target: tinta in coordonatele imaginii dronei, sau None.
        Returneaza eroarea (ex, ey) in pixeli, sau None daca nu exista tinta.
        """
        if target is None:
            self.hold()
            return None

        cx, cy = target.center
        ex = cx - self.view_w / 2       # > 0: tinta e in dreapta centrului
        ey = cy - self.view_h / 2       # > 0: tinta e sub centru

        # Zona moarta: nu reactionam la erori foarte mici (evita tremuratul)
        ex_cmd = 0.0 if abs(ex) < self.dead_zone else ex
        ey_cmd = 0.0 if abs(ey) < self.dead_zone else ey

        self.vx = self.pid_x.update(ex_cmd, dt)
        self.vy = self.pid_y.update(ey_cmd, dt)

        # Viteza este masurata pe imaginea dronei; in scena, la zoom mare,
        # aceeasi miscare pe imagine inseamna o deplasare mai mica
        self.cx += self.vx / self.zoom * dt
        self.cy += self.vy / self.zoom * dt
        self._clamp()
        return ex, ey

    def move(self, dx, dy):
        """Mod manual: deplaseaza drona cu un pas (dx, dy in {-1, 0, 1})."""
        self.hold()
        self.cx += dx * self.move_step / self.zoom
        self.cy += dy * self.move_step / self.zoom
        self._clamp()

    def change_zoom(self, direction):
        """direction = +1: drona coboara (zoom mai mare); -1: drona urca."""
        self.zoom_index = min(max(self.zoom_index + direction, 0),
                              len(self.zoom_levels) - 1)
        self._clamp()
        return self.zoom