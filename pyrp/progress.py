from __future__ import annotations

import sys
from dataclasses import dataclass, field
from queue import Empty, Queue
from threading import Lock
from time import monotonic
from typing import Collection, Dict, Iterable, Optional, TextIO, Tuple, override


TaskId = Tuple[str, int, Optional[str]]


def task_id(stage: str, track: int, variant: Optional[str] = None) -> TaskId:
    return (stage, track, variant)


@dataclass(frozen=True)
class ProgressEvent:
    event_type: str
    stage: Optional[str] = None
    track: Optional[int] = None
    variant: Optional[str] = None
    label: str = ""
    percent: Optional[float] = None
    message: str = ""
    diagnostics: Tuple[str, ...] = field(default_factory=tuple)
    artist: str = ""
    album: str = ""
    total_tracks: int = 0


@dataclass(frozen=True)
class TaskSnapshot:
    stage: str
    track: int
    variant: Optional[str]
    label: str
    status: str
    percent: Optional[float]
    message: str
    diagnostics: Tuple[str, ...]
    started_at: Optional[float]
    finished_at: Optional[float]


@dataclass(frozen=True)
class ProgressSnapshot:
    artist: str
    album: str
    total_tracks: int
    running: bool
    tasks: Dict[TaskId, TaskSnapshot]


@dataclass
class _TaskState:
    stage: str
    track: int
    variant: Optional[str]
    label: str = ""
    status: str = "pending"
    percent: Optional[float] = None
    message: str = ""
    diagnostics: Tuple[str, ...] = field(default_factory=tuple)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None

    def snapshot(self) -> TaskSnapshot:
        return TaskSnapshot(
            stage=self.stage,
            track=self.track,
            variant=self.variant,
            label=self.label,
            status=self.status,
            percent=self.percent,
            message=self.message,
            diagnostics=self.diagnostics,
            started_at=self.started_at,
            finished_at=self.finished_at,
        )


class ProgressTracker:
    def __init__(self) -> None:
        self._lock: Lock = Lock()
        self._artist: str = ""
        self._album: str = ""
        self._total_tracks: int = 0
        self._running: bool = False
        self._tasks: Dict[TaskId, _TaskState] = {}

    def apply(self, event: ProgressEvent) -> ProgressSnapshot:
        with self._lock:
            now = monotonic()
            if event.event_type == "pipeline_started":
                self._artist = event.artist
                self._album = event.album
                self._total_tracks = event.total_tracks
                self._running = True
            elif event.event_type == "pipeline_finished":
                self._running = False
            elif event.stage is not None and event.track is not None:
                state = self._get_task(event)
                if event.label:
                    state.label = event.label
                if event.event_type == "task_started":
                    state.status = "running"
                    state.started_at = state.started_at or now
                    state.finished_at = None
                    state.message = event.message
                    state.percent = event.percent
                elif event.event_type == "task_progress":
                    state.status = "running"
                    state.message = event.message or state.message
                    state.percent = event.percent if event.percent is not None else state.percent
                elif event.event_type == "task_succeeded":
                    state.status = "succeeded"
                    state.percent = 100.0
                    state.finished_at = now
                    state.message = event.message
                elif event.event_type == "task_failed":
                    state.status = "failed"
                    state.finished_at = now
                    state.message = event.message
                    state.diagnostics = event.diagnostics
                elif event.event_type == "task_skipped":
                    state.status = "skipped"
                    state.finished_at = now
                    state.message = event.message
            return self.snapshot()

    def snapshot(self) -> ProgressSnapshot:
        return ProgressSnapshot(
            artist=self._artist,
            album=self._album,
            total_tracks=self._total_tracks,
            running=self._running,
            tasks={key: state.snapshot() for key, state in self._tasks.items()},
        )

    def _get_task(self, event: ProgressEvent) -> _TaskState:
        assert event.stage is not None
        assert event.track is not None
        key = task_id(event.stage, event.track, event.variant)
        if key not in self._tasks:
            self._tasks[key] = _TaskState(
                stage=event.stage,
                track=event.track,
                variant=event.variant,
                label=event.label,
            )
        return self._tasks[key]


