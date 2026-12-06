from spade.acquisition.api import FrameSource
from spade.processing.api import AnalysisError, Detector, analyze
from concurrent.futures import ThreadPoolExecutor
from .models import Preview


class Monitor:

    def __init__(self, live_source: FrameSource, recorded_source: FrameSource, detector: Detector):
        self.fresh_analysis = False
        self.executor = ThreadPoolExecutor(max_workers=1)
        self._future = None
        self._last_analysis = None
        self._discarded_analysis = False
        self._last_submitted_frame = None
        self._live_source = live_source
        self._recorded_source = recorded_source
        self._source = live_source
        self._detector = detector
        self._preview = Preview()
        self._frame_number = 0
        self._cooldown_until_frame = 0
        self.paused = False

    @property
    def connected(self) -> bool:
        return self._source.connected

    @property
    def analysis_enabled(self) -> bool:
        return self._source is self._live_source  
       
    @property
    def is_live_camera(self) -> bool:
        return self._source is self._live_source

    def connect(self) -> bool:
        return self._source.connect()

    def select_live_camera(self) -> None:
        self._select_source(self._live_source)

    def select_recorded_video(self) -> None:
        self._select_source(self._recorded_source)

    def _select_source(self, source: FrameSource) -> None:
        if source is not self._source:
            self.disconnect()
            self._source = source
        if not self.connected:
            self.connect()

    def read_preview(self) -> Preview:
        self.fresh_analysis = False

        if self.paused:
            return self._preview

        frame = self._source.read()

        if frame is None:
            self._last_analysis = None
            self._last_submitted_frame = None
            self._discarded_analysis = True
            self._preview = Preview()
            return self._preview

        self._frame_number += 1

        if not self.analysis_enabled:
            self._preview = Preview(frame)
            return self._preview

        if self._future is not None and self._future.done():
            try:
                analysis = self._future.result()

                if not self._discarded_analysis:
                    self._last_analysis = analysis
                    self.fresh_analysis = True

                    if analysis.detections:
                        confidence = max(d.confidence for d in analysis.detections)
                        #print(f"SPADE: Failure detected | Confidence: {confidence:.1%} | Inference: {analysis.inference_ms:.1f} ms")

            except AnalysisError as error:
                self._last_analysis = None
                print("SPADE: Analysis unavailable:", error)

            self._future = None

        if self._future is None:
            self._last_submitted_frame = frame
            self._discarded_analysis = False
            self._future = self.executor.submit(analyze, frame, self._detector)

        self._preview = Preview(frame, self._last_analysis)
        return self._preview

    def resume(self) -> None:
        if self.paused:
            self.paused = False
            self._cooldown_until_frame = self._frame_number + round(self._source.fps)
            print("SPADE: Video resumed.")

    def disconnect(self) -> None:
        self._source.disconnect()
        self._preview = Preview()
        self._frame_number = 0
        self._cooldown_until_frame = 0
        self.paused = False
        self._last_analysis = None
        self.fresh_analysis = False
        self._discarded_analysis = True
        self._last_submitted_frame = None
        
    def shutdown(self) -> None:
        self.disconnect()
        self.executor.shutdown(wait=True)