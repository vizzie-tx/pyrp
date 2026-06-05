#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ripper.py

from typing import Callable, Optional, override

from . import command
from . import config
from .types import DiscInfo, TrackInfo
from .progress import ProgressEvent
from typing import List


class RipperException(BaseException):
    pass

class AbstractRipper(command.Command):
    """ """

    def __init__(self, cfg: config.Config, info: DiscInfo | None):
        super().__init__(cfg, info)
        self._type: Optional[str] = "Ripper"

        self._tracks: List[int] = []
        self._current: Optional[int] = None
        self._progress: Optional[int] = None
        self._completed: List[int] = []

    def get_complete(self):
        return self._completed

    def get_progress(self):
        return self._progress

    def get_current(self):
        return self._current

    def remaining(self):
        return len(self._tracks)

    def _start(self):
        pass

    @override
    def output_path(self, track: Optional[int] = None) -> Optional[str]:
        return self._output_path_from_template(self._cfg.get("WavTemplate"), track)

    @override
    def run_track(
        self,
        track: TrackInfo,
        emit_progress: Optional[Callable[[ProgressEvent], None]] = None,
    ) -> command.CommandResult:
        return self.execute(
            track=track.number,
            stage="rip",
            label=track.title,
            emit_progress=emit_progress,
        )

# end ripper.py
