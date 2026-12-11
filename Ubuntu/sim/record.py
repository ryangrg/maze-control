"""Record of every command the program sends to a simulated device.

Each command is printed, kept in `events` and appended to device_log.jsonl in the scratch
folder (one JSON object per line: seconds since start, device, command, details).
"""

import json
import os
import threading
import time as real_time

import sim
import sim.clock

time = sim.clock.time_module()  # session time, so logs from runs at different speeds are comparable

events = []
_lock = threading.Lock()
_t0 = time.time()
_log_file = None


def now():
    """Session seconds since the record began."""
    return round(time.time() - _t0, 3)


def log(device, command, **details):
    global _log_file
    event = {'t': round(time.time() - _t0, 3), 'device': device, 'command': command, **details}
    with _lock:
        events.append(event)
        if _log_file is None:
            os.makedirs(sim.run_dir(), exist_ok=True)
            _log_file = open(os.path.join(sim.run_dir(), 'device_log.jsonl'), 'a')
            _log_file.write(
                json.dumps(
                    {
                        't': 0,
                        'device': 'sim',
                        'command': 'start',
                        'wall_time': real_time.strftime('%Y-%m-%d %H:%M:%S'),
                        'speed': sim.clock.speed(),
                    }
                )
                + '\n'
            )
        _log_file.write(json.dumps(event) + '\n')
        _log_file.flush()
    text = ' '.join(f'{key}={value}' for key, value in details.items())
    print(f'[SIM +{event["t"]:.3f}] {device} {command} {text}')
