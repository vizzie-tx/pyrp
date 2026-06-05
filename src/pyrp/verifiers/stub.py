from typing import override

from .. import config
from ..verifier import AbstractVerifier, VerificationResult
from ..types import DiscInfo, TrackInfo

class StubVerifier(AbstractVerifier):
    def __init__(self, cfg: config.Config, info: DiscInfo):
        super().__init__(cfg, info)

    @override
    def verify(self, wav_path: str, track: TrackInfo) -> VerificationResult:
        number = getattr(track, "number", track)
        key = f"Verifier.Stub.Track{number}.Status"
        status = str(self._cfg.get(key)) if key in self._cfg else "unsupported"
        message_key = f"Verifier.Stub.Track{number}.Message"
        message = str(self._cfg.get(message_key)) if message_key in self._cfg else status
        confidence_key = f"Verifier.Stub.Track{number}.Confidence"
        confidence = int(self._cfg.get(confidence_key)) if confidence_key in self._cfg else None
        return VerificationResult(status=status, confidence=confidence, message=message)