class ProgressRenderer:
    def start(self, snapshot: ProgressSnapshot) -> None:  # pyright: ignore[reportUnusedParameter]
        pass

    def update(self, snapshot: ProgressSnapshot, event: ProgressEvent) -> None:  # pyright: ignore[reportUnusedParameter]
        pass

    def finish(self, snapshot: ProgressSnapshot) -> None:  # pyright: ignore[reportUnusedParameter]
        pass


class ConsoleProgressRenderer(ProgressRenderer):
    _STAGES: Collection[str] = ("rip", "encode", "tag")

    def __init__(self, stream: TextIO = sys.stdout) -> None:
        self._stream: TextIO = stream
        self._interactive: bool = stream.isatty()
        self._line_active: bool = False

    @override
    def start(self, snapshot: ProgressSnapshot) -> None:
        print(f"Album: {snapshot.artist} - {snapshot.album}", file=self._stream)

    @override
    def update(self, snapshot: ProgressSnapshot, event: ProgressEvent) -> None:
        if event.track is None:
            return
        line = self._format_track(snapshot, event.track)
        if not self._interactive:
            print(line, file=self._stream)
            return

        self._write_interactive(line)
        if self._event_finishes_task(event):
            _ = self._stream.write("\n")
            self._stream.flush()
            self._line_active = False

    @override
    def finish(self, snapshot: ProgressSnapshot) -> None:
        if self._interactive and self._line_active:
            _ = self._stream.write("\n")
            self._line_active = False
        print("\nPipeline Finished.", file=self._stream)

    def _write_interactive(self, line: str) -> None:
        _ = self._stream.write(f"\r\x1b[K{line}")
        self._stream.flush()
        self._line_active = True

    def _event_finishes_task(self, event: ProgressEvent) -> bool:
        return event.event_type in ("task_succeeded", "task_failed", "task_skipped")

    def _format_track(self, snapshot: ProgressSnapshot, track: int) -> str:
        parts = [f"Track {track:02d}"]
        stage: str
        for stage in self._STAGES:
            task = snapshot.tasks.get(task_id(stage, track))
            if stage == "rip":
                verify_task = snapshot.tasks.get(task_id("rip", track, "verify"))
                parts.append(f"{stage}: {self._format_rip_status(task, verify_task)}")
            else:
                parts.append(f"{stage}: {self._format_status(task)}")
        return "  ".join(parts)

    def _format_rip_status(
        self,
        task: Optional[TaskSnapshot],
        verify_task: Optional[TaskSnapshot],
    ) -> str:
        if verify_task is not None and verify_task.status == "running":
            return "verifying"
        if task is not None and task.status == "skipped" and task.message == "verified WAV exists":
            return "reused"
        if verify_task is not None and verify_task.status == "succeeded":
            return "verified"
        if verify_task is not None and verify_task.status == "failed":
            base = self._format_status(task)
            return f"{base}, verify failed"
        if verify_task is not None and verify_task.status == "skipped":
            base = self._format_status(task)
            return f"{base}, verify skipped"
        return self._format_status(task)

    def _format_status(self, task: Optional[TaskSnapshot]) -> str:
        if task is None:
            return "pending"
        if task.status == "running" and task.percent is not None:
            return f"{task.percent:g}%"
        if task.status == "succeeded":
            return "done"
        if task.status == "skipped":
            return "skipped"
        if task.status == "failed":
            return "failed"
        return task.status


def drain_events(
    events: Queue[ProgressEvent],
    tracker: ProgressTracker,
    renderer: ProgressRenderer,
) -> ProgressSnapshot:
    snapshot = tracker.snapshot()
    while True:
        try:
            event = events.get_nowait()
        except Empty:
            return snapshot

        snapshot = tracker.apply(event)
        if event.event_type == "pipeline_started":
            renderer.start(snapshot)
        elif event.event_type == "pipeline_finished":
            renderer.finish(snapshot)
        else:
            renderer.update(snapshot, event)


def task_events(events: Iterable[ProgressEvent]) -> list[ProgressEvent]:
    return [event for event in events if event.stage is not None and event.track is not None]
