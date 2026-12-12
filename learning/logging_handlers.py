import logging
import os
import time
from pathlib import Path

class TenDayFileHandler(logging.FileHandler):
    """Clear the current error log every ten days, on the next write."""
    max_age_seconds = 10 * 24 * 60 * 60

    def __init__(self, filename, *args, **kwargs):
        super().__init__(filename, *args, **kwargs)
        os.chmod(self.baseFilename, 0o600)
        self.period_file = Path(f"{self.baseFilename}.started")
        self._ensure_period()

    def _ensure_period(self):
        if not self.period_file.exists():
            self.period_file.write_text(str(time.time()), encoding="utf-8")
        os.chmod(self.period_file, 0o600)

    def emit(self, record):
        try:
            self._ensure_period()
            started = float(self.period_file.read_text(encoding="utf-8").strip())
            if time.time() - started >= self.max_age_seconds:
                self.acquire()
                try:
                    self.close()
                    if os.path.exists(self.baseFilename):
                        os.remove(self.baseFilename)
                    self.period_file.write_text(str(time.time()), encoding="utf-8")
                    self.stream = self._open()
                finally:
                    self.release()
            elif not os.path.exists(self.baseFilename):
                # A scheduled cleanup command may remove the path while this
                # handler still owns an open descriptor to the deleted file.
                self.acquire()
                try:
                    self.close()
                    self.stream = self._open()
                finally:
                    self.release()
        except OSError:
            self.handleError(record)
        super().emit(record)
