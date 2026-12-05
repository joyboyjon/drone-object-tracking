from dataclasses import replace

from drone_tracker.pid import PID


class VirtualDrone:
    """Camera unei drone simulate: o fereastra care se misca peste scena.

    Pozitia ferestrei (x, y) este coltul din stanga-sus, in coordonatele scenei.
    """

    def __init__(self, view_size, bounds, kp=2.0, ki=0.0, kd=0.1,
                 max_speed=300, dead_zone=8):
        self.view_w, self.view_h = view_size
        # Zona in care se poate deplasa fereastra: (x_min, y_min, x_max, y_max)
        self.x_min, self.y_min, self.x_max, self.y_max = bounds
        self.dead_zone = dead_zone      # erori mai mici de atat sunt ignorate (px)

        # Pornim din centrul zonei
        self.x = (self.x_min + self.x_max - self.view_w) / 2
        self.y = (self.y_min + self.y_max - self.view_h) / 2

        # Cate un regulator pentru fiecare axa; comanda = viteza in px/s
        self.pid_x = PID(kp, ki, kd, limit=max_speed)
        self.pid_y = PID(kp, ki, kd, limit=max_speed)
        self.vx = 0.0
        self.vy = 0.0
        self.last_error = None

    @property
    def offset(self):
        """Coltul ferestrei, rotunjit la pixeli."""
        return int(round(self.x)), int(round(self.y))

    def view(self, frame):
        """Imaginea vazuta de drona: decupajul ferestrei din scena."""
        x0, y0 = self.offset
        return frame[y0:y0 + self.view_h, x0:x0 + self.view_w].copy()

    def visible_tracks(self, tracks):
        """Obiectele cu centrul in fereastra, mutate in coordonatele ferestrei."""
        x0, y0 = self.offset
        visible = []
        for t in tracks:
            cx, cy = t.center
            if x0 <= cx < x0 + self.view_w and y0 <= cy < y0 + self.view_h:
                visible.append(replace(t, x1=t.x1 - x0, y1=t.y1 - y0,
                                       x2=t.x2 - x0, y2=t.y2 - y0))
        return visible

    def to_view(self, point):
        """Transforma un punct din coordonatele scenei in cele ale ferestrei."""
        x0, y0 = self.offset
        return point[0] - x0, point[1] - y0

    def update(self, target, dt):
        """Misca drona ca tinta sa ajunga in centrul imaginii.

        target: tinta in coordonatele ferestrei, sau None.
        Returneaza eroarea (ex, ey) in pixeli, sau None daca nu exista tinta.
        """
        if target is None:
            # Fara tinta: drona sta pe loc (hover)
            self.pid_x.reset()
            self.pid_y.reset()
            self.vx = 0.0
            self.vy = 0.0
            self.last_error = None
            return None

        cx, cy = target.center
        ex = cx - self.view_w / 2       # > 0: tinta e in dreapta centrului
        ey = cy - self.view_h / 2       # > 0: tinta e sub centru

        # Zona moarta: nu reactionam la erori foarte mici (evita tremuratul)
        ex_cmd = 0.0 if abs(ex) < self.dead_zone else ex
        ey_cmd = 0.0 if abs(ey) < self.dead_zone else ey

        self.vx = self.pid_x.update(ex_cmd, dt)
        self.vy = self.pid_y.update(ey_cmd, dt)

        # Deplasam fereastra, fara sa iesim din zona permisa
        self.x = min(max(self.x + self.vx * dt, self.x_min), self.x_max - self.view_w)
        self.y = min(max(self.y + self.vy * dt, self.y_min), self.y_max - self.view_h)

        self.last_error = (ex, ey)
        return ex, ey