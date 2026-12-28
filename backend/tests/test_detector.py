import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

from ml import detector as detector_module
from ml.detector import CONF_THRESHOLD, YOLODetector, get_detector

FRAME = np.zeros((48, 64, 3), dtype=np.uint8)


def fake_box(class_id, confidence, xyxy):
    return SimpleNamespace(
        cls=np.array([class_id]),
        conf=np.array([confidence]),
        xyxy=np.array([xyxy], dtype=float),
    )


class FakeYOLO:
    """Stands in for ultralytics.YOLO, so no model weights are needed."""

    loads = 0
    running = 0
    most_at_once = 0

    def __init__(self, model_path):
        self.names = {0: "person", 2: "car"}
        time.sleep(0.02)
        FakeYOLO.loads += 1

    def predict(self, image, **options):
        FakeYOLO.options = options
        FakeYOLO.running += 1
        FakeYOLO.most_at_once = max(FakeYOLO.most_at_once, FakeYOLO.running)
        time.sleep(0.01)
        FakeYOLO.running -= 1
        return [SimpleNamespace(boxes=[fake_box(2, 0.87654, [1.9, 2.2, 30.7, 40.1])])]


@pytest.fixture(autouse=True)
def fake_model(monkeypatch):
    monkeypatch.setattr(detector_module, "YOLO", FakeYOLO)
    monkeypatch.setattr(detector_module, "_detector", None)
    FakeYOLO.loads = FakeYOLO.running = FakeYOLO.most_at_once = 0


def run_in_threads(target, count=6):
    threads = [threading.Thread(target=target) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


def test_detect_converts_boxes_to_plain_values():
    assert YOLODetector().detect(FRAME) == [
        {"class": "car", "confidence": 0.8765, "bbox": [1, 2, 30, 40]}
    ]


def test_model_is_asked_for_confident_road_users_only():
    YOLODetector().detect(FRAME)
    assert FakeYOLO.options["conf"] == CONF_THRESHOLD
    # person, bicycle, car, motorcycle, bus and truck in the COCO class list
    assert FakeYOLO.options["classes"] == [0, 1, 2, 3, 5, 7]


def test_inference_never_runs_in_two_threads_at_once():
    detector = YOLODetector()
    run_in_threads(lambda: detector.detect(FRAME))
    assert FakeYOLO.most_at_once == 1


def test_model_loads_once_when_first_requests_arrive_together():
    found = []
    run_in_threads(lambda: found.append(get_detector()))
    assert FakeYOLO.loads == 1
    assert len({id(d) for d in found}) == 1
