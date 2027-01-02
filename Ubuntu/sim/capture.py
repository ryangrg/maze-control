"""Capture everything a simulated run wrote, in a form in which two runs can be compared.

    python -m sim.capture make <scratch folder> <capture folder>
    python -m sim.capture compare <reference> <new>
    python -m sim.capture digest <folder of captures>
    python -m sim.capture verify <folder of captures> <digest file>

`make` reads a finished run's scratch folder and writes plain text files:
    device_log.txt   every command sent to a simulated device, with its session time
    printed.txt      every line the program printed, with its session time (the harness's own
                     "[SIM" lines are left out, because they repeat the device log)
    database.txt     every row of every table
    files/...        every file the run saved (session files, runtime JSON files). A file that
                     is not text is represented by its size and hash
    MANIFEST.json    line count and SHA-256 of each of the above
Only what cannot be equal between two runs is replaced: the scratch folder's path (<RUN>), the
date-time stamp in file names (<STAMP>), the session's date and time in the database, and the
wall-clock time in the device log's first line. Lines printed at the same session time are put
in alphabetical order, because their order between threads is not fixed.

`compare` takes two captures, or two folders holding one capture per run, and reports every file
that differs with its first differing lines. Exit status 0 when everything is equal.

`digest` prints one hash per run of a folder of captures, as JSON. The digest of the reference
set is kept in the repository (checks/reference_digest.json), so `verify` can tell whether a
folder of captures on some machine is that reference set, unchanged and complete.
"""

import datetime
import hashlib
import json
import os
import re
import sqlite3
import sys
from typing import Any

# The program writes the date without leading zeros, so it has six to eight digits: 112027
# on 1 January 2027, 12302026 on 30 December 2026
STAMP = re.compile(r'(?<!\d)\d{6,8}_\d{6}(?!\d)')
# The date and time at the start of a line in a log file written by mazecontrol/log.py
LOG_TIME = re.compile(r'^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}) ')
LOG_TIME_FORMAT = '%Y-%m-%d %H:%M:%S.%f'
RUNTIME_FILES = [
    'actuator_parameters.json',
    'state_variables_ryan.json',
    'syringe_pump_parameters_list_30ml.json',
]
SHOWN = 3  # differing lines shown per file
SESSION_INFO = '_session_info_'  # in the name of a session data file (mazecontrol/session_info.py)
# The lines of a session data file that differ from one run of a condition to the next
VARYING = re.compile(r'^( "(?:code_version|started|date|time)": ).*?(?=,?$)')
LOG_OPENED = 'session log opened'  # in the line mazecontrol/log.py starts a session log with
BUS_DEVICES = ('actuator', 'lights', 'pump')  # device kinds that share the bus thread
ARGUMENT_COUNT = 4  # entries of sys.argv: the script, the command and its two folders


def _clean(text: str, run_dir: str) -> str:
    return STAMP.sub('<STAMP>', text.replace(run_dir, '<RUN>'))


def _sender(device: str) -> str:
    """Name the thread a device's commands come from, as far as their order goes.

    Barriers, lights and pumps share the bus and its one thread. Every other kind of device
    is taken as a sender of its own.
    """
    kind = device.split('[')[0]
    return 'bus' if kind in BUS_DEVICES else kind


def _device_log_lines(run_dir: str) -> list[str]:
    """Return the device log's lines, with those of one instant in a fixed order.

    Commands that different threads send at the same session time reach the log in an
    order that chance decides (a cue command and a barrier command, since the cue wait is
    0). So the lines of one instant are put in the order of their senders' names. The order
    within one sender is kept: the sort is stable.
    """
    events = []
    with open(os.path.join(run_dir, 'device_log.jsonl')) as f:
        for line in f:
            event = json.loads(line)
            event.pop('wall_time', None)
            events.append(event)
    events.sort(key=lambda event: (event['t'], _sender(event['device'])))
    return [_clean(json.dumps(event), run_dir) for event in events]


def _printed_lines(run_dir: str) -> list[str]:
    printed = []
    path = os.path.join(run_dir, 'printed_log.jsonl')
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                entry = json.loads(line)
                if not entry['text'].startswith('[SIM'):
                    printed.append((entry['t'], entry['stream'], _clean(entry['text'], run_dir)))
    return [f'{t:.3f} {stream} {text}' for t, stream, text in sorted(printed)]


def _database_lines(run_dir: str) -> list[str]:
    lines = []
    connection = sqlite3.connect(os.path.join(run_dir, 'MazeControl.db'))
    tables = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
    ]
    for table in tables:
        # A table's name cannot be a query parameter. It comes from the database's own
        # catalogue and is quoted here, so no text from outside reaches the query.
        quoted = '"' + table.replace('"', '""') + '"'
        cursor = connection.execute(f'SELECT * FROM {quoted} ORDER BY rowid')  # noqa: S608
        columns = [column[0] for column in cursor.description]
        lines.append(f'TABLE {table}: ' + ', '.join(columns))
        for row in cursor:
            values = [_clean(value, run_dir) if isinstance(value, str) else value for value in row]
            if table == 'session':
                values[columns.index('date')], values[columns.index('time')] = '<DATE>', '<TIME>'
            lines.append(json.dumps(values))
    connection.close()
    return lines


