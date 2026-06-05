# fdkaac.py

import re

from ..encoder import AbstractEncoder
from .. import command
from .. import config
from ..types import DiscInfo
from typing import Optional, Tuple, override

_ARGLIST: command.CmdArgs = [
    ("Bitrate", "Bitrate", ["-b", "{}"]),
    ("Bandwidth", "Bandwidth", ["-w", "{}"]),
    ("Profile", "Profile", ["-p", "{}"]),
    ("BitrateMode", "BitrateMode", ["-m", "{}"]),
    ("Afterburner", "Afterburner", ["-a", "{}"]),
    ("EncTemplate", None, ["-o", "{}"]),
    ("WavTemplate", None, "{}"),
]


class FdkEncoder(AbstractEncoder):
    def __init__(self, cfg: config.Config, info: DiscInfo | None):
        super().__init__(cfg, info)
        self._command: Optional[str] = "fdkaac"
        self._arglist: Optional[command.CmdArgs] = _ARGLIST
        self._extension: str = "m4a"
        self._last_progress: Optional[Tuple[int, str]] = None

    def update_progress(self, track: int, line: str) -> Optional[str]:
        if re.search(r"\b(error|warning|failed|unable)\b", line, re.IGNORECASE):
            return f"fdkaac: {line}"

        match = re.search(r"(\d+(?:\.\d+)?)\s*%", line)
        progress = (track, match.group(1)) if match else None
        if progress and progress != self._last_progress:
            self._last_progress = progress
            return f"Encode progress (track {track}): {progress[1]}%"
        return None

    @override
    def process_output_line(self, track: int, line: str) -> Optional[str]:
        return self.update_progress(track, line)
