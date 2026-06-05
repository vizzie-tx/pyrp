import re

from ..tagger import AbstractTagger
from .. import command
from .. import config
from ..types import DiscInfo
from typing import Optional, Tuple, override

_ARGLIST: command.CmdArgs = [
    ("EncTemplate", None, "{}"),
    ("Artist", "Artist", ["--artist", "%a"]),
    ("Album", "Album", ["--album", "%d"]),
    ("Year", "Year", ["--year", "%y"]),
    ("Genre", "Genre", ["--genre", "%g"]),
    ("Title", "Title", ["--title", "%t"]),
    ("Track", "Track", ["--tracknum", "%n/%N"]),
    (None, None, ["--disk", "%D/%M"]),
    ("Artwork", "Artwork", ["--artwork", "{}"]),
    ("Compilation", "Compilation", ["--compilation", "true"]),
    (None, None, ["--overWrite"]),
]

class AtomicParsleyTagger(AbstractTagger):
    def __init__(self, cfg: config.Config, info: DiscInfo | None):
        super().__init__(cfg, info)
        self._command: Optional[str] = "AtomicParsley"
        self._arglist: Optional[command.CmdArgs] = _ARGLIST
        self._extensions: list[str] = ["m4a", "mp4", "m4b"]
        self._last_progress: Optional[Tuple[int, str]] = None

    def update_progress(self, track: int, line: str) -> Optional[str]:
        if re.search(r"\b(error|warning|failed|unable)\b", line, re.IGNORECASE):
            return f"AtomicParsley: {line}"

        match = re.search(r"(\d+(?:\.\d+)?)\s*%", line)
        progress = (track, match.group(1)) if match else None
        if progress and progress != self._last_progress:
            self._last_progress = progress
            return f"Tag progress (track {track}): {progress[1]}%"
        return None

    @override
    def process_output_line(self, track: int, line: str) -> Optional[str]:
        return self.update_progress(track, line)
