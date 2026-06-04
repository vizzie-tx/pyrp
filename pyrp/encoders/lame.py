# lame.py

from ..encoder import AbstractEncoder
from .. import command
from .. import config
from ..types import DiscInfo
from typing import Optional

_ARGLIST: command.CmdArgs = [
    ("KBitrate", "Bitrate (kbps)", ["-b", "{}"]),
    ("HighQuality", "HighQuality", "-h"),
    ("VBR", "VBR", ["-V", "()"]),
    ("WavTemplate", None, "{}"),
    ("EncTemplate", None, "{}"),
]


class LameEncoder(AbstractEncoder):
    def __init__(self, cfg: config.Config, info: DiscInfo | None):
        super().__init__(cfg, info)
        self._command: Optional[str] = "lame"
        self._arglist: Optional[command.CmdArgs] = _ARGLIST
        self._extension: str = "mp3"
