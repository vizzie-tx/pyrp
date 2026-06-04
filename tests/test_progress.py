import io
import sys
import threading
import unittest
from contextlib import redirect_stdout

from pyrp.command import Command
from pyrp.config import Config
from pyrp.pipeline import Pipeline
from pyrp.progress import (
    ConsoleProgressRenderer,
    ProgressEvent,
    ProgressRenderer,
    ProgressTracker,
    drain_events,
    task_id,
)
from queue import Queue


class RecordingRenderer(ProgressRenderer):
    def __init__(self):
        self.started = []
        self.updated = []
        self.finished = []

    def start(self, snapshot):
        self.started.append(snapshot)

    def update(self, snapshot, event):
        self.updated.append((snapshot, event))

    def finish(self, snapshot):
        self.finished.append(snapshot)


class FakeStream(io.StringIO):
    def __init__(self, tty=False):
        super().__init__()
        self.tty = tty
        self.flushes = 0

    def isatty(self):
        return self.tty

    def flush(self):
        self.flushes += 1
        super().flush()


class LiteralCommand(Command):
    def __init__(self, cfg, literal_cmd):
        super().__init__(cfg, None)
        self._literal_cmd = literal_cmd

    def get_cmd(self, track=None):
        return self._literal_cmd


class ProgressTrackerTests(unittest.TestCase):
    def test_tracker_updates_task_lifecycle(self):
        tracker = ProgressTracker()

        tracker.apply(ProgressEvent("pipeline_started", artist="Artist", album="Album", total_tracks=2))
        tracker.apply(ProgressEvent("task_started", stage="rip", track=1, label="Track"))
        tracker.apply(ProgressEvent("task_progress", stage="rip", track=1, percent=25.0, message="25%"))
        snapshot = tracker.apply(ProgressEvent("task_succeeded", stage="rip", track=1))

        task = snapshot.tasks[task_id("rip", 1)]
        self.assertEqual(snapshot.artist, "Artist")
        self.assertTrue(snapshot.running)
        self.assertEqual(task.status, "succeeded")
        self.assertEqual(task.percent, 100.0)
        self.assertEqual(task.label, "Track")

    def test_failed_task_records_diagnostics_and_skip_records_reason(self):
        tracker = ProgressTracker()

        tracker.apply(
            ProgressEvent(
                "task_failed",
                stage="rip",
                track=7,
                message="return code 1",
                diagnostics=("read error",),
            )
        )
        snapshot = tracker.apply(
            ProgressEvent("task_skipped", stage="encode", track=7, message="rip failed")
        )

        self.assertEqual(snapshot.tasks[task_id("rip", 7)].diagnostics, ("read error",))
        self.assertEqual(snapshot.tasks[task_id("encode", 7)].status, "skipped")
        self.assertEqual(snapshot.tasks[task_id("encode", 7)].message, "rip failed")

    def test_event_queue_handles_concurrent_producers(self):
        events = Queue()
        tracker = ProgressTracker()
        renderer = RecordingRenderer()

        def produce(track):
            events.put(ProgressEvent("task_started", stage="encode", track=track))
            events.put(ProgressEvent("task_succeeded", stage="encode", track=track))

        threads = [threading.Thread(target=produce, args=(track,)) for track in range(1, 5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        snapshot = drain_events(events, tracker, renderer)

        self.assertEqual(len(snapshot.tasks), 4)
        self.assertTrue(all(task.status == "succeeded" for task in snapshot.tasks.values()))

    def test_console_renderer_formats_track_snapshot(self):
        tracker = ProgressTracker()
        tracker.apply(ProgressEvent("task_succeeded", stage="rip", track=2))
        tracker.apply(ProgressEvent("task_progress", stage="encode", track=2, percent=42.0))
        snapshot = tracker.apply(
            ProgressEvent("task_skipped", stage="tag", track=2, message="encode failed")
        )

        self.assertEqual(
            ConsoleProgressRenderer()._format_track(snapshot, 2),
            "Track 02  rip: done  encode: 42%  tag: skipped",
        )

    def test_console_renderer_uses_newlines_for_non_tty(self):
        stream = FakeStream(tty=False)
        renderer = ConsoleProgressRenderer(stream=stream)
        tracker = ProgressTracker()
        snapshot = tracker.apply(ProgressEvent("task_started", stage="rip", track=1))

        renderer.update(snapshot, ProgressEvent("task_started", stage="rip", track=1))

        self.assertEqual(stream.getvalue(), "Track 01  rip: running  encode: pending  tag: pending\n")

    def test_console_renderer_rewrites_tty_line_until_task_finishes(self):
        stream = FakeStream(tty=True)
        renderer = ConsoleProgressRenderer(stream=stream)
        tracker = ProgressTracker()
        event = ProgressEvent("task_progress", stage="rip", track=1, percent=25.0)
        snapshot = tracker.apply(event)

        renderer.update(snapshot, event)

        self.assertEqual(stream.getvalue(), "\r\x1b[KTrack 01  rip: 25%  encode: pending  tag: pending")
        self.assertEqual(stream.flushes, 1)

        done_event = ProgressEvent("task_succeeded", stage="rip", track=1)
        snapshot = tracker.apply(done_event)
        renderer.update(snapshot, done_event)

        self.assertTrue(stream.getvalue().endswith("Track 01  rip: done  encode: pending  tag: pending\n"))


class CommandProgressTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config("/tmp/nonexistent-pyrprc")
        self.renderer = RecordingRenderer()
        self.pipeline = Pipeline(self.cfg, renderer=self.renderer)

    def test_execute_emits_renderer_snapshots(self):
        with redirect_stdout(io.StringIO()):
            result = LiteralCommand(self.cfg, [sys.executable, "-c", "print('50%')"]).execute(
                output_handler=lambda track, line: f"progress {line}",
                track=3,
                stage="rip",
                label="Track",
                emit_progress=self.pipeline._emit_progress,
            )

        snapshot = self.pipeline.progress_tracker.snapshot()

        self.assertTrue(result.success)
        self.assertEqual(snapshot.tasks[task_id("rip", 3)].status, "succeeded")
        self.assertEqual(snapshot.tasks[task_id("rip", 3)].percent, 100.0)
        self.assertGreaterEqual(len(self.renderer.updated), 3)
        self.assertEqual(self.renderer.updated[0][1].event_type, "task_started")
        self.assertEqual(self.renderer.updated[1][1].event_type, "task_progress")
        self.assertEqual(self.renderer.updated[-1][1].event_type, "task_succeeded")

    def test_execute_rate_limits_progress_updates_but_keeps_final_percent(self):
        self.cfg.set("ProgressUpdateInterval", "60")

        with redirect_stdout(io.StringIO()):
            result = LiteralCommand(
                self.cfg,
                [sys.executable, "-c", "print('10%'); print('20%'); print('100%')"],
            ).execute(
                output_handler=lambda track, line: f"progress {line}",
                track=3,
                stage="rip",
                label="Track",
                emit_progress=self.pipeline._emit_progress,
            )

        progress_events = [
            event
            for _, event in self.renderer.updated
            if event.event_type == "task_progress"
        ]

        self.assertTrue(result.success)
        self.assertEqual([event.percent for event in progress_events], [10.0, 100.0])

    def test_execute_emits_parsed_progress_when_verbose(self):
        self.cfg.set("VerboseCommands", "true")

        with redirect_stdout(io.StringIO()):
            result = LiteralCommand(self.cfg, [sys.executable, "-c", "print('35%')"]).execute(
                output_handler=lambda track, line: f"progress {line}",
                track=3,
                stage="rip",
                label="Track",
                emit_progress=self.pipeline._emit_progress,
            )

        progress_events = [
            event
            for _, event in self.renderer.updated
            if event.event_type == "task_progress"
        ]

        self.assertTrue(result.success)
        self.assertEqual([event.percent for event in progress_events], [35.0])

    def test_execute_failure_records_diagnostic_tail(self):
        self.cfg.set("DiagnosticTailLines", "1")

        with redirect_stdout(io.StringIO()):
            result = LiteralCommand(
                self.cfg,
                [sys.executable, "-c", "import sys; print('old'); print('new'); sys.exit(2)"],
            ).execute(
                track=2,
                stage="encode",
                label="Track",
                emit_progress=self.pipeline._emit_progress,
            )

        task = self.pipeline.progress_tracker.snapshot().tasks[task_id("encode", 2)]

        self.assertFalse(result.success)
        self.assertEqual(task.status, "failed")
        self.assertEqual(task.message, "return code 2")
        self.assertEqual(task.diagnostics, ("new",))


if __name__ == "__main__":
    unittest.main()
