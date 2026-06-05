import os
from dataclasses import dataclass
from typing import Callable, Optional, override

from pyrp.encoder import AbstractEncoder
from pyrp.ripper import AbstractRipper
from pyrp.tagger import AbstractTagger

from . import command
from . import config
from . import verifierFactory
from .progress import ProgressEvent
from .types import DiscInfo, TrackInfo
from .verifier import AbstractVerifier, VerificationResult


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

    def assess(self, track: TrackInfo) -> PhaseAssessment:  # pyright: ignore[reportUnusedParameter]
        return PhaseAssessment()

    def run(
        self,
        track: TrackInfo,  # pyright: ignore[reportUnusedParameter]
        emit_progress: Optional[Callable[[ProgressEvent], None]] = None,  # pyright: ignore[reportUnusedParameter]
    ) -> command.CommandResult:
        raise NotImplementedError("Subclasses must implement run")

    def validate(self, track: TrackInfo) -> PhaseValidation:  # pyright: ignore[reportUnusedParameter]
        return PhaseValidation()


class BackendPhase(TrackPhase):
    def __init__(self, stage: str, backend: command.Command):
        self.stage: str = stage
        self.backend: command.Command = backend

    @override
    def run(
        self,
        track: TrackInfo,
        emit_progress: Optional[Callable[[ProgressEvent], None]] = None,
    ) -> command.CommandResult:
        return self.backend.run_track(track, emit_progress=emit_progress)


class EncodePhase(BackendPhase):
    def __init__(self, backend: AbstractEncoder):
        super().__init__("encode", backend)


class TagPhase(BackendPhase):
    def __init__(self, backend: AbstractTagger):
        super().__init__("tag", backend)


class RipPhase(BackendPhase):
    def __init__(
        self,
        cfg: config.Config,
        disc_info: DiscInfo,
        backend: AbstractRipper,
        emit_progress: Callable[[ProgressEvent], None],
    ):
        super().__init__("rip", backend)
        self._cfg: config.Config = cfg
        self._emit_progress: Callable[[ProgressEvent], None] = emit_progress
        self._verify_rips: bool = self._config_enabled("VerifyRips")
        self._reuse_verified_wavs: bool = self._config_enabled("ReuseVerifiedWavs")
        self._require_verified_rips: bool = self._config_enabled("RequireVerifiedRips")
        self._verifier: AbstractVerifier | None = None
        self._reused_verified_tracks: set[int] = set()

        if self._verify_rips:
            self._verifier = verifierFactory.verifierFactory(cfg, disc_info)

    def _config_enabled(self, key: str) -> bool:
        return str(self._cfg.get(key)).lower() in ("1", "true", "yes", "on")

    @override
    def assess(self, track: TrackInfo) -> PhaseAssessment:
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

    @override
    def validate(self, track: TrackInfo) -> PhaseValidation:
        if not self._verify_rips or self._verifier is None:
            return PhaseValidation()
        if track.number in self._reused_verified_tracks:
            return PhaseValidation()

        wav_path: str = self.output_path(track) or ""
        result = self._verify_wav(wav_path, track)
        if result.acceptable():
            return PhaseValidation()

        return PhaseValidation(
            accepted=not self._require_verified_rips,
            reason=result.message or result.status,
        )

    def output_path(self, track: TrackInfo) -> Optional[str]:
        return self.backend.output_path(track.number)

    def _verify_wav(self, wav_path: str, track: TrackInfo) -> VerificationResult:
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
            if self._verifier:
                result = self._verifier.verify(wav_path, track)
            else:
                result = VerificationResult("unsupported", message="No verifier found")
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
