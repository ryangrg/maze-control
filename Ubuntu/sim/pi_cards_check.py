"""Check the Pi backups, the choice of cards and the card writer's window, without root.

    MAZE_CONTROL_SIM=1 python -m sim.pi_cards_check

No Pi is contacted and no drive is written. Stand-in 'ssh' and 'pkexec' programs, first on the
PATH, take the place of the network and of the card writer. The card writer itself is checked
on a disk image by checks/card_writer_check.sh.

- cards: from a listing with the rig's own drives, only the card in the reader is offered.
- backup: the facts are read, an archive is stored and read back, and only the newest
  backups stay. A cut-off copy, a running tracker and an unreadable file leave nothing behind.
- save: 'Back up now' makes a backup of the chosen Pi, reports a failure, and does nothing
  while a control program is open.
- location: the chosen folder is stored with the other settings unchanged, and used. A folder
  for session data, or one that cannot be written, is refused. The write part offers the
  earlier folder and any folder with backups the user browses to, and drops one that is gone.
- window: the button needs a backup and a card, No erases nothing, and each way the writer can
  end gives its own message.
"""

import io
import json
import os
import shutil
import stat
import sys
import tarfile
import tempfile
import time
from collections.abc import Callable
from typing import Any

import sim

if not sim.enabled():
    sys.exit('Set MAZE_CONTROL_SIM=1; this check must not run against the real rig.')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from pi_cards import app, backup, store, write_card  # noqa: E402 (after the guard)
from PyQt5.QtWidgets import QApplication, QMessageBox  # noqa: E402 (after the guard)

TABLE = """label: dos
label-id: 0xb05a942c
device: /dev/mmcblk0
unit: sectors

/dev/mmcblk0p1 : start=        8192, size=      524288, type=c
/dev/mmcblk0p2 : start=      532480, size=    61801472, type=83
"""
FACTS = f"""hostname=test-pi
model=Raspberry Pi 4
system=Test System
root_device=/dev/mmcblk0p2
boot_device=/dev/mmcblk0p1
root_used=1000000
boot_used=1000
tracking=no
{TABLE}"""
CONFIG = {'video_pi_host': 'pi.test', 'display_a_host': 'pi.test', 'display_b_host': 'pi.test'}
CARD_BYTES = 31914983424
# Answers as the Pi would; the case is chosen by an environment variable
SSH = """#!/bin/bash
case "$*" in
*sfdisk*) if [ "$CASE" = tracking ]; then sed s/tracking=no/tracking=yes/ "$DATA/facts"
          else cat "$DATA/facts"; fi ;;
*directory=/boot*) cat "$DATA/boot.tar.gz"; echo "STATUS 0 0" >&2 ;;
*) case "$CASE" in
   cut) head -c 100 "$DATA/root.tar.gz"; echo "STATUS 0 0" >&2 ;;
   unreadable) cat "$DATA/root.tar.gz"; echo "tar: ./x: Cannot open" >&2; echo "STATUS 2 0" >&2 ;;
   dropped) cat "$DATA/root.tar.gz"; exit 255 ;;
   *) cat "$DATA/root.tar.gz"; echo "tar: ./log: file changed as we read it" >&2
      echo "STATUS 1 0" >&2 ;;
   esac ;;
esac
"""
PKEXEC = """#!/bin/bash
echo "$@" > "$DATA/pkexec_arguments"
case "$CASE" in
done) echo "PROGRESS 40 Writing the root files"; echo DONE ;;
refused) echo "REFUSED the backup is damaged"; exit 1 ;;
error) echo "PROGRESS 10 Writing"; echo "ERROR the card does not match"; exit 1 ;;
killed) echo "PROGRESS 10 Writing"; exit 137 ;;
password) exit 126 ;;
esac
"""


def drive(name: str, size: int, **changes: Any) -> dict[str, Any]:
    """Describe a drive as lsblk does, by default a card in a USB reader."""
    entry = {'name': name, 'size': size, 'type': 'disk', 'tran': 'usb', 'rm': True, 'ro': False}
    more = {'vendor': 'Generic ', 'model': 'Reader', 'serial': 'S1', 'mountpoint': None}
    return {**entry, **more, **changes}


def check_cards() -> None:
    """Offer the card and nothing else."""
    root = {'name': 'sdb5', 'mountpoint': '/'}
    photo = {'name': 'sdd1', 'mountpoint': '/media/user/PHOTOS'}
    used = {'name': 'sdh1', 'mountpoint': '/mnt/work'}
    drives = [
        drive('sda', 500107862016, tran='sata', rm=False),
        drive('sdb', 250059350016, tran='sata', rm=False, children=[root]),
        drive('sdc', 5000981078016, rm=False),  # the external hard disk
        drive('sdd', CARD_BYTES, children=[photo]),
        drive('sde', 0),  # a reader with no card in it
        drive('sdf', 5000981078016),  # a hard disk that claims to be removable
        drive('sdg', CARD_BYTES, ro=True),
        drive('sdh', CARD_BYTES, children=[used]),
        drive('loop0', CARD_BYTES, type='loop', tran=None),
    ]
    cards = write_card.cards_in({'blockdevices': drives})
    assert [card.device for card in cards] == ['/dev/sdd'], cards
    assert cards[0].mounts == ('/media/user/PHOTOS',)
    assert cards[0].name == 'Generic Reader'


