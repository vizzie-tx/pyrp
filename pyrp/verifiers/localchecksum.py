import hashlib
import json
import os
import wave
from typing import Optional, override

from .. import config
from ..verifier import AbstractVerifier, VerificationResult
from ..types import DiscInfo, TrackInfo

class LocalChecksumVerifier(AbstractVerifier):
    """
    Local WAV integrity verifier.

    This backend proves only that a WAV file still matches a locally recorded
    checksum. It does not prove the rip matches an external database.
    """

    def __init__(self, cfg: config.Config, info: DiscInfo):
        super().__init__(cfg, info)

    @override
    def verify(self, wav_path: str, track: TrackInfo) -> VerificationResult:
        if not os.path.exists(wav_path):
            return VerificationResult("not_found", message="WAV file does not exist")
        if not self._is_cd_quality_wav(wav_path):
            return VerificationResult("unsupported", message="WAV is not CD-quality PCM")

        cached = self._read_cache(wav_path)
        checksum = self._wav_sha256(wav_path)
        if checksum is None:
            return VerificationResult("unsupported", message="WAV could not be checksummed")

        if cached is None:
            self._write_cache(wav_path, checksum)
            return VerificationResult(
                "recorded",
                message="Recorded local checksum",
                checksum=checksum,
            )

        if checksum == cached.checksum:
            return VerificationResult(
                "verified",
                message="Local checksum matched",
                checksum=checksum,
            )

        self._remove_cache(wav_path)
        return VerificationResult(
            "mismatch",
            message="Local checksum changed",
            checksum=checksum,
        )

    def _is_cd_quality_wav(self, wav_path: str) -> bool:
        try:
            with wave.open(wav_path, "rb") as wav:
                return (
                    wav.getnchannels() == 2
                    and wav.getsampwidth() == 2
                    and wav.getframerate() == 44100
                )
        except (EOFError, wave.Error, OSError):
            return False

    def _wav_sha256(self, wav_path: str) -> Optional[str]:
        digest = hashlib.sha256()
        try:
            with wave.open(wav_path, "rb") as wav:
                while True:
                    frames = wav.readframes(65536)
                    if not frames:
                        break
                    digest.update(frames)
        except (EOFError, wave.Error, OSError):
            return None
        return digest.hexdigest()

    def _cache_path(self, wav_path: str) -> str:
        return f"{wav_path}.pyrp-verify.json"

    def _read_cache(self, wav_path: str) -> Optional[VerificationResult]:
        try:
            with open(self._cache_path(wav_path), "r") as cache_file:
                cached = json.load(cache_file)
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return None

        if cached.get("algorithm") != "wav-pcm-sha256":
            return None

        checksum = cached.get("checksum")
        if not checksum:
            return None

        return VerificationResult(
            status="verified",
            message=cached.get("message", ""),
            checksum=checksum,
        )

    def _write_cache(self, wav_path: str, checksum: str) -> None:
        try:
            stat = os.stat(wav_path)
            payload = {
                "algorithm": "wav-pcm-sha256",
                "wav_path": wav_path,
                "size": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "status": "verified",
                "message": "Local checksum recorded",
                "checksum": checksum,
            }
            with open(self._cache_path(wav_path), "w") as cache_file:
                json.dump(payload, cache_file, indent=2, sort_keys=True)
        except OSError:
            return

    def _remove_cache(self, wav_path: str) -> None:
        try:
            os.remove(self._cache_path(wav_path))
        except FileNotFoundError:
            return
        except OSError:
            return
