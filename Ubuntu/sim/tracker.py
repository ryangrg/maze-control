"""Stand-in for the tracker Pi: a virtual subject and video workers that report where it is."""

import time

import cv2
import numpy as np

from sim import record


class Subject:
    """Where the virtual rat is: tracker zone number and pixel position in the 480 x 480 frame."""

    def __init__(self):
        self.zone = 0
        self.x = 0
        self.y = 0


subject = Subject()


def make_frame():
    frame = np.full((480, 480, 3), 40, dtype=np.uint8)
    cv2.putText(frame, f'SIMULATED TRACKER  zone {subject.zone}', (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    if subject.x or subject.y:
        cv2.circle(frame, (int(subject.x), int(subject.y)), 6, (0, 255, 255), -1)
    return frame


def make_video_worker_class(base):
    """Return a subclass of WorkerVideoThread (`base`) whose run() needs no tracker Pi."""

    class SimVideoWorker(base):
        def run(self):
            record.log('tracker', 'video_start', fps=self.fps)
            while self.thread_open_video:
                # the real tracker delivers the zone as a numpy uint8
                base.zone = np.uint8(subject.zone)
                self.updated_image.emit(make_frame(), int(subject.x), int(subject.y), int(subject.zone))
                time.sleep(1 / self.fps)
            record.log('tracker', 'video_stop')
            self.update_button.emit()
            self.finished.emit()

    return SimVideoWorker