def check_programs() -> None:
    """Recognise a control program by its command line."""
    python = '/envs/maze/bin/python'
    assert store.is_control_program([python, 'main_2s2c_v2.py'])
    assert store.is_control_program([python, '/x/MazeControl/main_ryan .py'])
    assert not store.is_control_program([python, '-m', 'pi_cards.backup'])
    assert not store.is_control_program(['vim', 'main_ryan.py'])


def make_archive(path: str, names: list[str]) -> None:
    """Write a small archive with the given files."""
    with tarfile.open(path, 'w:gz') as archive:
        for name in names:
            content = os.urandom(5000)
            entry = tarfile.TarInfo(name)
            entry.size = len(content)
            archive.addfile(entry, io.BytesIO(content))


def expect_failure(case: str, folder: str, words: str) -> None:
    """Make a backup that must fail and leave the folder as it was."""
    os.environ['CASE'] = case
    before = sorted(os.listdir(os.path.join(folder, 'tracker')))
    try:
        backup.back_up(store.PIS[0], CONFIG, folder)
    except backup.BackupError as error:
        assert words in str(error), (case, str(error))
    else:
        raise AssertionError(f'{case}: no error')
    assert sorted(os.listdir(os.path.join(folder, 'tracker'))) == before, case


def check_backup(folder: str) -> None:
    """Make backups of a stand-in Pi, good and bad."""
    tracker = store.PIS[0]
    made = []
    for _ in range(store.KEEP + 1):
        os.environ['CASE'] = 'good'
        made.append(backup.back_up(tracker, CONFIG, folder))
        time.sleep(1.1)  # the name has the second in it
    kept = store.backups(folder, tracker)
    assert [item.path for item in kept] == made[:0:-1], (made, kept)
    manifest = kept[0].manifest
    assert (manifest['label_id'], manifest['root_start']) == ('0xb05a942c', 532480)
    assert manifest['archives']['root']['entries'] == 2
    assert manifest['warnings'] == ['tar: ./log: file changed as we read it']
    write_card.check_sums(kept[0].path, write_card.read_manifest(kept[0].path), lambda *_: None)
    expect_failure('cut', folder, 'damaged')
    expect_failure('unreadable', folder, 'Cannot open')
    expect_failure('dropped', folder, 'failed')
    expect_failure('tracking', folder, 'tracker is running')
    try:
        backup.parse_facts(FACTS.replace('mmcblk0p2 :', 'mmcblk0p5 :'))
    except backup.BackupError:
        pass
    else:
        raise AssertionError('an unusual card was accepted')
    assert backup.run([tracker], {}, folder) == 1  # no address in the settings


def wait(condition: Callable[[], bool]) -> None:
    """Run the window until a condition holds."""
    limit = time.monotonic() + 10
    while not condition():
        assert time.monotonic() < limit, 'the window did not get there'
        QApplication.processEvents()
        time.sleep(0.01)


def check_save(folder: str, data: str) -> None:
    """Make a backup with the window's button, a good one and a failing one."""
    config = os.path.join(data, 'config.json')
    with open(config, 'w') as file:
        json.dump(CONFIG, file)
    os.environ['CASE'] = 'good'
    window = app.Window(folder, config)
    assert window.latest.text().count('none') == 2  # only the tracker has backups so far
    store.control_program_open = lambda: True
    window.save.click()
    assert window.process is None and 'control program' in window.message.text()
    store.control_program_open = lambda: False
    window.source.setCurrentIndex(3)
    window.save.click()
    assert not window.save.isEnabled() and not window.close()
    wait(lambda: window.process is None)
    assert 'Backup done' in window.message.text(), window.message.text()
    assert len(store.backups(folder, store.PIS[2])) == 1
    assert not store.backups(folder, store.PIS[1])  # only the chosen Pi
    assert window.latest.text().count('none') == 1 and window.save.isEnabled()
    os.environ['CASE'] = 'cut'
    window.source.setCurrentIndex(0)
    window.save.click()
    wait(lambda: window.process is None)
    assert window.message.text().count('FAILED') == 3, window.message.text()
    assert window.close()


