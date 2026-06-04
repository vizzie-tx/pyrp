import io
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import cast
from unittest.mock import Mock


discid = types.ModuleType("discid")
discid.DiscError = Exception
discid.read = Mock()
sys.modules.setdefault("discid", discid)

musicbrainzngs = types.ModuleType("musicbrainzngs")
musicbrainzngs.ResponseError = Exception
musicbrainzngs.set_useragent = Mock()
musicbrainzngs.get_release_by_id = Mock()
musicbrainzngs.get_releases_by_discid = Mock()
musicbrainzngs.get_image_front = Mock()
musicbrainzngs.search_releases = Mock()
sys.modules.setdefault("musicbrainzngs", musicbrainzngs)

from pyrp.config import Config
from pyrp.command import CmdArgs, Command
from pyrp.encoders.fdkaac import FdkEncoder
from pyrp.rippers.cdparanoia import CdparanoiaRipper
from pyrp.taggers.atomicparsley import AtomicParsleyTagger


class LiteralCommand(Command):
    def __init__(self, cfg, literal_cmd):
        super().__init__(cfg, None)
        self._literal_cmd = literal_cmd

    def get_cmd(self, track=None):
        return self._literal_cmd


class CommandDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config("/tmp/nonexistent-pyrprc")

    def execute(self, script, **kwargs):
        with redirect_stdout(io.StringIO()) as output:
            result = LiteralCommand(self.cfg, [sys.executable, "-c", script]).execute(**kwargs)
        return result.success, output.getvalue()

    def test_successful_command_hides_diagnostics(self):
        result, output = self.execute("print('routine output')")

        self.assertTrue(result)
        self.assertNotIn("routine output", output)

    def test_failed_command_prints_bounded_diagnostic_tail(self):
        self.cfg.set("DiagnosticTailLines", "2")

        result, output = self.execute(
            "import sys; print('old'); print('recent one'); print('recent two'); sys.exit(3)"
        )

        self.assertFalse(result)
        self.assertNotIn("  old", output)
        self.assertIn("  recent one", output)
        self.assertIn("  recent two", output)
        self.assertIn("return code 3", output)

    def test_verbose_commands_stream_full_output(self):
        self.cfg.set("VerboseCommands", "true")

        result, output = self.execute("print('visible output')")

        self.assertTrue(result)
        self.assertIn("visible output", output)

    def test_output_handler_can_surface_selected_diagnostics(self):
        def handler(track, line):
            if "warning" in line:
                return f"track {track}: {line}"
            return None

        result, output = self.execute(
            "print('routine'); print('warning: read issue')",
            output_handler=handler,
            track=4,
        )

        self.assertTrue(result)
        self.assertNotIn("routine", output)
        self.assertIn("track 4: warning: read issue", output)

    def test_carriage_return_progress_updates_are_processed(self):
        seen = []

        def handler(track, line):
            seen.append((track, line))
            return None

        result, _ = self.execute(
            "import sys; sys.stdout.write('10%\\r20%\\r')",
            output_handler=handler,
            track=3,
        )

        self.assertTrue(result)
        self.assertEqual(seen, [(3, "10%"), (3, "20%")])

    def test_malformed_command_template_fails_clearly(self):
        command = Command(self.cfg, None)
        command._command = "tool"
        command._arglist = cast(CmdArgs, [(None, None, ["--flag", object()])])

        with self.assertRaisesRegex(TypeError, "command argument template"):
            command.get_cmd()


class CdparanoiaDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config("/tmp/nonexistent-pyrprc")
        self.ripper = CdparanoiaRipper(self.cfg, None)

    def test_configured_drive_offset_is_passed_to_cdparanoia(self):
        self.cfg.set("DriveOffset", "6")

        command = self.ripper.get_cmd(1)

        self.assertEqual(command[command.index("-O") + 1], "6")

    def test_missing_drive_offset_is_omitted(self):
        command = self.ripper.get_cmd(1)

        self.assertNotIn("-O", command)

    def test_progress_bar_is_forced_for_wrapped_execution(self):
        command = self.ripper.get_cmd(1)

        self.assertIn("-e", command)
        self.assertIn("-E", command)

    def test_blank_drive_offset_is_omitted(self):
        self.cfg.set("DriveOffset", "")

        command = self.ripper.get_cmd(1)

        self.assertNotIn("-O", command)

    def test_warning_is_surfaced(self):
        self.assertEqual(
            self.ripper.update_progress(2, "Warning: scratch detected"),
            "cdparanoia: Warning: scratch detected",
        )

    def test_duplicate_progress_is_suppressed(self):
        self.assertEqual(
            self.ripper.update_progress(2, "Ripping 15%"),
            "Rip progress (track 2): 15%",
        )
        self.assertIsNone(self.ripper.update_progress(2, "Ripping 15%"))

    def test_file_size_progress_is_estimated_from_sector_span(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"
            self.cfg.set("WavTemplate", str(wav_path))
            self.ripper.before_execute(2)
            self.assertIsNone(self.ripper.update_progress(2, "Ripping from sector 100"))
            self.assertIsNone(self.ripper.update_progress(2, "          to sector 199"))

            wav_path.write_bytes(b"\x00" * (44 + (50 * 2352)))

            self.assertEqual(
                self.ripper.update_progress(2, "##: [     +                        ]"),
                "Rip progress (track 2): 50.0%",
            )

    def test_file_size_progress_is_monotonic_and_never_reports_done(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"
            self.cfg.set("WavTemplate", str(wav_path))
            self.ripper.before_execute(2)
            self.assertIsNone(self.ripper.update_progress(2, "Ripping from sector 100"))
            self.assertIsNone(self.ripper.update_progress(2, "          to sector 199"))

            wav_path.write_bytes(b"\x00" * (44 + (100 * 2352)))
            self.assertEqual(
                self.ripper.update_progress(2, "##: [++++++++++++++++++++++++++++++]"),
                "Rip progress (track 2): 99.9%",
            )

            wav_path.write_bytes(b"\x00" * (44 + (10 * 2352)))
            self.assertIsNone(self.ripper.update_progress(2, "##: [+++                           ]"))

    def test_same_progress_is_surfaced_for_next_track(self):
        self.ripper.update_progress(1, "Ripping 15%")

        self.assertEqual(
            self.ripper.update_progress(2, "Ripping 15%"),
            "Rip progress (track 2): 15%",
        )


class FdkDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config("/tmp/nonexistent-pyrprc")
        self.encoder = FdkEncoder(self.cfg, None)

    def test_progress_is_surfaced(self):
        self.assertEqual(
            self.encoder.update_progress(2, "encoded 42.5%"),
            "Encode progress (track 2): 42.5%",
        )

    def test_warning_is_surfaced(self):
        self.assertEqual(
            self.encoder.update_progress(2, "warning: clipping detected"),
            "fdkaac: warning: clipping detected",
        )


class AtomicParsleyDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config("/tmp/nonexistent-pyrprc")
        self.tagger = AtomicParsleyTagger(self.cfg, None)

    def test_progress_is_surfaced(self):
        self.assertEqual(
            self.tagger.update_progress(2, "Progress: 88%"),
            "Tag progress (track 2): 88%",
        )

    def test_warning_is_surfaced(self):
        self.assertEqual(
            self.tagger.update_progress(2, "ERROR: unable to write tag"),
            "AtomicParsley: ERROR: unable to write tag",
        )


if __name__ == "__main__":
    unittest.main()
