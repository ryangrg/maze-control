"""The session data file: what is needed to rebuild a session's plan, saved in its folder.

When a session starts, the program writes one JSON file into the session's data folder,
beside the session's log:

    <subject>_session_info_<session number>_<date>_<time>.json

The file holds the session's settings (subject, session type, cue configuration, seed,
reward volume), the start-and-goal pairs that the seed gave, and the action vector table as
it stood at the start. With it a session can be rebuilt without the database. The session's
rules may rewrite the rest of the table during the session (a goal that moves after a
criterion, for example). Those changes follow from the trial outcomes, which are in the
session's trial file, and are not in this file.
"""

import datetime
import json
from pathlib import Path
from typing import Any

FORMAT = 1  # raise when a key is renamed or removed, so a reader can tell the layouts apart
NAME_PART = '_session_info_'  # every session data file has this in its name
# The keys of the program's session information that are copied into the file, in file order
SETTINGS = (
    'session_id',
    'subject_name',
    'subject_id',
    'session_number',
    'date',
    'time',
    'behavior',
    'session_type',
    'cue_conf',
    'seed',
    'reward_volume',
    'delay',
    'cue_goal_index',
    'cue_index',
)


def code_version(start: Path | None = None) -> str | None:
    """Return the git commit of the code that is running, or None when it cannot be read.

    The commit is read from the repository's own files, so no git program is needed.

    Args:
        start: A folder inside the repository. Defaults to this module's folder.
    """
    folder = (start or Path(__file__)).resolve()
    for parent in (folder, *folder.parents):
        head = parent / '.git' / 'HEAD'
        if not head.is_file():
            continue
        try:
            text = head.read_text(encoding='utf-8').strip()
            if not text.startswith('ref: '):
                return text  # a detached checkout: HEAD holds the commit itself
            ref = text[len('ref: ') :]
            loose = parent / '.git' / ref
            if loose.is_file():
                return loose.read_text(encoding='utf-8').strip()
            for line in (parent / '.git' / 'packed-refs').read_text(encoding='utf-8').splitlines():
                if line.endswith(' ' + ref):
                    return line.split(' ')[0]
        except OSError:
            return None
        return None
    return None


def build(
    info: dict[str, Any],
    program: str,
    header: list[str],
    started: datetime.datetime | None = None,
) -> dict[str, Any]:
    """Return the contents of a session data file.

    Args:
        info: The program's session information (session_general_info).
        program: The name of the control program that runs the session.
        header: The column names of the readable action vector table.
        started: When the session was started. Defaults to now.
    """
    started = started or datetime.datetime.now().astimezone()
    data: dict[str, Any] = {
        'format': FORMAT,
        'program': program,
        'code_version': code_version(),
        'started': started.isoformat(timespec='seconds'),
    }
    data.update({key: info.get(key) for key in SETTINGS})
    data['start_goal_pairs'] = info.get('start_goal_pairs')
    data['action_vector_header'] = header
    data['action_vectors_readable'] = info.get('readable_action_vector_list')
    data['action_vectors'] = info.get('action_vector_list')
    return data


def _plain(value: Any) -> Any:  # noqa: ANN401 (any value that json cannot write)
    """Turn a value that json cannot write (a numpy number, for example) into a plain one."""
    return value.item() if hasattr(value, 'item') else str(value)


def write(folder: str | Path, stem: str, data: dict[str, Any]) -> Path:
    """Write a session data file and return its path.

    The file is written under a temporary name and then renamed, so a reader never finds
    half a file.

    Args:
        folder: The session's data folder, which must exist.
        stem: The file's name without its ending. The file is <folder>/<stem>.json.
        data: The contents, from build().
    """
    path = Path(folder) / f'{stem}.json'
    rows = {'action_vectors_readable', 'action_vectors', 'start_goal_pairs'}
    lines = ['{']
    for number, (key, value) in enumerate(data.items()):
        end = '' if number == len(data) - 1 else ','
        if key in rows and value:
            # one row of the table on each line, so the file can be read by eye
            lines.append(f' {json.dumps(key)}: [')
            lines += [
                f'  {json.dumps(row, default=_plain)}{"" if n == len(value) - 1 else ","}'
                for n, row in enumerate(value)
            ]
            lines.append(f' ]{end}')
        else:
            lines.append(f' {json.dumps(key)}: {json.dumps(value, default=_plain)}{end}')
    lines.append('}')
    temporary = path.with_suffix('.json.part')
    temporary.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    temporary.replace(path)
    return path


def read(path: str | Path) -> dict[str, Any]:
    """Return the contents of a session data file.

    Args:
        path: The file's path.
    """
    data: dict[str, Any] = json.loads(Path(path).read_text(encoding='utf-8'))
    return data
