"""The window that backs up the Raspberry Pis' SD cards and writes a backup onto a card.

    python -m pi_cards.app [--folder FOLDER] [--config FILE]
    python -m pi_cards.app --install-launcher [the same options]

Run it on the rig from the Ubuntu folder. It has two parts:

- Save: 'Back up now' copies the Pis' cards over the network with backup.py. No card leaves
  its Pi.
- Write: choose the location to read from, a Pi, one of its backups and a card in a USB
  reader, then press the button.
  The card is erased, written and compared with the backup by write_card.py, which asks for
  the computer's password. Only cards are listed, never the computer's own drives or an
  external hard disk (write_card.cards_in).

The window shows the folder that holds the backups. 'Change' stores another one in
local_config.json. The backups already made stay where they are, and the write part still
offers their folder while its drive is connected.

--install-launcher puts an icon on the desktop that starts this window with the same settings.
"""

import argparse
import logging
import os
import shutil
import subprocess
import sys

from PyQt5.QtCore import QProcess, QStorageInfo, Qt, QTimer, QUrl
from PyQt5.QtGui import QCloseEvent, QDesktopServices
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pi_cards import store, write_card

log = logging.getLogger('maze.pi_cards')

TITLE = 'Pi Card Backup'
LAUNCHER = 'Pi Card Backup.desktop'
ALL_PIS = 'All three'
WRITER = os.path.abspath(write_card.__file__)
CARD_POLL_MS = 2000
DRIVE_FOLDERS = ('/mnt/', '/media/', '/run/media/')  # where data drives are mounted
WINDOW_WIDTH = 640
PASSWORD_REFUSED = (126, 127)  # pkexec's exit statuses when the password was not given


def backup_text(backup: store.Backup) -> str:
    """Describe a backup in one line.

    Args:
        backup: The backup.

    Returns:
        Its date, the size of its files and the Pi's system.
    """
    manifest = backup.manifest
    created = str(manifest['created']).replace('T', '  ')
    return f'{created}   ({manifest["root_used"] / 1e9:.1f} GB, {manifest["system"]})'


def card_text(card: write_card.Card) -> str:
    """Describe a card in one line.

    Args:
        card: The card.

    Returns:
        Its size, its reader and its device name.
    """
    return f'{card.size / 1e9:.0f} GB card in {card.name}  ({card.device})'


def data_drives() -> list[str]:
    """List the folders at which the computer's data drives are mounted.

    Returns:
        The paths, in alphabetical order. The system drive is not among them.
    """
    mounted = [volume.rootPath() for volume in QStorageInfo.mountedVolumes()]
    return sorted(path for path in mounted if path.startswith(DRIVE_FOLDERS))


def ask_folder(parent: QWidget, title: str, start: str) -> str:
    """Ask the user for a folder, with every data drive in the dialog's side bar.

    Qt's own dialog is used, because the desktop's leaves out drives mounted under /mnt.

    Args:
        parent: The window the dialog belongs to.
        title: The dialog's title.
        start: The folder it opens in.

    Returns:
        The absolute path, or '' when the user cancelled.
    """
    dialog = QFileDialog(parent, title, start)
    dialog.setFileMode(QFileDialog.Directory)
    dialog.setOptions(QFileDialog.ShowDirsOnly | QFileDialog.DontUseNativeDialog)
    places = [os.path.expanduser('~'), *data_drives()]
    dialog.setSidebarUrls([QUrl.fromLocalFile(place) for place in places])
    if not dialog.exec_():
        return ''
    return os.path.abspath(dialog.selectedFiles()[0])


