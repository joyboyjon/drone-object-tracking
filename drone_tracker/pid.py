class PID:
    """Regulator PID: transforma o eroare intr-o comanda."""

    def __init__(self, kp, ki=0.0, kd=0.0, limit=None):
        self.kp = kp          # proportional: reactioneaza la marimea erorii
        self.ki = ki          # integral: corecteaza erorile care persista
        self.kd = kd          # derivat: franeaza cand eroarea scade repede
        self.limit = limit    # valoarea maxima a comenzii (in ambele sensuri)
        self.reset()

    def reset(self):
        self.integral = 0.0
        self.prev_error = None

    def update(self, error, dt):
        """Primeste eroarea si timpul scurs (secunde); returneaza comanda."""
        self.integral += error * dt
        if self.prev_error is None:
            derivative = 0.0
        else:
            derivative = (error - self.prev_error) / dt
        self.prev_error = error

        output = self.kp * error + self.ki * self.integral + self.kd * derivative
        if self.limit is not None:
            output = max(-self.limit, min(self.limit, output))
        return output
