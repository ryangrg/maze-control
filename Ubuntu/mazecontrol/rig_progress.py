"""The rig checker's memory: which tests ran, what they gave and who confirmed them.

Everything is kept in one folder, so the checker can be closed and opened again without
losing anything:

- progress.json: for each test its runs (time, verdict, the line for the list), whether
  the person watching ticked "looked right", and their note;
- runs/<test>_<time>.json: one file for each run, with the measurements and every exchange;
- review.json: the verdict of whoever checked the measurements afterwards. The checker's
  window only reads this file. It is written from a terminal:

      python -m mazecontrol.rig_progress <folder> <test> ok|problem [note]
"""

import datetime
import json
import os
import sys
from dataclasses import asdict
from typing import Any

from mazecontrol.rig_tests import Outcome

PROGRESS_FILE = 'progress.json'
REVIEW_FILE = 'review.json'
RUNS_FOLDER = 'runs'
REVIEW_ARGUMENTS = 4  # the program's name, the folder, the test and the verdict
VERDICTS = ('ok', 'problem')


def _now() -> str:
    """Return the local date and time to the second."""
    return datetime.datetime.now().isoformat(timespec='seconds')


def _write(path: str, content: Any) -> None:
    """Write a JSON file so that a crash leaves the old file or the new one, never half."""
    with open(path + '.tmp', 'w') as file:
        json.dump(content, file, indent=1)
    os.replace(path + '.tmp', path)


def _read(path: str) -> dict[str, Any]:
    """Read a JSON object from a file. A missing or damaged file gives an empty one."""
    try:
        with open(path) as file:
            content = json.load(file)
    except (OSError, ValueError):
        return {}
    return content if isinstance(content, dict) else {}


class Progress:
    """The folder that holds the progress of the tests.

    Attributes:
        folder: The folder.
        tests: For each test's key: 'runs', 'looked_right', 'looked_at' and 'note'.
    """

    def __init__(self, folder: str) -> None:
        self.folder = folder
        os.makedirs(os.path.join(folder, RUNS_FOLDER), exist_ok=True)
        self._path = os.path.join(folder, PROGRESS_FILE)
        self.tests: dict[str, dict[str, Any]] = _read(self._path).get('tests', {})

    def entry(self, key: str) -> dict[str, Any]:
        """Return a test's record, made empty when the test has none yet."""
        return self.tests.setdefault(key, {'runs': [], 'looked_right': False, 'note': ''})

    def last_run(self, key: str) -> dict[str, Any] | None:
        """Return the summary of a test's latest run, or None when it never ran."""
        runs = self.entry(key)['runs']
        return runs[-1] if runs else None

    def save(self) -> None:
        """Write progress.json."""
        _write(self._path, {'tests': self.tests})

    def add_run(self, key: str, outcome: Outcome) -> str:
        """Store a run and clear the test's "looked right" tick, which was for an earlier run.

        Args:
            key: The test's key.
            outcome: What the run gave.

        Returns:
            The path of the run's file.
        """
        at = _now()
        name = f'{key}_{at.replace(":", "").replace("-", "")}.json'
        path = os.path.join(self.folder, RUNS_FOLDER, name)
        _write(path, {'test': key, 'at': at, **asdict(outcome)})
        entry = self.entry(key)
        entry['runs'].append(
            {
                'at': at,
                'ok': outcome.ok,
                'stopped': outcome.stopped,
                'summary': outcome.summary,
                'file': os.path.join(RUNS_FOLDER, name),
            }
        )
        entry['looked_right'] = False
        self.save()
        return path

    def set_looked_right(self, key: str, value: bool) -> None:
        """Store whether the person watching confirmed the test's latest run."""
        entry = self.entry(key)
        entry['looked_right'] = value
        entry['looked_at'] = _now() if value else None
        self.save()

    def set_note(self, key: str, note: str) -> None:
        """Store the note of the person watching."""
        self.entry(key)['note'] = note
        self.save()

    def review(self) -> dict[str, Any]:
        """Return the verdicts in review.json, by test key. Empty when there are none."""
        return _read(os.path.join(self.folder, REVIEW_FILE))

    def set_review(self, key: str, ok: bool, note: str) -> None:
        """Store the verdict of whoever checked a test's measurements.

        Args:
            key: The test's key.
            ok: Whether the measurements are as they should be.
            note: A line of explanation.
        """
        review = self.review()
        review[key] = {'ok': ok, 'note': note, 'at': _now()}
        _write(os.path.join(self.folder, REVIEW_FILE), review)


def main() -> None:
    """Store one verdict in review.json, from the command line."""
    if len(sys.argv) < REVIEW_ARGUMENTS or sys.argv[3] not in VERDICTS:
        sys.exit('usage: python -m mazecontrol.rig_progress <folder> <test> ok|problem [note]')
    folder, key, verdict = sys.argv[1:REVIEW_ARGUMENTS]
    Progress(folder).set_review(key, verdict == 'ok', ' '.join(sys.argv[REVIEW_ARGUMENTS:]))


if __name__ == '__main__':
    main()
