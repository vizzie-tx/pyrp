from ..tagger import AbstractTagger
from .. import command
from .. import config
from ..types import DiscInfo
from typing import Optional

_ARGLIST: command.CmdArgs = [
    ("Artist", "Artist", ["-a", "%a"]),
    ("Album", "Album", ["-A", "%d"]),
    ("Year", "Year", ["-y", "%y"]),
    ("Genre", "Genre", ["-g", "%G"]),
    ("Title", "Title", ["-t", "%t"]),
    ("Track", "Track", ["-T", "%n/%N"]),
    (None, None, ["--TPOS", "%D/%M"]),
    ("Compilation", "Compilation", ["--TXXX", "TCMP:1"]),
    ("EncTemplate", None, "{}"),
]

class Id3v2Tagger(AbstractTagger):
    def __init__(self, cfg: config.Config, info: DiscInfo | None):
        super().__init__(cfg, info)
        self._command: Optional[str] = "id3v2"
        self._arglist: Optional[command.CmdArgs] = _ARGLIST
        self._extensions: list[str] = ["mp3"]
