import logging
import threading

logger = logging.getLogger("scia.watcher")


class FileWatcher:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="rpa-result-watcher", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(5):
            try:
                from app.services.rpa_service import scan_results

                scan_results()
            except Exception:
                logger.exception("扫描 RPA 结果目录失败")
