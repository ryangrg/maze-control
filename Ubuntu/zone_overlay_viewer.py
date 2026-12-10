"""
Live tracker video with every zone outlined, to check the zones against the camera's view.

Starts the Pi tracker the way main_ryan.py does (same script, same ports, same camera
arguments), shows each frame as the control display does (rotated so north is up) and draws
all 21 zone outlines on it. The zone the tracker reports is drawn in yellow, with the tracked
position as a green dot. Nothing is saved and no maze hardware is commanded.

Close the video stream in the control program before running this, because the tracker
serves one client.

    python zone_overlay_viewer.py [--config path/to/local_config.json] [--fps 30] [--var 1000]

Keys: Z hides or shows the zones, N the zone numbers, S saves a picture next to this file,
Q or Esc quits (and stops the tracker).
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import time

import cv2
import msgpack
import msgpack_numpy as m
import numpy as np
import zmq

HERE = os.path.dirname(os.path.abspath(__file__))
PORT_REQ, PORT_SUB = 5101, 5102
SIZE = 480      # frame sent by the tracker
SHOW = 960      # window size

# main_ryan.py zone_cordinates(): tracking units (240 grid), as (x, y) = (raw column, raw row)
ZONES = {
    1: ([0, 0], [47, 0], [0, 47]), 2: ([43, 0], [97, 35]), 3: ([98, 0], [138, 35]),
    4: ([139, 0], [194, 35]), 5: ([193, 0], [239, 0], [239, 46]), 6: ([0, 45], [34, 100]),
    7: ([96, 36], [138, 96]), 8: ([205, 41], [239, 97]), 9: ([0, 101], [34, 139]),
    10: ([35, 103], [95, 137]), 11: ([96, 97], [143, 142]), 12: ([144, 98], [204, 139]),
    13: ([205, 98], [239, 139]), 14: ([0, 140], [34, 196]), 15: ([102, 143], [137, 204]),
    16: ([205, 140], [239, 195]), 17: ([0, 193], [46, 239], [0, 239]), 18: ([43, 205], [97, 239]),
    19: ([98, 205], [139, 239]), 20: ([140, 205], [195, 239]), 21: ([239, 192], [239, 239], [192, 239]),
}


def to_window(x, y):
    """Tracking units -> window pixel, after the display's 90 degree counter-clockwise turn."""
    k = SHOW / 240.0
    return int(round(y * k)), int(round((239.5 - x) * k))


def outline(zone):
    pts = ZONES[zone]
    if len(pts) == 2:
        (x0, y0), (x1, y1) = pts
        pts = ([x0, y0], [x1, y0], [x1, y1], [x0, y1])
    return np.array([to_window(x, y) for x, y in pts], np.int32).reshape((-1, 1, 2))


def draw(frame, x, y, zone, show_zones, show_numbers):
    view = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
    view = cv2.resize(view, (SHOW, SHOW), interpolation=cv2.INTER_LINEAR)
    if show_zones:
        for z in ZONES:
            if z != zone:
                cv2.polylines(view, [outline(z)], True, (255, 160, 70), 1, cv2.LINE_AA)
        if zone in ZONES:
            cv2.polylines(view, [outline(zone)], True, (0, 230, 255), 2, cv2.LINE_AA)
        if show_numbers:
            for z in ZONES:
                cx, cy = outline(z).reshape(-1, 2).mean(axis=0).astype(int)
                cv2.putText(view, str(z), (cx - 10, cy + 8), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4, cv2.LINE_AA)
                cv2.putText(view, str(z), (cx - 10, cy + 8), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (60, 235, 255), 2, cv2.LINE_AA)
    cv2.circle(view, to_window(x, y), 6, (0, 255, 0), -1, cv2.LINE_AA)
    text = f'x {x}  y {y}  zone {zone}    Z zones  N numbers  S save  Q quit'
    view = cv2.copyMakeBorder(view, 0, 30, 0, 0, cv2.BORDER_CONSTANT, value=(0, 0, 0))   # text below the picture
    cv2.putText(view, text, (10, SHOW + 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    return view


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', default=os.path.join(HERE, 'local_config.json'))
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--var', type=int, default=1000)
    ap.add_argument('--iso', type=int, default=4000)
    ap.add_argument('--shutter', type=int, default=4000)
    args = ap.parse_args()
    with open(args.config) as f:
        host = json.load(f)['video_pi_host']

    stamp = datetime.datetime.now().strftime('%Y_%m_%d_%H_%M_%S')
    cmd = (f"ssh -f raspberrypi-d@{host} \"sh -c 'nohup python3 ~/Code/MotionTrack_ZeroMQ_picam2_mwb.py"
           f" {args.fps} {args.var} {SIZE} {SIZE} {args.iso} {args.shutter}"
           f" > ~/Code/Logs/zone_overlay_output_{stamp}.txt 2>&1 & exit'\"")
    print('Starting the tracker on the Pi ...')
    subprocess.call(cmd, shell=True)
    time.sleep(7)       # as main_ryan.py: let the tracker start before asking it for frames

    context = zmq.Context.instance()
    req = context.socket(zmq.REQ)
    req.setsockopt(zmq.LINGER, 0)
    req.setsockopt(zmq.RCVTIMEO, 10000)
    req.connect(f'tcp://{host}:{PORT_REQ}')
    sub = context.socket(zmq.SUB)
    sub.setsockopt(zmq.RCVTIMEO, 5000)
    sub.connect(f'tcp://{host}:{PORT_SUB}')
    sub.setsockopt_string(zmq.SUBSCRIBE, '')
    try:
        req.send_string('Start')
        print('Tracker PID:', req.recv_string())
    except zmq.Again:
        print('The tracker did not answer. Is a video stream still open in the control program?')
        input('Press Enter to close.')
        return 1

    title = 'Zone overlay (tracker video)'
    cv2.namedWindow(title, cv2.WINDOW_AUTOSIZE)
    show_zones, show_numbers = True, True
    try:
        while True:
            try:
                frame = msgpack.unpackb(sub.recv(), object_hook=m.decode)
            except zmq.Again:
                print('No frame for 5 s.')
                break
            x, y, zone = int(frame[8, 0, 0]), int(frame[9, 0, 0]), int(frame[10, 0, 0])
            view = draw(np.ascontiguousarray(frame), x, y, zone, show_zones, show_numbers)
            cv2.imshow(title, view)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord('q'), 27) or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key == ord('z'):
                show_zones = not show_zones
            if key == ord('n'):
                show_numbers = not show_numbers
            if key == ord('s'):
                path = os.path.join(HERE, f'zone_overlay_{datetime.datetime.now():%Y%m%d_%H%M%S}.png')
                cv2.imwrite(path, view)
                print('Saved', path)
    finally:
        try:
            req.send_string('Stop')
            print(req.recv_string())
        except zmq.ZMQError as exc:
            print('Could not stop the tracker:', exc)
        sub.close()
        req.close()
        cv2.destroyAllWindows()
    return 0


if __name__ == '__main__':
    sys.exit(main())
