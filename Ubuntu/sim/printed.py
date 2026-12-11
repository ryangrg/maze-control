"""Record of every line the program prints.

install() puts a recorder in front of sys.stdout and sys.stderr. Text is gathered per thread
until its line is complete, so lines printed by two threads at once no longer run together;
each whole line goes on to the terminal and is appended to printed_log.jsonl in the scratch
folder (one JSON object per line: session seconds, stream, text). Messages that Qt's own C++
code writes straight to the terminal do not pass through here.
"""

import atexit
import json
import os
import sys
import threading

import sim

_lock = threading.RLock()
_log_file = None
_installed = False


class _Recorder:
    def __init__(self, stream, name):
        self._stream = stream
        self._name = name
        self._pending = {}  # thread ident -> text of its unfinished line

    def write(self, text):
        from sim import record

        ident = threading.get_ident()
        with _lock:
            *lines, rest = (self._pending.pop(ident, '') + text).split('\n')
            if rest:
                self._pending[ident] = rest
            for line in lines:
                self._stream.write(line + '\n')
                _log_file.write(
                    json.dumps({'t': record.now(), 'stream': self._name, 'text': line}) + '\n'
                )
            if lines:
                self._stream.flush()
                _log_file.flush()
        return len(text)

    def flush(self):
        pass  # whole lines are flushed as they are written

    def finish(self):
        with _lock:
            for ident in list(self._pending):
                self.write('\n')
                self._pending.pop(ident, None)

    def __getattr__(self, name):
        return getattr(self._stream, name)


def install():
    global _log_file, _installed
    if _installed:
        return
    _installed = True
    os.makedirs(sim.run_dir(), exist_ok=True)
    _log_file = open(os.path.join(sim.run_dir(), 'printed_log.jsonl'), 'a')
    sys.stdout = _Recorder(sys.stdout, 'out')
    sys.stderr = _Recorder(sys.stderr, 'err')
    atexit.register(sys.stdout.finish)
    atexit.register(sys.stderr.finish)
