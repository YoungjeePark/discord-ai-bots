import atexit
import logging
import os

if os.name == "nt":
    import msvcrt
else:
    import fcntl

logger = logging.getLogger(__name__)


class SingleInstanceLock:
    """File-based lock that prevents multiple instances of the same bot from running."""
    def __init__(self, lock_path: str):
        self.lock_path = lock_path
        self.handle = None

    def acquire(self) -> bool:
        os.makedirs(os.path.dirname(self.lock_path), exist_ok=True)
        self.handle = open(self.lock_path, "a+", encoding="utf-8")
        self.handle.seek(0)
        self.handle.write(" ")
        self.handle.flush()
        self.handle.seek(0)

        try:
            if os.name == "nt":
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            self.handle = None
            logger.warning(f"Could not acquire instance lock at {self.lock_path}: another instance may be running.")
            return False

        self.handle.seek(0)
        self.handle.truncate()
        self.handle.write(str(os.getpid()))
        self.handle.flush()
        atexit.register(self.release)
        return True

    def release(self):
        if not self.handle:
            return

        try:
            self.handle.seek(0)
            self.handle.truncate()
            if os.name == "nt":
                self.handle.write(" ")
                self.handle.flush()
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            self.handle.close()
            self.handle = None
