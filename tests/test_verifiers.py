import hashlib
import tempfile
import unittest
import wave
from pathlib import Path

from pyrp.config import Config
from pyrp.verifierFactory import verifierFactory
from pyrp.verifiers.localchecksum import LocalChecksumVerifier


def write_wav(path, frames):
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(44100)
        wav.writeframes(frames)


class LocalChecksumVerifierTests(unittest.TestCase):
    def test_first_verification_records_checksum_and_writes_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"
            frames = b"\x00\x00\x00\x00" * 10
            write_wav(wav_path, frames)
            checksum = hashlib.sha256(frames).hexdigest()

            result = LocalChecksumVerifier(Config("/tmp/nonexistent-pyrprc"), None).verify(str(wav_path), 1)

            self.assertEqual(result.status, "recorded")
            self.assertEqual(result.checksum, checksum)
            self.assertTrue(Path(f"{wav_path}.pyrp-verify.json").exists())

    def test_existing_matching_cache_verifies_wav(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"
            frames = b"\x00\x00\x00\x00" * 10
            write_wav(wav_path, frames)
            verifier = LocalChecksumVerifier(Config("/tmp/nonexistent-pyrprc"), None)
            self.assertEqual(verifier.verify(str(wav_path), 1).status, "recorded")

            result = verifier.verify(str(wav_path), 1)

            self.assertEqual(result.status, "verified")
            self.assertEqual(result.checksum, hashlib.sha256(frames).hexdigest())

    def test_changed_wav_mismatches_and_re_records_checksum(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "track.wav"
            write_wav(wav_path, b"\x00\x00\x00\x00" * 10)
            verifier = LocalChecksumVerifier(Config("/tmp/nonexistent-pyrprc"), None)
            self.assertEqual(verifier.verify(str(wav_path), 1).status, "recorded")

            write_wav(wav_path, b"\x01\x00\x00\x00" * 10)

            self.assertEqual(verifier.verify(str(wav_path), 1).status, "mismatch")
            self.assertFalse(Path(f"{wav_path}.pyrp-verify.json").exists())
            self.assertEqual(verifier.verify(str(wav_path), 1).status, "recorded")

    def test_factory_selects_default_local_checksum_verifier(self):
        cfg = Config("/tmp/nonexistent-pyrprc")

        self.assertEqual(verifierFactory(cfg, None).__class__.__name__, "LocalChecksumVerifier")

    def test_factory_selects_configured_stub_verifier(self):
        cfg = Config("/tmp/nonexistent-pyrprc")
        cfg.set("Verifier", "Stub")

        self.assertEqual(verifierFactory(cfg, None).__class__.__name__, "StubVerifier")


if __name__ == "__main__":
    unittest.main()
