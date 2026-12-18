"""Find a fixed square face crop from sampled frames. Run inside MuseTalk's venv."""
import argparse
import json
import math
from pathlib import Path


def square_crop(points, width, height, padding):
    """Bound a stable crop to the frame, with even dimensions for YUV420."""
    min_x, min_y = map(min, zip(*points))
    max_x, max_y = map(max, zip(*points))
    span = max(max_x - min_x, max_y - min_y)
    if span <= 0:
        raise ValueError("Face landmarks have no usable area")
    size = min(2 * math.ceil(span * (1 + 2 * padding) / 2), width // 2 * 2,
               height // 2 * 2)
    if size < 2:
        raise ValueError("Frame too small")
    x = min(max(round((min_x + max_x - size) / 2), 0), width - size)
    y = min(max(round((min_y + max_y - size) / 2), 0), height - size)
    return [x // 2 * 2, y // 2 * 2, size, size]


def analyze(video, padding):
    import cv2
    import mediapipe as mp

    capture = cv2.VideoCapture(str(video))
    try:
        count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if count < 1:
            raise ValueError("Cannot decode frames for face cropping")
        samples = sorted({round(i * (count - 1) / 10) for i in range(11)})
        points, tracked = [], 0
        with mp.solutions.face_mesh.FaceMesh(static_image_mode=True, max_num_faces=2) as mesh:
            for index in samples:
                capture.set(cv2.CAP_PROP_POS_FRAMES, index)
                ok, frame = capture.read()
                if not ok:
                    continue
                height, width = frame.shape[:2]
                result = mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                faces = result.multi_face_landmarks or []
                if len(faces) > 1:
                    raise ValueError("Multiple faces detected. Use a single-person capture.")
                if faces:
                    tracked += 1
                    points.extend((p.x * width, p.y * height) for p in faces[0].landmark)
        if tracked < math.ceil(len(samples) / 2):
            raise ValueError(f"Face detected in {tracked}/{len(samples)} samples. Use a clear reference or --crop.")
        return {"crop": square_crop(points, width, height, padding),
                "face_samples": tracked, "frame_samples": len(samples), "method": "fixed-landmark-square"}
    finally:
        capture.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--padding", type=float, default=0.24)
    args = parser.parse_args()
    if not 0 <= args.padding <= 1:
        parser.error("padding must be between 0 and 1")
    args.report.write_text(json.dumps(analyze(args.video, args.padding)), encoding="utf-8")