class Window(QWidget):
    """The window.

    Attributes:
        source: The Pis to back up: all of them, or one.
        location: The folder that holds the backups.
        open: Shows that folder in the file manager.
        change: Chooses another folder.
        save: Starts the backup.
        latest: The date of each Pi's newest backup.
        origin: The folders a backup can be read from, the present one first.
        browse: Adds another folder to that list until the window closes.
        pi: The list of Pis whose backup can be written.
        backup: The list of the chosen Pi's backups.
        card: The list of cards that are plugged in.
        button: Starts the writing.
        bar: The current step's progress.
        message: What is happening, or what went wrong.
        process: The running backup or card writer, or None.
    """

    def __init__(self, folder: str, config: str = store.CONFIG_FILE) -> None:
        """Build the window.

        Args:
            folder: The folder that holds all backups.
            config: The path of local_config.json, which has the Pis' addresses.
        """
        super().__init__()
        self.folder, self.config = folder, config
        self.failures: list[str] = []
        self.browsed: list[str] = []
        self.process: QProcess | None = None
        self.cards: list[write_card.Card] = []
        self.found: list[store.Backup] = []
        self.result = ''
        self.unread = ''
        self.setWindowTitle(TITLE)
        self.setMinimumWidth(WINDOW_WIDTH)
        self.pi, self.backup, self.card = QComboBox(), QComboBox(), QComboBox()
        self.pi.addItems([pi.title for pi in store.PIS])
        self.source = QComboBox()
        self.source.addItems([ALL_PIS, *(pi.title for pi in store.PIS)])
        self.save = QPushButton('Back up now')
        self.latest = QLabel()
        self.location = QLabel(folder)
        self.location.setWordWrap(True)
        self.location.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.open, self.change = QPushButton('Open'), QPushButton('Change...')
        place = QHBoxLayout()
        place.addWidget(self.location, 1)
        place.addWidget(self.open)
        place.addWidget(self.change)
        self.button = QPushButton('Erase the card and write the backup')
        self.bar = QProgressBar()
        self.message = QLabel()
        self.message.setWordWrap(True)
        save_box = QGroupBox("Save: copy the Pis' cards to this computer (no card is taken out)")
        save_form = QFormLayout(save_box)
        save_form.addRow('Raspberry Pi', self.source)
        save_form.addRow('Newest backups', self.latest)
        save_form.addRow('Backup location', place)
        save_form.addRow(self.save)
        write_box = QGroupBox('Write: put a backup onto an SD card in a USB reader')
        form = QFormLayout(write_box)
        self.origin, self.browse = QComboBox(), QPushButton('Browse...')
        origin_row = QHBoxLayout()
        origin_row.addWidget(self.origin, 1)
        origin_row.addWidget(self.browse)
        form.addRow('Read from', origin_row)
        form.addRow('Raspberry Pi', self.pi)
        form.addRow('Backup', self.backup)
        form.addRow('Card', self.card)
        layout = QVBoxLayout(self)
        form.addRow(self.button)
        layout.addWidget(save_box)
        layout.addWidget(write_box)
        layout.addWidget(self.bar)
        layout.addWidget(self.message)
        self.show_origins(folder)
        self.origin.currentIndexChanged.connect(self.show_backups)
        self.browse.clicked.connect(self.browse_origin)
        self.pi.currentIndexChanged.connect(self.show_backups)
        self.save.clicked.connect(self.start_backup)
        self.open.clicked.connect(self.open_location)
        self.change.clicked.connect(self.change_location)
        self.button.clicked.connect(self.start)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.show_cards)
        self.timer.start(CARD_POLL_MS)
        self.show_backups()
        self.show_cards()

    def show_origins(self, chosen: str) -> None:
        """List the folders a backup can be read from, leaving out drives not connected.

        Args:
            chosen: The folder to select, if it is there.
        """
        try:
            earlier = store.earlier_folders(store.load_config(self.config))
        except (OSError, ValueError):
            earlier = []
        others = [item for item in [*self.browsed, *earlier] if os.path.isdir(item)]
        folders = list(dict.fromkeys([self.folder, *others]))
        if folders != [self.origin.itemText(index) for index in range(self.origin.count())]:
            self.origin.blockSignals(True)  # the caller lists the backups once, at the end
            self.origin.clear()
            self.origin.addItems(folders)
            self.origin.blockSignals(False)
        self.origin.setCurrentIndex(folders.index(chosen) if chosen in folders else 0)

    def browse_origin(self) -> None:
        """Ask for a folder to read backups from. Where new backups go is not changed."""
        start = self.origin.currentText()
        folder = ask_folder(self, 'Folder with backups', start)
        if not folder:
            return
        if not any(store.backups(folder, pi) for pi in store.PIS):
            self.message.setText(f'{folder} holds no backups of the Pis.')
            return
        self.browsed.append(folder)
        self.show_origins(folder)
        self.show_backups()

    def show_backups(self) -> None:
        """List the chosen Pi's backups, newest first, and each Pi's newest date."""
        dates = []
        for pi in store.PIS:
            made = store.backups(self.folder, pi)
            date = str(made[0].manifest['created']).replace('T', '  ') if made else 'none'
            dates.append(f'{pi.title}: {date}')
        self.latest.setText('\n'.join(dates))
        self.found = store.backups(self.origin.currentText(), store.PIS[self.pi.currentIndex()])
        self.backup.clear()
        self.backup.addItems([backup_text(backup) for backup in self.found])
        if not self.found:
            self.backup.addItem('No backup of this Pi in that location')
        self.allow()

    def show_cards(self) -> None:
        """List the cards that are plugged in now, keeping the user's choice."""
        if self.process is not None:
            return
        origin = self.origin.currentText()
        self.show_origins(origin)  # a drive may have been connected or removed
        if self.origin.currentText() != origin:
            self.show_backups()
        try:
            cards = write_card.list_cards()
        except (write_card.CardError, OSError, ValueError) as error:
            log.error('cannot list the drives: %s', error)
            cards = []
        if cards != self.cards or not self.card.count():
            chosen = self.chosen_card()
            self.cards = cards
            self.card.clear()
            self.card.addItems([card_text(card) for card in cards] or ['Plug in a card'])
            if chosen in cards:
                self.card.setCurrentIndex(cards.index(chosen))
        self.allow()

    def chosen_card(self) -> write_card.Card | None:
        """Return the card selected in the list.

        Returns:
            The card, or None when none is plugged in.
        """
        index = self.card.currentIndex()
        return self.cards[index] if 0 <= index < len(self.cards) else None

    def allow(self) -> None:
        """Enable the buttons only when nothing runs, and writing only with a backup and a card."""
        idle = self.process is None
        self.save.setEnabled(idle)
        self.change.setEnabled(idle)
        self.button.setEnabled(idle and bool(self.found) and self.chosen_card() is not None)
        for box in (self.source, self.origin, self.browse, self.pi, self.backup, self.card):
            box.setEnabled(idle)

    def open_location(self) -> None:
        """Show the backup folder in the file manager."""
        shown = os.path.isdir(self.folder)
        if not shown or not QDesktopServices.openUrl(QUrl.fromLocalFile(self.folder)):
            self.message.setText(
                f'{self.folder} cannot be opened. It is made by the first backup, and its drive '
                'must be connected.'
            )

    def change_location(self) -> None:
        """Ask for another backup folder and store it in the settings."""
        folder = ask_folder(self, 'Folder for the backups', self.folder)
        if folder in ('', self.folder):
            return
        try:
            problem = store.folder_problem(store.load_config(self.config), folder)
            if problem is None:
                store.save_folder(self.config, folder, self.folder)
        except (OSError, ValueError) as error:
            problem = f'The settings could not be saved: {error}'
        if problem:
            self.message.setText(f'{problem} The location was not changed.')
            return
        old, self.folder = self.folder, folder
        log.info('backup folder changed from %s to %s', old, folder)
        self.location.setText(folder)
        self.show_origins(folder)
        self.show_backups()
        self.message.setText(
            f'New backups go to {folder}. The earlier ones stay in {old}, which is still '
            'offered under Read from. Backups hold passwords, so keep the folder private.'
        )

    def launch(self, program: str, arguments: list[str], text: str) -> QProcess:
        """Start a program and keep the window's buttons off until it ends.

        Args:
            program: The program.
            arguments: Its arguments.
            text: What to show until its first output.

        Returns:
            The process. The caller connects its output and its end.
        """
        self.result, self.unread, self.failures = '', '', []
        self.message.setText(text)
        self.process = QProcess(self)
        self.process.setWorkingDirectory(store.CODE_DIR)
        self.process.errorOccurred.connect(self.failed_to_start)
        self.process.start(program, arguments)
        self.allow()
        return self.process

    def start_backup(self) -> None:
        """Start backup.py for the chosen Pis."""
        if store.control_program_open():
            self.message.setText('A control program is open. Close it before a backup.')
            return
        index = self.source.currentIndex()
        keys = [store.PIS[index - 1].key] if index else []
        command = ['-m', 'pi_cards.backup', '--config', self.config, '--folder', self.folder]
        self.bar.setRange(0, 0)  # a bar that moves without a percentage
        process = self.launch(sys.executable, [*command, *keys], 'Starting the backup')
        process.setProcessChannelMode(QProcess.MergedChannels)
        process.readyReadStandardOutput.connect(self.read_backup)
        process.finished.connect(self.backup_finished)

    def lines(self) -> list[str]:
        """Take the complete lines the running program has printed since the last call.

        Returns:
            The lines.
        """
        if self.process is None:
            return []
        self.unread += bytes(self.process.readAllStandardOutput()).decode(errors='replace')
        *lines, self.unread = self.unread.split('\n')
        return lines

    def read_backup(self) -> None:
        """Show what the backup is doing."""
        for line in self.lines():
            log.info('backup: %s', line)
            text = line.split(' ', 2)[-1]  # without the date and the time
            self.message.setText(text)
            if 'FAILED' in text:
                self.failures.append(text)

    def backup_finished(self, code: int) -> None:
        """Say how the backup ended, and list the new backups.

        Args:
            code: The exit status of backup.py.
        """
        self.read_backup()
        last = self.message.text()
        self.process = None
        self.bar.setRange(0, 100)
        self.bar.setValue(0 if code else 100)
        if code:
            self.message.setText('\n'.join(self.failures) or f'The backup FAILED: {last}')
        else:
            self.message.setText('Backup done. Every copy was read back and is complete.')
            self.show_origins(self.folder)
        self.show_backups()
        self.show_cards()

    def confirm(self, pi: store.Pi, card: write_card.Card) -> bool:
        """Ask before the card is erased.

        Args:
            pi: The Pi whose backup is written.
            card: The card.

        Returns:
            True when the user agrees. The answer that is selected at first is No.
        """
        text = f'Everything on this card will be erased:\n\n{card_text(card)}\n\n'
        if card.mounts:
            text += f'It is open now as {", ".join(card.mounts)}.\n\n'
        text += f'Write the backup of {pi.title} on it?'
        answer = QMessageBox.warning(
            self, TITLE, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        return answer == QMessageBox.Yes

    def start(self) -> None:
        """Ask, then start the card writer with the administrator's rights."""
        card, pi = self.chosen_card(), store.PIS[self.pi.currentIndex()]
        if card is None or not self.found:
            return
        backup = self.found[self.backup.currentIndex()]
        need = write_card.needed_bytes(backup.manifest)
        if card.size < need:
            self.message.setText(f'This card is too small: the backup needs {need / 1e9:.0f} GB.')
            return
        if store.control_program_open():
            self.message.setText('A control program is open. Close it before writing a card.')
            return
        if not self.confirm(pi, card):
            return
        log.info('writing %s to %s', backup.path, card)
        self.bar.setValue(0)
        process = self.launch('pkexec', self.arguments(backup, card), 'Waiting for the password')
        process.readyReadStandardOutput.connect(self.read)
        process.finished.connect(self.finished)

    def arguments(self, backup: store.Backup, card: write_card.Card) -> list[str]:
        """Build the card writer's command line, as pkexec takes it.

        Args:
            backup: The backup.
            card: The card.

        Returns:
            The arguments after 'pkexec'.
        """
        command = [sys.executable, '-I', WRITER, '--backup', backup.path]
        return [
            *command,
            f'--device={card.device}',
            f'--bytes={card.size}',
            f'--serial={card.serial}',
        ]

    def read(self) -> None:
        """Show the card writer's progress."""
        for line in self.lines():
            word, _, rest = line.partition(' ')
            if word == 'PROGRESS':
                percent, _, text = rest.partition(' ')
                self.bar.setValue(int(percent))
                self.message.setText(text)
            else:
                self.result = line

    def finished(self, code: int) -> None:
        """Say how the writing ended.

        Args:
            code: The exit status of pkexec.
        """
        self.read()
        self.process = None
        log.info('ended with status %s: %s', code, self.result)
        if code == 0 and self.result == 'DONE':
            self.bar.setValue(100)
            text = 'Done. Every file on the card matches the backup. You can take the card out.'
        elif code in PASSWORD_REFUSED and not self.result:
            text = 'The password was not given. Nothing was erased.'
        elif self.result.startswith('REFUSED '):
            text = f'Nothing was erased: {self.result.partition(" ")[2]}.'
        else:
            text = f'FAILED, do not use this card: {self.result.partition(" ")[2] or code}'
        self.message.setText(text)
        self.show_cards()

    def failed_to_start(self, error: QProcess.ProcessError) -> None:
        """Say that the program could not be started.

        Args:
            error: Qt's reason. The other reasons end in finished().
        """
        if error == QProcess.FailedToStart:
            self.process = None
            self.bar.setRange(0, 100)
            self.message.setText('The program could not be started. Nothing was changed.')
            self.allow()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt's name)
        """Keep the window open while a backup or a card is being made.

        Args:
            event: Qt's close event.
        """
        if self.process is None:
            event.accept()
            return
        self.message.setText('Still working. Wait until it is done.')
        event.ignore()


def install_launcher(config: str, folder: str | None) -> str:
    """Put an icon on the desktop that starts this window with these settings.

    Args:
        config: The path of local_config.json.
        folder: A backup folder to use in place of the one in the settings, or None.

    Returns:
        The path of the launcher.
    """
    launcher = os.path.join(os.path.expanduser('~/Desktop'), LAUNCHER)
    command = f'"{sys.executable}" -m pi_cards.app --config "{config}"'
    if folder:
        command += f' --folder "{folder}"'
    lines = [
        '[Desktop Entry]',
        'Type=Application',
        'Version=1.0',
        f'Name={TITLE}',
        "Comment=Back up the Raspberry Pis' SD cards, or write a backup onto a card",
        'Icon=media-flash',
        'Terminal=false',
        f'Path={store.CODE_DIR}',
        f'Exec={command}',
        '',
    ]
    with open(launcher, 'w') as file:
        file.write('\n'.join(lines))
    os.chmod(launcher, 0o755)  # noqa: S103 (a desktop launcher must be executable)
    gio = shutil.which('gio')
    if gio:  # the desktop starts a launcher only when it is marked as trusted
        subprocess.call([gio, 'set', launcher, 'metadata::trusted', 'true'])  # noqa: S603 (fixed command)
    return launcher


def main() -> None:
    """Open the window, or install the desktop launcher."""
    parser = argparse.ArgumentParser(description="Back up the Pis' SD cards and write new ones.")
    parser.add_argument('--config', default=store.CONFIG_FILE, help='path of local_config.json')
    parser.add_argument('--folder', help=f'backup folder, in place of {store.FOLDER_KEY}')
    parser.add_argument(
        '--install-launcher', action='store_true', help='put an icon on the desktop'
    )
    arguments = parser.parse_args()
    config = os.path.abspath(os.path.expanduser(arguments.config))
    folder = store.backup_folder(store.load_config(config), arguments.folder)
    if arguments.install_launcher:
        sys.stdout.write(install_launcher(config, arguments.folder) + '\n')
        return
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    app = QApplication(sys.argv)
    window = Window(folder, config)
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
