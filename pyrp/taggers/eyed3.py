from ..tagger import AbstractTagger
from .. import command
from .. import config
from typing import Any, Optional


_ARGLIST = [
    ("Artist", "Artist", ["--artist", "%a"]),
    ("Album", "Album", ["--album", "%d"]),
    ("Year", "Year", ["--release-year", "%y"]),
    ("Genre", "Genre", ["--genre", "%g"]),
    ("Title", "Title", ["--title", "%t"]),
    ("Track", "Track", ["--track", "%n"]),
    ("Tracks", "Tracks", ["--track-total", "%N"]),
    (None, None, ["--disc-num", "%D"]),
    (None, None, ["--disc-total", "%M"]),
    ("Artwork", "Artwork", ["--add-image", "{}:FRONT_COVER"]),
    ("Compilation", "Compilation", ["--text-frame", "TCMP:1"]),
    ("EncTemplate", None, "{}"),
]


class EyeD3Tagger(AbstractTagger):
    def __init__(self, cfg: config.Config, info: Any):
        super().__init__(cfg, info)
        self._command: Optional[str] = "eyeD3"
        self._arglist: Optional[command.CmdArgs] = _ARGLIST
        self._extensions = ["mp3"]
