import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from pyrp.config import Config
from pyrp.command import CommandResult
from pyrp.types import DiscInfo, TrackInfo
from pyrp.pipeline import Pipeline
from pyrp.progress import ProgressEvent, task_id
from pyrp.verifier import VerificationResult


class FakePhase:
    def __init__(self, stage, output_path=None, extension=None, calls=None, results=None):
        self.stage = stage
        self._output_path = output_path
        self.extension = extension
        self.calls = calls if calls is not None else []
        self.results = results if results is not None else []

    def get_extension(self):
        return self.extension

    def output_path(self, track):
        return str(self._output_path) if self._output_path else None

    def run_track(self, track, emit_progress=None):
        self.calls.append(self.stage)
        if emit_progress is not None:
            emit_progress(
                ProgressEvent(
                    "task_started",
                    stage=self.stage,
                    track=track.number,
                    label=track.title,
                )
            )
        success = self.results.pop(0) if self.results else True
        if emit_progress is not None:
            emit_progress(
                ProgressEvent(
                    "task_succeeded" if success else "task_failed",
                    stage=self.stage,
                    track=track.number,
                    label=track.title,
                )
            )
        return CommandResult(success)


class VerificationPipelineTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config("/tmp/nonexistent-pyrprc")
        self.cfg.set("VerifyRips", "true")
        self.cfg.set("Verifier", "Stub")
        self.disc_info = DiscInfo("Artist", "Album", False, [TrackInfo(1, "Track", "Artist")])

    def run_pipeline(self, wav_path, verifier_result, execute_results=None):
        execute_results = list(execute_results or [])
        calls = []
        ripper = FakePhase("rip", output_path=wav_path, calls=calls, results=execute_results)
        encoder = FakePhase("encode", extension="m4a", calls=calls, results=execute_results)
        tagger = FakePhase("tag", calls=calls, results=execute_results)
        verifier = Mock()
        if isinstance(verifier_result, list):
            verifier.verify.side_effect = verifier_result
        else:
            verifier.verify.return_value = verifier_result
        pipeline = Pipeline(self.cfg)
        pipeline.phase_calls = calls

        with (
            patch("pyrp.pipeline.infoFactory.infoFactory", return_value=Mock(get_info=Mock(return_value=self.disc_info))),
            patch("pyrp.pipeline.ripperFactory.ripperFactory", return_value=ripper),
            patch("pyrp.pipeline.encoderFactory.encoderFactory", return_value=encoder),
            patch("pyrp.pipeline.taggerFactory.taggerFactory", return_value=tagger),
            patch("pyrp.phase.verifierFactory.verifierFactory", return_value=verifier),
            redirect_stdout(io.StringIO()),
        ):
            pipeline.run()

        return pipeline, verifier

    def test_existing_verified_wav_skips_rip_and_encodes(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"
            wav_path.write_bytes(b"wav")

            pipeline, verifier = self.run_pipeline(
                wav_path,
                VerificationResult("verified", confidence=7, message="match"),
                execute_results=[True, True],
            )

        snapshot = pipeline.progress_tracker.snapshot()

        self.assertEqual(pipeline.phase_calls, ["encode", "tag"])
        verifier.verify.assert_called_once()
        self.assertEqual(snapshot.tasks[task_id("rip", 1)].status, "skipped")
        self.assertEqual(snapshot.tasks[task_id("rip", 1, "verify")].status, "succeeded")
        self.assertEqual(snapshot.tasks[task_id("encode", 1)].status, "succeeded")

    def test_existing_mismatch_wav_triggers_rerip_then_encode_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"
            wav_path.write_bytes(b"wav")

            pipeline, verifier = self.run_pipeline(
                wav_path,
                [
                    VerificationResult("mismatch", message="bad checksum", checksum="old"),
                    VerificationResult("recorded", message="Recorded local checksum", checksum="new"),
                ],
                execute_results=[True, True, True],
            )

        snapshot = pipeline.progress_tracker.snapshot()

        self.assertEqual(pipeline.phase_calls, ["rip", "encode", "tag"])
        self.assertEqual(verifier.verify.call_count, 2)
        self.assertEqual(snapshot.tasks[task_id("rip", 1, "verify")].status, "succeeded")
        self.assertEqual(snapshot.tasks[task_id("encode", 1)].status, "succeeded")

    def test_external_mismatch_without_recorded_checksum_stays_failed(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"
            wav_path.write_bytes(b"wav")

            pipeline, verifier = self.run_pipeline(
                wav_path,
                VerificationResult("mismatch", message="accuraterip mismatch"),
                execute_results=[True, True, True],
            )

        snapshot = pipeline.progress_tracker.snapshot()

        self.assertEqual(pipeline.phase_calls, ["rip", "encode", "tag"])
        self.assertEqual(verifier.verify.call_count, 2)
        self.assertEqual(snapshot.tasks[task_id("rip", 1, "verify")].status, "failed")
        self.assertEqual(snapshot.tasks[task_id("encode", 1)].status, "succeeded")

    def test_required_verification_blocks_encode_after_failed_verify(self):
        self.cfg.set("RequireVerifiedRips", "true")

        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"

            pipeline, _ = self.run_pipeline(
                wav_path,
                VerificationResult("unsupported", message="no database entry"),
                execute_results=[True],
            )

        snapshot = pipeline.progress_tracker.snapshot()

        self.assertEqual(pipeline.phase_calls, ["rip"])
        self.assertEqual(snapshot.tasks[task_id("rip", 1, "verify")].status, "skipped")
        self.assertEqual(snapshot.tasks[task_id("encode", 1)].status, "skipped")
        self.assertEqual(snapshot.tasks[task_id("tag", 1)].status, "skipped")

    def test_required_verification_allows_newly_recorded_local_checksum(self):
        self.cfg.set("RequireVerifiedRips", "true")

        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"

            pipeline, _ = self.run_pipeline(
                wav_path,
                VerificationResult("recorded", message="checksum recorded"),
                execute_results=[True, True, True],
            )

        snapshot = pipeline.progress_tracker.snapshot()

        self.assertEqual(pipeline.phase_calls, ["rip", "encode", "tag"])
        self.assertEqual(snapshot.tasks[task_id("rip", 1, "verify")].status, "succeeded")
        self.assertEqual(snapshot.tasks[task_id("encode", 1)].status, "succeeded")


if __name__ == "__main__":
    unittest.main()
