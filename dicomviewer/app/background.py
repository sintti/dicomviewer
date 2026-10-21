"""Run slow work off the UI thread while the window keeps painting.

Reading and decoding a large file can take seconds, and on the UI thread that
froze the window until the operating system offered to end the program.
:func:`run_in_background` runs the work on a worker thread and waits for it
in a local event loop, so callers keep a plain synchronous call.

The local loop processes paint, timer and other system events but not user
input, which Qt holds until the loop ends: a click or a shortcut during the
wait cannot start a second operation in the middle of the first. A busy
dialog appears if the wait outlasts a short delay.
"""

from PySide6.QtCore import QEventLoop, QThread, Qt
from PySide6.QtWidgets import QProgressDialog

#: How long the work may run before the busy dialog appears, in milliseconds.
#: Most files open well within it, and a dialog that flashes is worse than none.
BUSY_DIALOG_DELAY_MS = 400


class _Worker(QThread):
    def __init__(self, work):
        super().__init__()
        self._work = work
        self.result = None
        self.error: BaseException | None = None

    def run(self):
        try:
            self.result = self._work()
        except BaseException as e:      # re-raised on the calling thread
            self.error = e


def run_in_background(parent, label: str, work):
    """Return ``work()``, run on a worker thread; re-raise what it raises.

    *work* must not touch a widget: it runs off the UI thread.
    """
    worker = _Worker(work)
    loop = QEventLoop()
    worker.finished.connect(loop.quit)

    busy = QProgressDialog(label, None, 0, 0, parent)
    busy.setWindowTitle("Please wait")
    busy.setWindowModality(Qt.WindowModality.WindowModal)
    busy.setMinimumDuration(BUSY_DIALOG_DELAY_MS)
    busy.setValue(0)            # starts the timer that shows it after the delay

    worker.start()
    try:
        if not worker.isFinished():
            loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        worker.wait()
    finally:
        busy.reset()            # also stops the timer that would show it
        busy.hide()
        busy.deleteLater()

    if worker.error is not None:
        raise worker.error
    return worker.result
