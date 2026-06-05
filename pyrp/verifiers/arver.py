import os
import re
import shlex
import subprocess
from typing import Any, Iterable, Optional, override

from .. import command
from .. import config
from ..verifier import AbstractVerifier, VerificationResult
from ..types import DiscInfo, TrackInfo

class ARverVerifier(AbstractVerifier):
    def __init__(self, cfg: config.Config, info: DiscInfo):
        super().__init__(cfg, info)

    @override
    def verify(self, wav_path: str, track: TrackInfo) -> VerificationResult:
        if not os.path.exists(wav_path):
            return VerificationResult("not_found", message="WAV file does not exist")

        wav_paths = self._wav_paths(wav_path)
        missing = [path for path in wav_paths if not os.path.exists(path)]
        if missing:
            return VerificationResult(
                "unsupported",
                message=(
                    "ARver requires the complete disc WAV set; missing "
                    f"{len(missing)} of {len(wav_paths)} tracks"
                ),
            )

        cmd = self._command(wav_paths)
        try:
            completed = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                check=False,
            )
        except FileNotFoundError:
            return VerificationResult(
                "error",
                message=f"command not found: {cmd[0]} (configured command: {' '.join(cmd)})",
            )
        except OSError as e:
            return VerificationResult("error", message=f"{e} (configured command: {' '.join(cmd)})")

        lines = tuple(line.strip() for line in completed.stdout.splitlines() if line.strip())
        parsed = parse_arver_output(lines, self._track_number(track))
        if parsed.status != "error":
            return parsed
        if completed.returncode != 0:
            message = parsed.message or _diagnostic_message(cmd, completed.returncode, lines)
            return VerificationResult("error", message=message)
        return parsed

    def _command(self, wav_paths: list[str]) -> list[str]:
        command = self._get_config("Command") or "arver"
        args = shlex.split(str(self._get_config("Args") or ""))
        return [str(command), *args, *wav_paths]

    def _wav_paths(self, fallback_wav_path: str) -> list[str]:
        tracks = getattr(self._info, "tracks", None)
        if not tracks:
            return [fallback_wav_path]

        renderer = command.Command(self._cfg, self._info)
        return [
            renderer._output_path_from_template(self._cfg.get("WavTemplate"), track.number)
            for track in tracks
        ]

    def _get_config(self, key: str) -> Optional[str]:
        for name in (f"Verifier.ARver.{key}", f"Verifier.{key}", key):
            if name in self._cfg:
                value = str(self._cfg.get(name))
                if value:
                    return value
        return None

    def _track_number(self, track: Any) -> Optional[int]:
        if hasattr(track, "number"):
            return int(getattr(track, "number"))
        try:
            return int(track)
        except (TypeError, ValueError):
            return None


def parse_arver_output(lines: Iterable[str], track_number: Optional[int] = None) -> VerificationResult:
    text = "\n".join(lines)
    if not text:
        return VerificationResult("error", message="ARver produced no output")

    relevant = _relevant_text(tuple(lines), track_number)
    lowered = relevant.lower()
    confidence = _parse_confidence(relevant)

    unsupported_patterns = (
        r"\bn/?a\b",
        r"\bnot available\b",
        r"\bunavailable\b",
        r"\bunsupported\b",
        r"\bno accuraterip\b",
        r"\bnot (?:present|found) in (?:the )?(?:accuraterip )?database\b",
        r"\bnot in (?:the )?(?:accuraterip )?database\b",
        r"\bno (?:database )?entry\b",
    )
    if any(re.search(pattern, lowered) for pattern in unsupported_patterns):
        return VerificationResult("unsupported", confidence=confidence, message=_message(relevant))

    mismatch_patterns = (
        r"\bmismatch\b",
        r"\bfailed\b",
        r"\bfail\b",
        r"\bnot accurate\b",
        r"\bnot verified\b",
        r"\bdoes not match\b",
        r"\bdid not match\b",
        r"\bchecksum.*(?:differs|different)\b",
        r"\bno match\b",
    )
    if any(re.search(pattern, lowered) for pattern in mismatch_patterns):
        return VerificationResult("mismatch", confidence=confidence, message=_message(relevant))

    verified_patterns = (
        r"\baccurately ripped\b",
        r"\bverified\b",
        r"\bmatch(?:ed|es)?\b",
        r"\bok\b",
        r"\bconfidence\b",
    )
    if any(re.search(pattern, lowered) for pattern in verified_patterns):
        return VerificationResult("verified", confidence=confidence, message=_message(relevant))

    return VerificationResult("error", message=f"unrecognized ARver output: {_message(relevant)}")


def _relevant_text(lines: tuple[str, ...], track_number: Optional[int]) -> str:
    if track_number is None:
        return "\n".join(lines)

    patterns = (
        re.compile(rf"\btrack\s*0*{track_number}\b", re.IGNORECASE),
        re.compile(rf"^\s*0*{track_number}\s*[:|.-]", re.IGNORECASE),
    )
    matches = [line for line in lines if any(pattern.search(line) for pattern in patterns)]
    if matches:
        return "\n".join(matches)
    return "\n".join(lines)


def _parse_confidence(text: str) -> Optional[int]:
    patterns = (
        r"\bconfidence\s*(?:=|:)?\s*(\d+)\b",
        r"\bconf(?:idence)?\s*(?:=|:)?\s*(\d+)\b",
        r"\[\s*(\d+)\s*\]",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def _message(text: str) -> str:
    return " | ".join(line.strip() for line in text.splitlines() if line.strip())


def _diagnostic_message(cmd: list[str], returncode: int, lines: tuple[str, ...]) -> str:
    output = " | ".join(lines[-10:])
    message = f"ARver command failed with return code {returncode}: {' '.join(cmd)}"
    if output:
        message = f"{message} | {output}"
    return message