def _times_from_first_line(lines: list[str]) -> list[str]:
    """Rewrite each log line's time as seconds since the first line, in a repeatable order.

    A session log's lines start with the date and time they were written at. Two runs of one
    condition are made at different times, so only the time since the log's first line can be
    compared. Lines without a time (a traceback's lines) stay with the line before them.

    Two threads that write at the same simulated instant do so in either order, from one run
    to the next. Lines of one instant are therefore put in the order of their thread's name;
    the lines of one thread keep their own order.

    Args:
        lines: The lines of a log file written by mazecontrol/log.py.

    Returns:
        The lines, each time replaced by a plus sign and the seconds since the first time.
    """
    first = None
    entries: list[tuple[float, str, list[str]]] = []  # seconds, thread, the entry's lines
    for line in lines:
        found = LOG_TIME.match(line)
        if found:
            written = datetime.datetime.strptime(found.group(1), LOG_TIME_FORMAT).timestamp()
            first = written if first is None else first
            rest = line[found.end() :]
            thread = (rest.split() + ['', ''])[1]  # the level comes first, then the thread
            entries.append((written - first, thread, [f'+{written - first:.3f} {rest}']))
        elif entries:
            entries[-1][2].append(line)
        else:
            entries.append((0.0, '', [line]))
    # A command sent just before the session log is opened is answered on another thread,
    # and whether that thread's line falls inside the log is chance. Lines of other threads
    # at the instant of the log's first line are therefore left out.
    opener = next(
        (entry[1] for entry in entries if LOG_OPENED in entry[2][0]),
        entries[0][1] if entries else '',
    )
    entries = [entry for entry in entries if entry[0] > 0 or entry[1] in (opener, '')]
    entries.sort(key=lambda entry: entry[:2])  # stable: a thread's lines keep their order
    return [line for entry in entries for line in entry[2]]


def _saved_files(run_dir: str) -> dict[str, list[str]]:
    output = {}
    saved = [os.path.join(run_dir, name) for name in RUNTIME_FILES]
    for folder, _, names in os.walk(os.path.join(run_dir, 'Session Data')):
        saved += [os.path.join(folder, name) for name in names]
    for path in sorted(saved):
        if not os.path.exists(path):
            continue
        name = 'files/' + _clean(os.path.relpath(path, run_dir), run_dir)
        with open(path, 'rb') as f:
            data = f.read()
        try:
            lines = _clean(data.decode('utf-8'), run_dir).splitlines()
            if SESSION_INFO in os.path.basename(path):
                lines = [VARYING.sub(r'\1"<VARIES>"', line) for line in lines]
            output[name] = _times_from_first_line(lines) if path.endswith('.log') else lines
        except UnicodeDecodeError:
            output[name] = [
                f'not text: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}'
            ]
    return output


