import cv2

TARGET_COLOR = (0, 0, 255)      # rosu (OpenCV foloseste ordinea BGR)
OTHER_COLOR = (180, 180, 180)   # gri
VIEW_COLOR = (0, 255, 255)      # galben: fereastra dronei pe scena
CROSS_COLOR = (0, 255, 0)       # verde: crucea din centrul imaginii dronei


def draw_tracks(frame, tracks, target):
    """Deseneaza toate obiectele urmarite si evidentiaza tinta."""
    for track in tracks:
        is_target = target is not None and track.track_id == target.track_id
        color = TARGET_COLOR if is_target else OTHER_COLOR
        thickness = 3 if is_target else 1

        cv2.rectangle(frame, (track.x1, track.y1), (track.x2, track.y2),
                      color, thickness)

        if is_target:
            label = f"TINTA id:{track.track_id}"
            cv2.putText(frame, label, (track.x1, track.y1 - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
            cv2.circle(frame, track.center, 4, color, -1)


def draw_motion(frame, trajectory, center, velocity):
    """Deseneaza traseul tintei si o sageata cu directia de miscare."""
    for i in range(1, len(trajectory)):
        cv2.line(frame, trajectory[i - 1], trajectory[i], TARGET_COLOR, 2)

    if velocity is not None:
        vx, vy = velocity
        # Sageata arata unde ar ajunge tinta in 0.5 secunde
        end = (int(center[0] + vx * 0.5), int(center[1] + vy * 0.5))
        cv2.arrowedLine(frame, center, end, (0, 255, 255), 2, tipLength=0.3)


def draw_crosshair(frame, size=20):
    """Cruce in centrul imaginii: punctul in care drona incearca sa tina tinta."""
    h, w = frame.shape[:2]
    cx, cy = w // 2, h // 2
    cv2.line(frame, (cx - size, cy), (cx + size, cy), CROSS_COLOR, 1)
    cv2.line(frame, (cx, cy - size), (cx, cy + size), CROSS_COLOR, 1)
    cv2.circle(frame, (cx, cy), 4, CROSS_COLOR, 1)


def draw_view_box(frame, offset, size, label="DRONA"):
    """Dreptunghi pe scena: zona pe care o vede drona."""
    x0, y0 = offset
    w, h = size
    cv2.rectangle(frame, (x0, y0), (x0 + w, y0 + h), VIEW_COLOR, 2)
    cv2.putText(frame, label, (x0 + 6, y0 + 22),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, VIEW_COLOR, 2)