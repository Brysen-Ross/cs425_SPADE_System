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
        if self._thread is None or not self._thread.is_alive():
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