def _write(output: dict[str, list[str]], capture_dir: str) -> dict[str, dict[str, Any]]:
    manifest = {}
    for name, lines in sorted(output.items()):
        text = '\n'.join(lines) + '\n'
        path = os.path.join(capture_dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            f.write(text)
        manifest[name] = {'lines': len(lines), 'sha256': hashlib.sha256(text.encode()).hexdigest()}
    with open(os.path.join(capture_dir, 'MANIFEST.json'), 'w') as f:
        json.dump(manifest, f, indent=1)
    return manifest


def make(run_dir: str, capture_dir: str) -> dict[str, dict[str, Any]]:
    """Write the capture of one finished run.

    The run's device log, printed lines, database and saved files are read in that order, and
    then the capture's text files and MANIFEST.json are written. In every text the scratch
    folder's path is replaced by <RUN> and a date-time stamp by <STAMP>. See the module
    docstring for what each file holds.

    Args:
        run_dir: The run's scratch folder (device_log.jsonl, printed_log.jsonl, MazeControl.db,
            the runtime JSON files and the Session Data folder).
        capture_dir: The folder to write the capture into. It is made if it does not exist.

    Returns:
        The manifest as written to MANIFEST.json: for each capture file, by its name, a dict
        with its line count ('lines') and the SHA-256 of its text ('sha256').
    """
    run_dir = os.path.abspath(run_dir)
    output: dict[str, list[str]] = {}
    output['device_log.txt'] = _device_log_lines(run_dir)
    output['printed.txt'] = _printed_lines(run_dir)
    output['database.txt'] = _database_lines(run_dir)
    output.update(_saved_files(run_dir))
    return _write(output, capture_dir)


def _manifest(capture_dir: str) -> dict[str, dict[str, Any]]:
    with open(os.path.join(capture_dir, 'MANIFEST.json')) as f:
        return json.load(f)


def compare_one(reference: str, new: str, label: str = '') -> bool:
    """Print the differences between two captures.

    Files are compared by the SHA-256 in each capture's MANIFEST.json. For a file that differs,
    the first SHOWN differing lines are printed, or the first extra line when one file only
    continues the other.

    Args:
        reference: The folder of the reference capture.
        new: The folder of the capture to compare with the reference.
        label: Text printed in front of each reported file name.

    Returns:
        True when the two captures hold the same files with the same text.
    """
    want, got = _manifest(reference), _manifest(new)
    equal = True
    for name in sorted(set(want) | set(got)):
        if name not in got or name not in want:
            print(f'{label}{name}: only in the {"reference" if name in want else "new run"}')
            equal = False
        elif want[name]['sha256'] != got[name]['sha256']:
            equal = False
            with open(os.path.join(reference, name)) as f:
                a = f.read().splitlines()
            with open(os.path.join(new, name)) as f:
                b = f.read().splitlines()
            different = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
            print(
                f'{label}{name}: {len(a)} lines in the reference, {len(b)} in the new run, '
                f'{len(different)} of the shared lines differ'
            )
            for i in different[:SHOWN]:
                print(
                    f'    line {i + 1}\n      reference: {a[i][:200]}\n'
                    f'      new run:   {b[i][:200]}'
                )
            if not different and len(a) != len(b):
                longer, which = (a, 'reference') if len(a) > len(b) else (b, 'new run')
                print(f'    first extra line, in the {which}: {longer[min(len(a), len(b))][:200]}')
    return equal


def compare(reference: str, new: str) -> bool:
    """Compare two captures, or two folders that hold one capture per run, and print the result.

    A folder with a MANIFEST.json is taken as one capture. Otherwise every subfolder of the
    reference that holds a MANIFEST.json is one run, and it is compared with the subfolder of
    the same name in the new set. Runs that exist only in the new set are not reported.

    Args:
        reference: The reference capture, or the folder of reference captures.
        new: The capture, or the folder of captures, to compare with the reference.

    Returns:
        True when everything is equal. For folders of captures, that means every run of the
        reference has an equal capture in the new set and the reference holds at least one run.
    """
    if os.path.exists(os.path.join(reference, 'MANIFEST.json')):
        return compare_one(reference, new)
    runs = sorted(
        name
        for name in os.listdir(reference)
        if os.path.exists(os.path.join(reference, name, 'MANIFEST.json'))
    )
    equal = 0
    for run in runs:
        if not os.path.exists(os.path.join(new, run, 'MANIFEST.json')):
            print(f'{run}: no capture in the new set')
        elif compare_one(os.path.join(reference, run), os.path.join(new, run), label=f'{run}: '):
            equal += 1
    print(f'{equal} of {len(runs)} runs equal to the reference')
    return equal == len(runs) and bool(runs)


def digest(folder: str) -> dict[str, str]:
    """Hash each run of a folder of captures.

    Args:
        folder: A folder that holds one capture per run.

    Returns:
        For each run, by its name, the SHA-256 of its MANIFEST.json, which in turn holds the
        hash of every file of the capture.
    """
    hashes = {}
    for run in sorted(os.listdir(folder)):
        path = os.path.join(folder, run, 'MANIFEST.json')
        if os.path.exists(path):
            with open(path, 'rb') as f:
                hashes[run] = hashlib.sha256(f.read()).hexdigest()
    return hashes


def verify(folder: str, digest_file: str) -> bool:
    """Check a folder of captures against a stored digest, and print what differs.

    Args:
        folder: A folder that holds one capture per run.
        digest_file: A JSON file as `digest` prints it.

    Returns:
        True when the folder holds exactly the runs of the digest, each with the same hash.
    """
    with open(digest_file) as f:
        expected: dict[str, str] = json.load(f)
    found = digest(folder) if os.path.isdir(folder) else {}
    for run in sorted(set(expected) | set(found)):
        if run not in found:
            print(f'{run}: not in the folder')
        elif run not in expected:
            print(f'{run}: not in the digest')
        elif found[run] != expected[run]:
            print(f'{run}: differs from the digest')
    return found == expected and bool(expected)


if __name__ == '__main__':
    if len(sys.argv) == ARGUMENT_COUNT and sys.argv[1] == 'make':
        for name, entry in make(sys.argv[2], sys.argv[3]).items():
            print(f'{entry["lines"]:8d} lines  {name}')
    elif len(sys.argv) == ARGUMENT_COUNT and sys.argv[1] == 'compare':
        same = compare(sys.argv[2], sys.argv[3])
        print('captures are equal' if same else 'captures DIFFER')
        sys.exit(0 if same else 1)
    elif len(sys.argv) == ARGUMENT_COUNT - 1 and sys.argv[1] == 'digest':
        print(json.dumps(digest(sys.argv[2]), indent=1))
    elif len(sys.argv) == ARGUMENT_COUNT and sys.argv[1] == 'verify':
        same = verify(sys.argv[2], sys.argv[3])
        print('the folder is the reference set' if same else 'the folder is NOT the reference set')
        sys.exit(0 if same else 1)
    else:
        sys.exit(__doc__)
