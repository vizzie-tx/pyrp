#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ripper.py

import threading
from typing import Any, Callable, Optional

from . import command
from . import config
from .progress import ProgressEvent
from typing import List


class RipperException(BaseException):
    def __init__(self):
        pass


class AbstractRipper(command.Command):
    """ """

    def __init__(self, cfg: config.Config, info: Any):
        super().__init__(cfg, info)
        self._type: Optional[str] = "Ripper"

        self._tracks: List[int] = []
        self._current: Optional[int] = None
        self._progress: Optional[int] = None
        self._completed: List[int] = []

    def get_complete(self):
        return self._completed

    def set_complete(self, complete: list):
        self._completed = complete

    def get_progress(self):
        return self._progress

    def get_current(self):
        return self._current

    def remaining(self):
        return len(self._tracks)

    def _start(self):
        pass

    def output_path(self, track: Optional[int] = None) -> Optional[str]:
        return self._output_path_from_template(self._cfg.get("WavTemplate"), track)

    def run_track(
        self,
        track,
        emit_progress: Optional[Callable[[ProgressEvent], None]] = None,
    ) -> command.CommandResult:
        return self.execute(
            track=track.number,
            stage="rip",
            label=track.title,
            emit_progress=emit_progress,
        )

    def rip(self, tracks):
        pass


# end ripper.py
