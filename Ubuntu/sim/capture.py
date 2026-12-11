"""Capture everything a simulated run wrote, in a form in which two runs can be compared.

    python -m sim.capture make <scratch folder> <capture folder>
    python -m sim.capture compare <reference> <new>

`make` reads a finished run's scratch folder and writes plain text files:
    device_log.txt   every command sent to a simulated device, with its session time
    printed.txt      every line the program printed, with its session time (the harness's own
                     "[SIM" lines are left out; they repeat the device log)
    database.txt     every row of every table
    files/...        every file the run saved (session files, runtime JSON files); a file that
                     is not text is represented by its size and hash
    MANIFEST.json    line count and SHA-256 of each of the above
Only what cannot be equal between two runs is replaced: the scratch folder's path (<RUN>), the
date-time stamp in file names (<STAMP>), the session's date and time in the database, and the
wall-clock time in the device log's first line. Lines printed at the same session time are put
in alphabetical order, because their order between threads is not fixed.

`compare` takes two captures, or two folders holding one capture per run, and reports every file
that differs with its first differing lines. Exit status 0 when everything is equal.
"""

import hashlib
import json
import os
import re
import sqlite3
import sys

STAMP = re.compile(r'\d{8}_\d{6}')
RUNTIME_FILES = [
    'actuator_parameters.json',
    'state_variables_ryan.json',
    'syringe_pump_parameters_list_30ml.json',
]
SHOWN = 3  # differing lines shown per file


def make(run_dir, capture_dir):
    run_dir = os.path.abspath(run_dir)

    def clean(text):
        return STAMP.sub('<STAMP>', text.replace(run_dir, '<RUN>'))

    output = {}

    lines = []
    with open(os.path.join(run_dir, 'device_log.jsonl')) as f:
        for line in f:
            event = json.loads(line)
            event.pop('wall_time', None)
            lines.append(clean(json.dumps(event)))
    output['device_log.txt'] = lines

    printed = []
    path = os.path.join(run_dir, 'printed_log.jsonl')
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                entry = json.loads(line)
                if not entry['text'].startswith('[SIM'):
                    printed.append((entry['t'], entry['stream'], clean(entry['text'])))
    output['printed.txt'] = [f'{t:.3f} {stream} {text}' for t, stream, text in sorted(printed)]

    lines = []
    connection = sqlite3.connect(os.path.join(run_dir, 'MazeControl.db'))
    tables = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
    ]
    for table in tables:
        cursor = connection.execute(f'SELECT * FROM [{table}] ORDER BY rowid')
        columns = [column[0] for column in cursor.description]
        lines.append(f'TABLE {table}: ' + ', '.join(columns))
        for row in cursor:
            row = [clean(value) if isinstance(value, str) else value for value in row]
            if table == 'session':
                row[columns.index('date')], row[columns.index('time')] = '<DATE>', '<TIME>'
            lines.append(json.dumps(row))
    connection.close()
    output['database.txt'] = lines

    saved = [os.path.join(run_dir, name) for name in RUNTIME_FILES]
    for folder, _, names in os.walk(os.path.join(run_dir, 'Session Data')):
        saved += [os.path.join(folder, name) for name in names]
    for path in sorted(saved):
        if not os.path.exists(path):
            continue
        name = 'files/' + clean(os.path.relpath(path, run_dir))
        with open(path, 'rb') as f:
            data = f.read()
        try:
            output[name] = clean(data.decode('utf-8')).splitlines()
        except UnicodeDecodeError:
            output[name] = [
                f'not text: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}'
            ]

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


def _manifest(capture_dir):
    with open(os.path.join(capture_dir, 'MANIFEST.json')) as f:
        return json.load(f)


def compare_one(reference, new, label=''):
    """Print the differences between two captures. True when there are none."""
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
                    f'    line {i + 1}\n      reference: {a[i][:200]}\n      new run:   {b[i][:200]}'
                )
            if not different and len(a) != len(b):
                longer, which = (a, 'reference') if len(a) > len(b) else (b, 'new run')
                print(f'    first extra line, in the {which}: {longer[min(len(a), len(b))][:200]}')
    return equal


def compare(reference, new):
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


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'make':
        for name, entry in make(sys.argv[2], sys.argv[3]).items():
            print(f'{entry["lines"]:8d} lines  {name}')
    elif len(sys.argv) == 4 and sys.argv[1] == 'compare':
        same = compare(sys.argv[2], sys.argv[3])
        print('captures are equal' if same else 'captures DIFFER')
        sys.exit(0 if same else 1)
    else:
        sys.exit(__doc__)
