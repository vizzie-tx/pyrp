#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# cdparanoia.py

from .. import command
from .. import ripper
from .. import config

import os
import re
from typing import Any, Optional, Tuple

_ARGLIST = [
    ("Device", "CD-ROM Device", ["-d", "{}"]),
    ("DriveOffset", "CD drive read offset", ["-O", "{}"]),
    (None, None, ["-e", "-E", "-w"]),
    ("Track", None, "{}"),
    ("WavTemplate", None, "{}"),
]


class CdparanoiaRipper(ripper.AbstractRipper):
    def __init__(self, cfg: config.Config, info: Any):
        super().__init__(cfg, info)
        self._command: Optional[str] = "cdparanoia"
        self._arglist: Optional[command.CmdArgs] = _ARGLIST
        self._last_progress: Optional[Tuple[int, str]] = None
        self._last_progress_percent: Optional[Tuple[int, float]] = None
        self._rip_start_sector: Optional[int] = None
        self._rip_end_sector: Optional[int] = None
        self._initial_output_stat: Optional[Tuple[int, int]] = None

    def before_execute(self, track: Optional[int] = None) -> None:
        self._last_progress = None
        self._last_progress_percent = None
        self._rip_start_sector = None
        self._rip_end_sector = None
        self._initial_output_stat = None
        output_path = self.output_path(track)
        if output_path and os.path.exists(output_path):
            stat = os.stat(output_path)
            self._initial_output_stat = (stat.st_size, stat.st_mtime_ns)

    def update_progress(self, track: int, line: str) -> Optional[str]:
        if re.search(r"\b(error|warning|failed|unable)\b", line, re.IGNORECASE):
            return f"cdparanoia: {line}"

        from_match = re.search(r"\bfrom sector\s+(-?\d+)\b", line, re.IGNORECASE)
        if from_match:
            self._rip_start_sector = int(from_match.group(1))

        to_match = re.search(r"\bto sector\s+(-?\d+)\b", line, re.IGNORECASE)
        if to_match:
            self._rip_end_sector = int(to_match.group(1))

        match = re.search(r"(\d+(?:\.\d+)?)%", line)
        progress = (track, match.group(1)) if match else None
        if progress is None:
            progress = self._file_progress(track)
        progress = self._monotonic_progress(progress)
        if progress and progress != self._last_progress:
            self._last_progress = progress
            return f"Rip progress (track {track}): {progress[1]}%"
        return None

    def _file_progress(self, track: int) -> Optional[Tuple[int, str]]:
        if self._rip_start_sector is None or self._rip_end_sector is None:
            return None

        output_path = self.output_path(track)
        if not output_path or not os.path.exists(output_path):
            return None

        stat = os.stat(output_path)
        if self._initial_output_stat is not None:
            initial_size, initial_mtime_ns = self._initial_output_stat
            if stat.st_size == initial_size and stat.st_mtime_ns == initial_mtime_ns:
                return None

        sectors = abs(self._rip_end_sector - self._rip_start_sector) + 1
        expected_audio_bytes = sectors * 2352
        if expected_audio_bytes <= 0:
            return None

        current_audio_bytes = max(0, stat.st_size - 44)
        percent = (current_audio_bytes / expected_audio_bytes) * 100
        percent = max(0.0, min(99.9, percent))
        return (track, f"{percent:.1f}")

    def _monotonic_progress(
        self,
        progress: Optional[Tuple[int, str]],
    ) -> Optional[Tuple[int, str]]:
        if progress is None:
            return None

        track, percent_text = progress
        try:
            percent = float(percent_text)
        except ValueError:
            return progress

        if percent >= 100.0:
            percent = 99.9
            percent_text = "99.9"

        if self._last_progress_percent is not None:
            last_track, last_percent = self._last_progress_percent
            if track == last_track and percent < last_percent:
                return None

        self._last_progress_percent = (track, percent)
        return (track, percent_text)

    def process_output_line(self, track: int, line: str) -> Optional[str]:
        return self.update_progress(track, line)

    def rip(self, tracks):
        # In a real implementation, this would loop through tracks and run the command
        for track in tracks:
            print(f"Running: {' '.join(self.get_cmd(track))}")
