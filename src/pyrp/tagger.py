#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# tagger.py

from typing import Callable, List, Optional, override
from . import command
from . import config
from .progress import ProgressEvent
from .types import DiscInfo, TrackInfo


class AbstractTagger(command.Command):
    def __init__(self, cfg: config.Config, info: DiscInfo | None):
        super().__init__(cfg, info)
        self._type: Optional[str] = "Tagger"
        self._extension: str = ""
        self._extensions: List[str] = []

    def get_extension(self) -> str:
        return self._extension

    def set_extension(self, extension: str) -> None:
        self._extension = extension

    def is_compatible(self, extension: str) -> bool:
        return extension.lower() in [e.lower() for e in self._extensions]

    @override
    def run_track(
        self,
        track: TrackInfo,
        emit_progress: Optional[Callable[[ProgressEvent], None]] = None,
    ) -> command.CommandResult:
        return self.execute(
            track=track.number,
            stage="tag",
            label=track.title,
            emit_progress=emit_progress,
        )
