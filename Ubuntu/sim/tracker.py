"""Stand-in for the tracker Pi: a virtual subject and video workers that report where it is."""

import csv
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

    def move_to(self, zone, x=0, y=0):
        self.zone, self.x, self.y = int(zone), int(x), int(y)
        record.log('subject', 'move', zone=self.zone, x=self.x, y=self.y)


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


def make_session_video_worker_class(base):
    """Return a subclass of WorkerSessionVideoThread (`base`) whose run() needs no tracker Pi.

    Like the real worker it writes `base.zone` once per frame, emits the frame and the
    coordinates, and at the end writes the coordinate CSV and reports the file paths. It skips
    the 7 s wait for the Pi's camera and writes no video file.
    """

    class SimSessionVideoWorker(base):
        def run(self):
            self.thread_running = True
            record.log('tracker', 'session_video_start', fps=self.fps)
            data_list = []
            step = 0
            t0 = time.time()
            while self.thread_running:
                step += 1
                time_stamp = int((time.time() - t0) * 1000)
                zone, x, y = int(subject.zone), int(subject.x), int(subject.y)
                # the real tracker delivers the zone as a numpy uint8
                base.zone = np.uint8(zone)
                data_list.append([step, time_stamp, x, y, zone])
                self.update_coordinates.emit('Running', step, time_stamp, x, y, zone)
                self.session_video_offset_time = time_stamp
                self.update_image.emit(make_frame(), x, y, zone)
                time.sleep(1 / self.fps)

            # as in the real worker, the paths exist only when the session is not a test run
            if hasattr(self, 'path_to_data'):
                with open(self.path_to_data, 'w', encoding='UTF8', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow(['step', 'time_stamp', 'cord_x', 'cord_y', 'zone'])
                    writer.writerows(data_list)
                self.db_session_video.emit([self.path_to_data, self.path_to_video, self.session_id])
            record.log('tracker', 'session_video_stop', frames=step)
            self.finished.emit()

    return SimSessionVideoWorker
