import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pyrp.config import Config
from pyrp.types import DiscInfo, TrackInfo
from pyrp.verifierFactory import verifierFactory
from pyrp.verifiers.arver import ARverVerifier, parse_arver_output


class Track:
    def __init__(self, number):
        self.number = number


class ARverParserTests(unittest.TestCase):
    def test_match_with_confidence_verifies_track(self):
        result = parse_arver_output(["Track 01: accurately ripped, confidence 12"], 1)

        self.assertEqual(result.status, "verified")
        self.assertEqual(result.confidence, 12)

    def test_mismatch_fails_track(self):
        result = parse_arver_output(["Track 02: checksum does not match AccurateRip"], 2)

        self.assertEqual(result.status, "mismatch")

    def test_missing_database_entry_is_unsupported(self):
        result = parse_arver_output(["Track 03: no AccurateRip database entry"], 3)

        self.assertEqual(result.status, "unsupported")

    def test_parser_prefers_requested_track_line(self):
        result = parse_arver_output(
            [
                "Track 01: accurately ripped, confidence 9",
                "Track 02: checksum mismatch",
            ],
            2,
        )

        self.assertEqual(result.status, "mismatch")

    def test_unrecognized_output_is_error(self):
        result = parse_arver_output(["summary unavailable for this format"], 1)

        self.assertEqual(result.status, "unsupported")


class ARverVerifierTests(unittest.TestCase):
    def disc_info(self):
        return DiscInfo(
            "Artist",
            "Album",
            False,
            [TrackInfo(1, "One", "Artist"), TrackInfo(2, "Two", "Artist")],
        )

    def test_missing_wav_returns_not_found(self):
        result = ARverVerifier(Config("/tmp/nonexistent-pyrprc"), None).verify(
            "/tmp/missing-arver.wav",
            Track(1),
        )

        self.assertEqual(result.status, "not_found")

    def test_command_output_is_parsed(self):
        cfg = Config("/tmp/nonexistent-pyrprc")
        cfg.set("OutputBaseDirectory", "")
        cfg.set("Verifier.ARver.Command", "custom-arver")
        cfg.set("Verifier.ARver.Args", "--track-lengths --disc-id abc")

        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"
            wav_path.write_bytes(b"wav")
            completed = Mock(returncode=0, stdout="Track 01: verified, confidence 7\n")

            with patch("pyrp.verifiers.arver.subprocess.run", return_value=completed) as run:
                result = ARverVerifier(cfg, None).verify(str(wav_path), Track(1))

        self.assertEqual(result.status, "verified")
        self.assertEqual(result.confidence, 7)
        run.assert_called_once()
        self.assertEqual(
            run.call_args.args[0],
            ["custom-arver", "--track-lengths", "--disc-id", "abc", str(wav_path)],
        )

    def test_disc_info_invokes_arver_with_all_album_wavs(self):
        cfg = Config("/tmp/nonexistent-pyrprc")
        cfg.set("OutputBaseDirectory", "")
        cfg.set("WavTemplate", "%n %t.wav")
        cfg.set("Verifier.ARver.Command", "custom-arver")
        disc_info = self.disc_info()

        with tempfile.TemporaryDirectory() as directory:
            one = Path(directory) / "01 One.wav"
            two = Path(directory) / "02 Two.wav"
            one.write_bytes(b"wav")
            two.write_bytes(b"wav")
            cfg.set("WavTemplate", f"{directory}/%n %t.wav")
            completed = Mock(returncode=0, stdout="Track 01: verified, confidence 7\n")

            with patch("pyrp.verifiers.arver.subprocess.run", return_value=completed) as run:
                result = ARverVerifier(cfg, disc_info).verify(str(one), Track(1))

        self.assertEqual(result.status, "verified")
        self.assertEqual(run.call_args.args[0], ["custom-arver", str(one), str(two)])

    def test_disc_info_requires_complete_album_wav_set(self):
        cfg = Config("/tmp/nonexistent-pyrprc")
        cfg.set("WavTemplate", "%n %t.wav")
        disc_info = self.disc_info()

        with tempfile.TemporaryDirectory() as directory:
            one = Path(directory) / "01 One.wav"
            one.write_bytes(b"wav")
            cfg.set("WavTemplate", f"{directory}/%n %t.wav")

            with patch("pyrp.verifiers.arver.subprocess.run") as run:
                result = ARverVerifier(cfg, disc_info).verify(str(one), Track(1))

        self.assertEqual(result.status, "unsupported")
        self.assertIn("complete disc WAV set", result.message)
        run.assert_not_called()

    def test_command_not_found_returns_error(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"
            wav_path.write_bytes(b"wav")

            with patch("pyrp.verifiers.arver.subprocess.run", side_effect=FileNotFoundError):
                result = ARverVerifier(Config("/tmp/nonexistent-pyrprc"), None).verify(
                    str(wav_path),
                    Track(1),
                )

        self.assertEqual(result.status, "error")
        self.assertIn("command not found", result.message)
        self.assertIn("arver", result.message)

    def test_unparsed_nonzero_command_returns_error(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"
            wav_path.write_bytes(b"wav")
            completed = Mock(returncode=2, stdout="internal command failure\n")

            with patch("pyrp.verifiers.arver.subprocess.run", return_value=completed):
                result = ARverVerifier(Config("/tmp/nonexistent-pyrprc"), None).verify(
                    str(wav_path),
                    Track(1),
                )

        self.assertEqual(result.status, "error")
        self.assertIn("internal command failure", result.message)

    def test_factory_selects_arver_verifier(self):
        cfg = Config("/tmp/nonexistent-pyrprc")
        cfg.set("Verifier", "ARver")

        self.assertEqual(verifierFactory(cfg, None).__class__.__name__, "ARverVerifier")


if __name__ == "__main__":
    unittest.main()