def check_location(folder: str, work: str) -> None:
    """Change the backup folder in the window, to good and bad places."""
    config, sessions = os.path.join(work, 'settings.json'), os.path.join(work, 'sessions')
    inside, other = os.path.join(sessions, 'Uptime Logs'), os.path.join(work, 'other')
    settings = {**CONFIG, 'data_dir': sessions, store.FOLDER_KEY: folder}
    with open(config, 'w') as file:
        json.dump(settings, file)
    os.makedirs(inside)
    os.mkdir(other)
    window = app.Window(folder, config)
    assert window.location.text() == folder and window.found
    chosen = ['']
    app.ask_folder = lambda *_: chosen[-1]
    for place, words in {'': '', inside: 'session data', '/proc': 'cannot be written'}.items():
        chosen.append(place)
        window.change.click()
        assert words in window.message.text(), (place, window.message.text())
        assert window.folder == folder and store.load_config(config) == settings, place
    chosen.append(other)
    window.change.click()
    assert window.location.text() == other and not window.found  # no backups there yet
    places = {store.FOLDER_KEY: other, store.EARLIER_KEY: [folder]}
    assert store.load_config(config) == {**settings, **places}
    assert [window.origin.itemText(index) for index in range(window.origin.count())] == [
        other,
        folder,
    ]
    window.origin.setCurrentIndex(1)  # write from the earlier location, save to the new one
    assert window.found and window.found[0].path.startswith(folder) and window.folder == other
    os.environ['CASE'] = 'good'
    window.source.setCurrentIndex(1)
    window.save.click()
    assert not window.change.isEnabled()
    wait(lambda: window.process is None)
    assert len(store.backups(other, store.PIS[0])) == 1, window.message.text()
    assert window.origin.currentText() == other and window.found
    third = os.path.join(work, 'third')
    chosen.append(work)
    window.browse.click()
    assert 'holds no backups' in window.message.text() and window.origin.count() == 2
    shutil.copytree(other, third)
    chosen.append(third)
    window.browse.click()
    assert window.origin.currentText() == third and window.found[0].path.startswith(third)
    assert window.folder == other  # browsing does not move new backups
    shutil.rmtree(third)
    window.show_cards()  # what the timer calls: the drive is gone
    assert window.origin.currentText() == other and window.found[0].path.startswith(other)
    chosen.append(folder)
    window.change.click()
    assert store.load_config(config)[store.EARLIER_KEY] == [other]
    assert window.found and window.close()


def check_window(folder: str, data: str) -> None:
    """Press the window's button in every situation."""
    plugged: list[write_card.Card] = []
    write_card.list_cards = lambda: list(plugged)
    store.control_program_open = lambda: False
    window = app.Window(folder)
    assert not window.button.isEnabled()  # no card
    small = write_card.Card('/dev/sdx', 100_000_000, 'Small', '', ())
    card = write_card.Card('/dev/sdy', CARD_BYTES, 'Reader', 'S1', ())
    plugged += [small, card]
    window.show_cards()
    assert window.button.isEnabled()
    window.pi.setCurrentIndex(1)
    assert not window.button.isEnabled()  # no backup of this Pi
    window.pi.setCurrentIndex(0)

    answers = [QMessageBox.No]
    setattr(app.QMessageBox, 'warning', lambda *_: answers[-1])  # noqa: B010 (mypy refuses a plain assignment to a method)
    arguments = os.path.join(data, 'pkexec_arguments')
    window.button.click()
    assert 'too small' in window.message.text() and window.process is None
    window.card.setCurrentIndex(1)
    window.button.click()
    assert window.process is None and not os.path.exists(arguments)  # the answer was No
    store.control_program_open = lambda: True
    window.button.click()
    assert 'control program' in window.message.text() and window.process is None
    store.control_program_open = lambda: False

    answers.append(QMessageBox.Yes)
    endings = {
        'done': 'Done. Every file',
        'refused': 'Nothing was erased: the backup is damaged',
        'error': 'do not use this card: the card does not match',
        'killed': 'do not use this card',
        'password': 'password was not given',
    }
    for case, words in endings.items():
        os.environ['CASE'] = case
        window.button.click()
        assert not window.button.isEnabled() and not window.close(), case
        wait(lambda: window.process is None)
        assert words in window.message.text(), (case, window.message.text())
        assert window.card.currentIndex() == 1, case
    with open(arguments) as file:
        given = file.read()
    assert f'--device=/dev/sdy --bytes={CARD_BYTES} --serial=S1' in given, given
    assert window.close()


def main() -> None:
    """Run every part."""
    check_cards()
    check_programs()
    with tempfile.TemporaryDirectory() as work:
        data, programs = os.path.join(work, 'data'), os.path.join(work, 'bin')
        folder = os.path.join(work, 'backups')
        os.mkdir(data)
        os.mkdir(programs)
        for name, text in {'ssh': SSH, 'pkexec': PKEXEC}.items():
            path = os.path.join(programs, name)
            with open(path, 'w') as file:
                file.write(text)
            os.chmod(path, stat.S_IRWXU)
        os.environ.update(DATA=data, PATH=f'{programs}:{os.environ["PATH"]}')
        with open(os.path.join(data, 'facts'), 'w') as file:
            file.write(FACTS)
        make_archive(os.path.join(data, 'boot.tar.gz'), ['./cmdline.txt'])
        make_archive(os.path.join(data, 'root.tar.gz'), ['./etc/fstab', './home/x'])
        check_backup(folder)
        application = QApplication(sys.argv[:1])
        check_window(folder, data)
        check_save(folder, data)
        check_location(folder, work)
        application.quit()
    print(json.dumps({'pi_cards_check': 'passed'}))


if __name__ == '__main__':
    main()
