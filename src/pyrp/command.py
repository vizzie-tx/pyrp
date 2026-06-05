#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# command.py
import os
import pprint
import re
import subprocess
import unicodedata
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from time import monotonic
from typing import Optional, TextIO, cast

from . import config
from .progress import ProgressEvent
from .types import DiscInfo, TrackInfo

type CommandArgTemplates = str | Sequence[str]
type CommandArg = tuple[Optional[str], Optional[str], CommandArgTemplates]

# Type for a list of possible command line arguments.
type CmdArgs = Sequence[CommandArg]

type MetadataValue = str | int | bool | None
type TrackMetadata = Mapping[str, MetadataValue]
type DiscMetadata = Mapping[str, MetadataValue | Sequence[TrackMetadata]]


@dataclass(frozen=True)
class CommandResult:
    success: bool
    returncode: Optional[int] = None
    diagnostics: tuple[str, ...] = ()
    message: str = ""


class Command:
    """
    A class for building command lines.

    Attributes:
    type = the type of program being run
    cfg = config object for the application
    info = info object for the disc being processed
    cmd = the name of the command to run
    args = a list of command line arguments that can be passed
    track = the current track number

    Methods:
    get_cmd : list(string)
    return a list of arguments for execve() to execute the command
    """

    def __init__(self, cfg: config.Config, info: DiscInfo | DiscMetadata | None) -> None:
        self._type: Optional[str] = None
        self._cfg: config.Config = cfg
        self._info: DiscInfo | DiscMetadata | None = info
        self._command: Optional[str] = None
        self._arglist: Optional[CmdArgs] = None

    def before_execute(self, _track: Optional[int] = None) -> None:
        pass

    def after_execute(
        self,
        _track: Optional[int],
        result: CommandResult,
    ) -> CommandResult:
        return result

    def process_output_line(self, _track: int, _line: str) -> Optional[str]:
        return None

    def output_path(self, _track: Optional[int] = None) -> Optional[str]:
        return None

    def _prepare_output_dir(self, track: Optional[int]) -> None:
        output_path = self.output_path(track)
        if not output_path:
            return

        target_dir = os.path.dirname(output_path)
        if target_dir and not os.path.exists(target_dir):
            print(f"Creating directory: {target_dir}")
            os.makedirs(target_dir, exist_ok=True)

    def run_track(
        self,
        track: TrackInfo,  # pyright: ignore[reportUnusedParameter]
        emit_progress: Optional[Callable[[ProgressEvent], None]] = None,  # pyright: ignore[reportUnusedParameter]
    ) -> CommandResult:
        ...
    
    def execute(
        self,
        track: Optional[int] = None,
        stage: Optional[str] = None,
        label: str = "",
        emit_progress: Optional[Callable[[ProgressEvent], None]] = None,
        output_handler: Optional[Callable[[int, str], Optional[str]]] = None,
    ) -> CommandResult:
        cmd = list(self.get_cmd(track))
        if not cmd or not cmd[0]:
            result = CommandResult(False, message="empty command")
            return self.after_execute(track, result)

        self.before_execute(track)
        self._prepare_output_dir(track)

        if stage is not None and track and emit_progress is not None:
            emit_progress(ProgressEvent("task_started", stage=stage, track=track, label=label))

        verbose = str(self._cfg.get("VerboseCommands")).lower() in ("1", "true", "yes", "on")
        try:
            tail_lines = max(1, int(self._cfg.get("DiagnosticTailLines")))
        except (TypeError, ValueError):
            tail_lines = 40
        try:
            progress_interval = max(0.0, float(self._cfg.get("ProgressUpdateInterval")))
        except (TypeError, ValueError):
            progress_interval = 0.5
        diagnostics: deque[str] = deque(maxlen=tail_lines)
        handler = output_handler or self.process_output_line
        last_progress_at: Optional[float] = None
        last_progress_percent: Optional[float] = None

        def process_line(line: str) -> None:
            nonlocal last_progress_at, last_progress_percent
            line = line.strip()
            if not line:
                return
            diagnostics.append(line)
            if handler is not None:
                handler_track = track or 0
                message = handler(handler_track, line)
                if message:
                    percent_match = re.search(r"(\d+(?:\.\d+)?)%", message)
                    percent = float(percent_match.group(1)) if percent_match else None
                    if stage is not None and track and emit_progress is not None:
                        now = monotonic()
                        if percent is not None:
                            if (
                                last_progress_at is not None
                                and percent != 100.0
                                and percent != last_progress_percent
                                and now - last_progress_at < progress_interval
                            ):
                                return
                            if percent == last_progress_percent:
                                return
                            last_progress_at = now
                            last_progress_percent = percent
                        emit_progress(
                            ProgressEvent(
                                "task_progress",
                                stage=stage,
                                track=track,
                                percent=percent,
                                message=message,
                            )
                        )
                    elif not verbose:
                        print(message)

        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
            )
            assert process.stdout is not None
            pending = ""
            stdout = cast(TextIO, process.stdout)
            with stdout:
                while True:
                    char = stdout.read(1)
                    if char == "":
                        break
                    if verbose:
                        print(char, end="", flush=True)
                    if char in ("\n", "\r"):
                        process_line(pending)
                        pending = ""
                    else:
                        pending += char
            process_line(pending)
            returncode = process.wait()
            if verbose and pending:
                print()
            if returncode != 0:
                message = f"return code {returncode}"
                print(f"Error: Command failed with {message}")
                if diagnostics and not verbose:
                    print("Recent command diagnostics:")
                    for line in diagnostics:
                        print(f"  {line}")
                if stage is not None and track and emit_progress is not None:
                    emit_progress(
                        ProgressEvent(
                            "task_failed",
                            stage=stage,
                            track=track,
                            message=message,
                            diagnostics=tuple(diagnostics),
                        )
                    )
                result = CommandResult(False, returncode, tuple(diagnostics), message)
                return self.after_execute(track, result)
            if stage is not None and track and emit_progress is not None:
                emit_progress(ProgressEvent("task_succeeded", stage=stage, track=track))
            result = CommandResult(True, returncode, tuple(diagnostics))
            return self.after_execute(track, result)
        except FileNotFoundError:
            message = f"command not found: {cmd[0]}"
            print(f"Error: Command not found: {cmd[0]}")
            if stage is not None and track and emit_progress is not None:
                emit_progress(
                    ProgressEvent(
                        "task_failed",
                        stage=stage,
                        track=track,
                        message=message,
                    )
                )
            result = CommandResult(False, message=message)
            return self.after_execute(track, result)

    def sanitize_filename(self, filename: str) -> str:
        """
        Normalize metadata for portable, shell-friendly filename components.
        """
        if not filename:
            return filename

        punctuation = str.maketrans({
            "\u2018": "'",
            "\u2019": "'",
            "\u201a": "'",
            "\u201b": "'",
            "\u201c": '"',
            "\u201d": '"',
            "\u201e": '"',
            "\u201f": '"',
            "\u2010": "-",
            "\u2011": "-",
            "\u2012": "-",
            "\u2013": "-",
            "\u2014": "-",
            "\u2015": "-",
            "\u2026": "...",
        })
        filename = filename.translate(punctuation)
        filename = unicodedata.normalize("NFKD", filename)
        filename = filename.encode("ascii", "ignore").decode("ascii")

        # Illegal characters: < > : " / \ | ? *
        illegal = '<>:"/\\|?*'
        for char in illegal:
            filename = filename.replace(char, "-")

        # Remove controls and collapse all whitespace to regular single spaces.
        filename = "".join(char for char in filename if char.isprintable())
        filename = " ".join(filename.split())

        # Also remove trailing dots or spaces which are problematic on Windows
        filename = filename.strip(". ")

        return filename

    def _metadata_value(self, name: str, default: MetadataValue = "") -> MetadataValue:
        info = self._info
        if isinstance(info, Mapping):
            value = cast(Mapping[str, object], info).get(name, default)
            if isinstance(value, (str, int, bool)) or value is None:
                return value
            return default

        value = getattr(info, name, default)
        if isinstance(value, (str, int, bool)) or value is None:
            return value
        return default

    def _metadata_text(self, name: str) -> str:
        value = self._metadata_value(name)
        return "" if value is None else str(value)

    def _info_tracks(self) -> Sequence[TrackInfo | TrackMetadata]:
        info = self._info
        if isinstance(info, Mapping):
            tracks = cast(Mapping[str, object], info).get("tracks")
        else:
            tracks = getattr(info, "tracks", None)

        if isinstance(tracks, Sequence) and not isinstance(tracks, (str, bytes)):
            return cast(Sequence[TrackInfo | TrackMetadata], tracks)
        return ()

    def _track_value(
        self,
        track: Optional[int],
        name: str,
        default: MetadataValue = "",
    ) -> MetadataValue:
        if track is None:
            return default

        tracks = self._info_tracks()
        if not 0 < track <= len(tracks):
            return default

        track_info = tracks[track - 1]
        if isinstance(track_info, Mapping):
            value = cast(Mapping[str, object], track_info).get(name, default)
        else:
            value = getattr(track_info, name, default)

        if isinstance(value, (str, int, bool)) or value is None:
            return value
        return default

    def _track_text(self, track: Optional[int], name: str) -> str:
        value = self._track_value(track, name)
        return "" if value is None else str(value)

    def _config_bool(self, name: str) -> bool:
        return str(self._cfg.get(name)).lower() in ("1", "true", "yes", "on")

    def _render_arg_templates(
        self,
        templates: CommandArgTemplates,
        value: object,
        track: Optional[int],
        sanitize: bool = False,
    ) -> list[str]:
        if isinstance(templates, str):
            return [self._substitute_templates(templates.format(value), track, sanitize)]

        rendered: list[str] = []
        for template in cast(Sequence[object], templates):
            if not isinstance(template, str):
                raise TypeError(f"command argument template must be a string: {template!r}")
            rendered.append(self._substitute_templates(template.format(value), track, sanitize))
        return rendered

    def _render_literal_templates(
        self,
        templates: CommandArgTemplates,
        track: Optional[int],
    ) -> list[str]:
        if isinstance(templates, str):
            return [self._substitute_templates(templates, track)]

        rendered: list[str] = []
        for template in cast(Sequence[object], templates):
            if not isinstance(template, str):
                raise TypeError(f"command argument template must be a string: {template!r}")
            rendered.append(self._substitute_templates(template, track))
        return rendered

    def _substitute_templates(
        self,
        val: object,
        track: Optional[int],
        sanitize: bool = False,
    ) -> str:
        if not isinstance(val, str):
            return str(val)

        artist = self._metadata_text("artist")
        track_artist = self._track_text(track, "artist")
        album = self._metadata_text("album")
        year = self._metadata_text("year")
        genre = self._metadata_text("genre")
        genre_id = self._metadata_text("genre_id")
        title = self._track_text(track, "title")
        disc_number = self._metadata_text("disc_number")
        total_discs = self._metadata_text("total_discs")

        if track is not None:
            if self._config_bool("PadTrackNumbers"):
                track_num = f"{track:02d}"
            else:
                track_num = str(track)
        else:
            track_num = ""

        total_tracks = ""
        get_extension = getattr(self, "get_extension", None)
        extension = get_extension() if callable(get_extension) else ""
        tracks = self._info_tracks()
        if tracks:
            total_tracks = str(len(tracks))

        if sanitize:
            artist = self.sanitize_filename(artist)
            track_artist = self.sanitize_filename(track_artist)
            album = self.sanitize_filename(album)
            genre = self.sanitize_filename(genre)
            title = self.sanitize_filename(title)

        subst = {
            "%A": artist,
            "%a": track_artist,
            "%d": album,
            "%y": year,
            "%g": genre,
            "%G": genre_id,
            "%t": title,
            "%n": track_num,
            "%N": total_tracks,
            "%D": disc_number,
            "%M": total_discs,
            "%x": extension,
        }

        result = val
        for placeholder, replacement in subst.items():
            result = result.replace(placeholder, str(replacement))

        return result

    def _output_path_from_template(self, template: object, track: Optional[int]) -> str:
        path = self._substitute_templates(str(template), track, sanitize=True)
        path = os.path.expanduser(os.path.expandvars(path))
        if os.path.isabs(path):
            return path

        base = str(self._cfg.get("OutputBaseDirectory"))
        base = os.path.expanduser(os.path.expandvars(base))
        return os.path.join(base, path)

    def get_cmd(self, track: Optional[int] = None) -> Sequence[str]:
        """
        Build the command line for the represented program
        Args:
        track: The current track being operated on, if applicable
        """
        cmd: list[str] = [self._command] if self._command else []

        # Fill out the arguments to the command
        # Unnamed arguments are copied directly
        # For named arguments, a value is searched in:
        #     instance variables
        #     the config, prefixed with the type (dot separated)
        #     the config without a type
        # If the name is associated with a value, substitution is done
        # and the args added to the command line, else it is skipped
        if self._arglist is not None:
            for arg in self._arglist:
                name, _desc, seq = arg
                val: object = None
                if name is not None:
                    myvars: Mapping[str, object] = vars(self)
                    configvars: config.Config = self._cfg

                    # Try implementation specific first: Encoder.Lame.Bitrate
                    impl_name = self.__class__.__name__.replace(str(self._type), "")
                    impl_qualname: str = f"{self._type}.{impl_name}.{name}"

                    # Then try general type: Encoder.Bitrate
                    qualname: str = f"{self._type}.{name}"

                    if name == "Track":
                        val = track
                    elif name == "Tracks":
                        val = len(self._info_tracks())
                    elif name == "Title" and track is not None:
                        val = self._track_value(track, "title")
                    elif name == "Compilation":
                        val = "true" if self._metadata_value("compilation", False) else None
                    elif name in myvars:
                        val = myvars.get(name)
                    elif impl_qualname in configvars:
                        val = configvars.get(impl_qualname)
                    elif qualname in configvars:
                        val = configvars.get(qualname)
                    elif name in configvars:
                        val = configvars.get(name)
                    elif self._metadata_value(name.lower(), None) is not None:
                        val = self._metadata_value(name.lower(), None)
                    else:
                        val = None

                    if isinstance(val, str) and val == "":
                        val = None

                    if val is not None:
                        sanitize = name in ("WavTemplate", "EncTemplate")
                        if sanitize:
                            rendered = self._output_path_from_template(val, track)
                            cmd.extend(self._render_arg_templates(seq, rendered, track))
                        else:
                            cmd.extend(self._render_arg_templates(seq, val, track, sanitize))
                else:
                    cmd.extend(self._render_literal_templates(seq, track))

        return cmd


# When run as a program, do a sanity check
if __name__ == "__main__":
    args: CmdArgs = [
        ("AOT", "Audio Object Type", ["-t", "{}"]),
        ("Bitrate", "Target Bitrate (bps)", ["-r", "{}"]),
        ("Afterbvrner", "Use Afterburner (0/1)", ["-a", "{}"]),
        ("BitradeMode", "Bit Rate Mode", ["-v", "{}"]),
        ("WavTemplate", None, "{}"),
        ("EncTemplate", None, "{}"),
    ]
    exe: str = "run-fdk"
    type: str = "Encoder"
    cfg: config.Config = config.Config("~/.perprc")

    cfg.dump()

    class DemoCommand(Command):
        def __init__(self, cfg: config.Config) -> None:
            super().__init__(cfg, None)
            self._type: Optional[str] = "Encoder"
            self._command: Optional[str] = exe
            self._arglist: Optional[CmdArgs] = args

    c = DemoCommand(cfg)

    pprint.pp(c.get_cmd(2))
