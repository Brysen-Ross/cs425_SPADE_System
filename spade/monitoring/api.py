from spade.acquisition.api import FrameSource
from spade.processing.api import AnalysisError, Detector, analyze
from concurrent.futures import ThreadPoolExecutor
from .models import Preview


class Monitor:

    def __init__(self, live_source: FrameSource, detector: Detector):
        self.fresh_analysis = False
        self.executor = ThreadPoolExecutor(max_workers=1)
        self._future = None
        self._last_analysis = None
        self._discarded_analysis = False
        self._last_submitted_frame = None
        self._source = live_source
        self._detector = detector
        self._preview = Preview()

    @property
    def connected(self) -> bool:
        return self._source.connected

    def connect(self) -> bool:
        return self._source.connect()

    def read_preview(self) -> Preview:
        self.fresh_analysis = False
        frame = self._source.read()

        if frame is None:
            self._last_analysis = None
            self._last_submitted_frame = None
            self._discarded_analysis = True
            self._preview = Preview()
            return self._preview

        if self._future is not None and self._future.done():
            try:
                analysis = self._future.result()
                if not self._discarded_analysis:
                    self._last_analysis = analysis
                    self.fresh_analysis = True
            except AnalysisError as error:
                self._last_analysis = None
                print("SPADE: Analysis unvailable:", error)
            self._future = None

        if self._future is None and frame is not self._last_submitted_frame:
            self._last_submitted_frame = frame
            self._discarded_analysis = False
            self._future = self.executor.submit(analyze, frame, self._detector)

        self._preview = Preview(frame, self._last_analysis)
        return self._preview

    def disconnect(self) -> None:
        self._source.disconnect()
        self._preview = Preview()
        self._last_analysis = None
        self.fresh_analysis = False
        self._discarded_analysis = True
        self._last_submitted_frame = None
        
    def shutdown(self) -> None:
        self.disconnect()
        self.executor.shutdown(wait=True)