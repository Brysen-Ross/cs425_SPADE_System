from pathlib import Path
from urllib.request import Request, urlopen
from threading import Thread, Event, Lock
import cv2
import numpy as np

from .api import FrameSource
from .models import Frame


class HttpSnapshotSource(FrameSource):
    def __init__(self, url: str):
        self.url = url
        self._fps = 30.0
        self._latest_frame = None
        self._thread = None
        self._stop = Event()
        self._lock = Lock()

    @property
    def connected(self) -> bool:
        with self._lock:
            return self._latest_frame is not None

    @property
    def fps(self) -> float:
        return self._fps

    def connect(self) -> bool:
        if self._thread is None or not self._thread.is_allow():
            self._stop = Event()
            self._thread = Thread(target=self.capture_frames, args=(self._stop,),daemon=True)
            self._thread.start()
        return self.connected

    def capture_frames(self, stop):
        while not stop.is_set():
            frame = None

            try:
                request = Request(self.url, headers={"Cache-Control": "no-cache"})
                with urlopen(request, timeout=2) as response:
                    data = np.frombuffer(response.read(), dtype=np.uint8)

                image = cv2.imdecode(data, cv2.IMREAD_COLOR)

                if image is not None:
                    frame = Frame(image)

            except (OSError, ValueError, cv2.error):
                pass

            with self._lock:
                if not stop.is_set():
                    self._latest_frame = frame

            stop.wait(0.01 if frame is not None else 0.5)

    def read(self):
        with self._lock:
            return self._latest_frame

    def disconnect(self) -> None:
        self._stop.set() 
        with self._lock:
             self._latest_frame = None
        self._thread = None


class VideoFileSource(FrameSource):
    def __init__(self, path: Path):
        self.path = Path(path)
        self._fps = 30.0
        self._capture = None

    @property
    def connected(self) -> bool:
        return self._capture is not None and self._capture.isOpened()

    @property
    def fps(self) -> float:
        return self._fps

    def connect(self) -> bool:
        if self.connected:
            return True
        self.disconnect()
        self._capture = cv2.VideoCapture(str(self.path))
        if not self.connected:
            self.disconnect()
            return False
        fps = self._capture.get(cv2.CAP_PROP_FPS)
        self._fps = fps if 0 < fps <= 240 else 30.0
        return True

    def read(self):
        if not self.connected:
            return None
        success, image = self._capture.read()
        if not success:
            self.disconnect()
            if not self.connect():
                return None
            success, image = self._capture.read()
        if not success:
            self.disconnect()
            return None
        return Frame(image)

    def disconnect(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None