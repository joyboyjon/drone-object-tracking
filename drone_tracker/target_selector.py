import math


class TargetSelector:
    """Alege automat tinta dupa tip si marime si o pastreaza intre cadre."""

    def __init__(self, target_classes, size_rule="largest", max_lost_frames=60,
                 min_confidence=0.4, edge_margin=30, edge_lost_frames=10,
                 frame_size=None):
        self.target_classes = target_classes     # lista claselor acceptate ca tinta
        self.size_rule = size_rule
        self.max_lost_frames = max_lost_frames
        self.min_confidence = min_confidence     # increderea minima la alegerea automata
        self.edge_margin = edge_margin           # latimea zonei de langa margine, in pixeli
        self.edge_lost_frames = edge_lost_frames # asteptarea cand tinta dispare langa margine
        self.frame_size = frame_size             # (latime, inaltime); None = fara margini
        self.target_id = None
        self.lost_frames = 0
        self.last_track = None                   # ultima pozitie cunoscuta a tintei
        self.ignored_ids = set()                 # tinte eliberate de operator

    def _near_edge(self, track):
        """True daca chenarul obiectului atinge zona de langa marginea imaginii."""
        if self.frame_size is None:
            return False
        width, height = self.frame_size
        m = self.edge_margin
        return (track.x1 < m or track.y1 < m
                or track.x2 > width - m or track.y2 > height - m)

    def _is_good_candidate(self, track):
        """True daca obiectul poate fi ales automat ca tinta."""
        return (track.class_id in self.target_classes
                and track.confidence >= self.min_confidence
                and track.track_id not in self.ignored_ids
                and not self._near_edge(track))

    def update(self, tracks):
        """Primeste obiectele din cadrul curent si returneaza tinta (sau None)."""
        # 1. Daca avem deja o tinta, o cautam in cadrul curent
        if self.target_id is not None:
            for track in tracks:
                if track.track_id == self.target_id:
                    self.lost_frames = 0
                    self.last_track = track
                    return track

            # Tinta nu este in cadru: asteptam putin, poate reapare.
            # Daca a disparut langa margine, probabil a iesit: asteptam mai putin.
            self.lost_frames += 1
            limit = self.max_lost_frames
            if self.last_track is not None and self._near_edge(self.last_track):
                limit = self.edge_lost_frames
            if self.lost_frames <= limit:
                return None

            # A lipsit prea mult: renuntam la ea
            self.target_id = None
            self.lost_frames = 0
            self.last_track = None

        # 2. Nu avem tinta: alegem una noua dintre candidatii buni
        candidates = [t for t in tracks if self._is_good_candidate(t)]
        if not candidates:
            return None

        if self.size_rule == "largest":
            target = max(candidates, key=lambda t: t.area)
        else:
            target = min(candidates, key=lambda t: t.area)

        self.target_id = target.track_id
        self.last_track = target
        return target

    def select_at(self, x, y, tracks, max_distance=50):
        """Alege ca tinta obiectul aflat la pozitia (x, y), unde s-a dat click."""
        # 1. Obiectele al caror chenar contine punctul
        inside = [t for t in tracks
                  if t.x1 <= x <= t.x2 and t.y1 <= y <= t.y2]
        if inside:
            chosen = min(inside, key=lambda t: t.area)
        else:
            # 2. Altfel, obiectul cu centrul cel mai apropiat de punct
            def distance(t):
                cx, cy = t.center
                return math.hypot(cx - x, cy - y)

            chosen = min(tracks, key=distance, default=None)
            if chosen is None or distance(chosen) > max_distance:
                return None

        # Operatorul poate alege si o tinta eliberata anterior
        self.ignored_ids.discard(chosen.track_id)
        self.target_id = chosen.track_id
        self.lost_frames = 0
        self.last_track = chosen
        return chosen

    def release(self):
        """Operatorul elibereaza tinta: nu va mai fi aleasa automat.
        Returneaza ID-ul tintei eliberate (sau None)."""
        released = self.target_id
        if released is not None:
            self.ignored_ids.add(released)
        self.target_id = None
        self.lost_frames = 0
        self.last_track = None
        return released