import threading

from PySide6.QtCore import QThread, Signal


class TaskWorker(QThread):
    progress = Signal(int, str)
    completed = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self._function = function
        self.cancel_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()

    def run(self):
        try:
            result = self._function(
                self.cancel_event,
                lambda count, message: self.progress.emit(count, message),
            )
            self.completed.emit(result)
        except InterruptedError:
            self.cancelled.emit()
        except Exception as error:
            self.failed.emit(str(error))
