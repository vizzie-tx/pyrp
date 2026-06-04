from queue import Queue
from typing import Callable, Optional
from . import config
from . import command
from . import infoFactory
from . import ripperFactory
from . import encoderFactory
from . import taggerFactory
from .phase import EncodePhase, RipPhase, TagPhase
from .progress import (
    ConsoleProgressRenderer,
    ProgressEvent,
    ProgressRenderer,
    ProgressTracker,
    drain_events,
)


class Pipeline:
    def __init__(self, cfg: config.Config, renderer: Optional[ProgressRenderer] = None):
        self.cfg = cfg
        self.progress_events: Queue[ProgressEvent] = Queue()
        self.progress_tracker = ProgressTracker()
        self.progress_renderer = renderer or ConsoleProgressRenderer()

    def _emit_progress(self, event: ProgressEvent) -> None:
        self.progress_events.put(event)
        drain_events(self.progress_events, self.progress_tracker, self.progress_renderer)

    def _finish_progress(self) -> None:
        if self.progress_tracker.snapshot().running:
            self._emit_progress(ProgressEvent("pipeline_finished"))

    def _skip_task(self, stage: str, track: int, label: str, message: str) -> None:
        self._emit_progress(
            ProgressEvent(
                "task_skipped",
                stage=stage,
                track=track,
                label=label,
                message=message,
            )
        )

    def _execute(
        self,
        cmd: list[str],
        output_handler: Optional[Callable[[int, str], Optional[str]]] = None,
        track: int = 0,
        stage: Optional[str] = None,
        label: str = "",
    ) -> bool:
        class LiteralCommand(command.Command):
            def __init__(self, cfg: config.Config, literal_cmd: list[str]):
                super().__init__(cfg, None)
                self._literal_cmd = literal_cmd

            def get_cmd(self, track: Optional[int] = None):
                return self._literal_cmd

        return LiteralCommand(self.cfg, cmd).execute(
            track=track,
            stage=stage,
            label=label,
            emit_progress=self._emit_progress,
            output_handler=output_handler,
        ).success

    def run(self):
        print("Starting Pipeline...")

        # 1. Info Stage
        print("Stage: Info")
        info_mod = infoFactory.infoFactory(self.cfg)
        if not info_mod:
            print("Error: No Info module found.")
            return

        disc_info = info_mod.get_info()
        print(f"Disc Info: {disc_info.artist} - {disc_info.album}")
        self._emit_progress(
            ProgressEvent(
                "pipeline_started",
                artist=disc_info.artist,
                album=disc_info.album,
                total_tracks=len(disc_info.tracks),
            )
        )

        # 2. Rip Stage
        print("Stage: Rip")
        ripper_mod = ripperFactory.ripperFactory(self.cfg, disc_info)
        if not ripper_mod:
            print("Error: No Ripper module found.")
            self._finish_progress()
            return

        # 3. Encoder Stage
        print("Stage: Encoder")
        # We might want to pick the encoder once for the whole disc
        encoder_mod = encoderFactory.encoderFactory(self.cfg, disc_info)
        if not encoder_mod:
            print("Error: No Encoder module found.")
            self._finish_progress()
            return
        print(f"Using Encoder: {encoder_mod.__class__.__name__} (.{encoder_mod._extension})")

        # 4. Tagger Stage
        print("Stage: Tagger")
        try:
            tagger_mod = taggerFactory.taggerFactory(self.cfg, disc_info, encoder_mod._extension)
        except ValueError as e:
            print(f"Error: {e}")
            self._finish_progress()
            return
        if not tagger_mod:
            print(f"Error: No compatible Tagger found for .{encoder_mod._extension} files.")
            self._finish_progress()
            return
        else:
            print(f"Using Tagger: {tagger_mod.__class__.__name__}")

        try:
            phases = [
                RipPhase(self.cfg, disc_info, ripper_mod, self._emit_progress),
                EncodePhase(encoder_mod),
                TagPhase(tagger_mod),
            ]
        except ValueError as e:
            print(f"Error: {e}")
            self._finish_progress()
            return

        # Process Tracks
        for track in disc_info.tracks:
            print(f"\nProcessing Track {track.number}: {track.title}")
            for index, phase in enumerate(phases):
                assessment = phase.assess(track)
                if not assessment.should_run:
                    self._skip_task(phase.stage, track.number, track.title, assessment.reason)
                    continue

                result = phase.run(track, emit_progress=self._emit_progress)
                if not result.success:
                    if phase.stage == "tag":
                        print(f"Warning: Tagging failed for track {track.number}")
                    else:
                        print(f"Abort: {phase.stage.capitalize()} failed for track {track.number}")
                        for downstream in phases[index + 1 :]:
                            self._skip_task(
                                downstream.stage,
                                track.number,
                                track.title,
                                f"{phase.stage} failed",
                            )
                        break

                validation = phase.validate(track)
                if not validation.accepted:
                    print(
                        f"Abort: {phase.stage.capitalize()} validation failed for "
                        f"track {track.number}: {validation.reason}"
                    )
                    for downstream in phases[index + 1 :]:
                        self._skip_task(
                            downstream.stage,
                            track.number,
                            track.title,
                            f"{phase.stage} validation failed",
                        )
                    break

        self._finish_progress()
