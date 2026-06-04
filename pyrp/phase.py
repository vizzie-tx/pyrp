import os
from dataclasses import dataclass
from typing import Any, Callable, Optional

from . import command
from . import config
from . import verifierFactory
from .progress import ProgressEvent
from .verifier import VerificationResult


@dataclass(frozen=True)
class PhaseAssessment:
    should_run: bool = True
    reason: str = ""


@dataclass(frozen=True)
class PhaseValidation:
    accepted: bool = True
    reason: str = ""


class TrackPhase:
    stage: str = ""

    def assess(self, track: Any) -> PhaseAssessment:
        return PhaseAssessment()

    def run(
        self,
        track: Any,
        emit_progress: Optional[Callable[[ProgressEvent], None]] = None,
    ) -> command.CommandResult:
        raise NotImplementedError("Subclasses must implement run")

    def validate(self, track: Any) -> PhaseValidation:
        return PhaseValidation()


class BackendPhase(TrackPhase):
    def __init__(self, stage: str, backend: Any):
        self.stage = stage
        self.backend = backend

    def run(
        self,
        track: Any,
        emit_progress: Optional[Callable[[ProgressEvent], None]] = None,
    ) -> command.CommandResult:
        return self.backend.run_track(track, emit_progress=emit_progress)


class EncodePhase(BackendPhase):
    def __init__(self, backend: Any):
        super().__init__("encode", backend)


class TagPhase(BackendPhase):
    def __init__(self, backend: Any):
        super().__init__("tag", backend)


class RipPhase(BackendPhase):
    def __init__(
        self,
        cfg: config.Config,
        disc_info: Any,
        backend: Any,
        emit_progress: Callable[[ProgressEvent], None],
    ):
        super().__init__("rip", backend)
        self._cfg = cfg
        self._emit_progress = emit_progress
        self._verify_rips = self._config_enabled("VerifyRips")
        self._reuse_verified_wavs = self._config_enabled("ReuseVerifiedWavs")
        self._require_verified_rips = self._config_enabled("RequireVerifiedRips")
        self._verifier = None
        self._reused_verified_tracks: set[int] = set()

        if self._verify_rips:
            self._verifier = verifierFactory.verifierFactory(cfg, disc_info)

    def _config_enabled(self, key: str) -> bool:
        return str(self._cfg.get(key)).lower() in ("1", "true", "yes", "on")

    def assess(self, track: Any) -> PhaseAssessment:
        wav_path = self.output_path(track)
        if (
            not self._verify_rips
            or not self._reuse_verified_wavs
            or self._verifier is None
            or not wav_path
            or not os.path.exists(wav_path)
        ):
            return PhaseAssessment()

        result = self._verify_wav(wav_path, track)
        if result.verified():
            self._reused_verified_tracks.add(track.number)
            return PhaseAssessment(False, "verified WAV exists")

        return PhaseAssessment(True, result.message or result.status)

    def validate(self, track: Any) -> PhaseValidation:
        if not self._verify_rips or self._verifier is None:
            return PhaseValidation()
        if track.number in self._reused_verified_tracks:
            return PhaseValidation()

        wav_path = self.output_path(track)
        result = self._verify_wav(wav_path, track)
        if result.acceptable():
            return PhaseValidation()

        return PhaseValidation(
            accepted=not self._require_verified_rips,
            reason=result.message or result.status,
        )

    def output_path(self, track: Any) -> Optional[str]:
        return self.backend.output_path(track.number)

    def _verify_wav(self, wav_path: str, track: Any) -> VerificationResult:
        self._emit_progress(
            ProgressEvent(
                "task_started",
                stage="rip",
                variant="verify",
                track=track.number,
                label=track.title,
            )
        )
        try:
            result = self._verifier.verify(wav_path, track)
        except Exception as e:
            result = VerificationResult("error", message=str(e))

        if result.acceptable():
            message = result.status
            if result.confidence is not None:
                message = f"verified confidence {result.confidence}"
            self._emit_progress(
                ProgressEvent(
                    "task_succeeded",
                    stage="rip",
                    variant="verify",
                    track=track.number,
                    label=track.title,
                    message=message,
                )
            )
        elif result.status in ("unsupported", "not_found"):
            if result.message:
                print(f"Verification skipped for track {track.number}: {result.message}")
            self._emit_progress(
                ProgressEvent(
                    "task_skipped",
                    stage="rip",
                    variant="verify",
                    track=track.number,
                    label=track.title,
                    message=result.message or result.status,
                )
            )
        else:
            if result.message:
                print(f"Verification failed for track {track.number}: {result.message}")
            self._emit_progress(
                ProgressEvent(
                    "task_failed",
                    stage="rip",
                    variant="verify",
                    track=track.number,
                    label=track.title,
                    message=result.message or result.status,
                )
            )
        return result
