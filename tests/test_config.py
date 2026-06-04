import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pyrp.config import Config


class ConfigParsingTests(unittest.TestCase):
    def test_lines_whose_first_nonblank_character_is_hash_are_comments(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "pyrprc"
            config_path.write_text(
                "\n".join(
                    [
                        "   # Encoder=Lame",
                        "\t# VerifyRips=1",
                        "Encoder=Fdk",
                        "Album=Value # not a comment",
                    ]
                )
            )

            cfg = Config(str(config_path))

        self.assertEqual(cfg.get("Encoder"), "Fdk")
        self.assertEqual(cfg.get("Album"), "Value # not a comment")
        self.assertNotIn("   # Encoder", cfg.config)

    def test_output_base_directory_defaults_to_xdg_music_path(self):
        with patch.dict("os.environ", {"XDG_MUSIC_PATH": "/music/xdg"}, clear=True):
            cfg = Config("/tmp/nonexistent-pyrprc")

        self.assertEqual(cfg.get("OutputBaseDirectory"), "/music/xdg")

    def test_output_base_directory_defaults_to_home_music_without_xdg_music_path(self):
        with patch.dict("os.environ", {"HOME": "/home/listener"}, clear=True):
            cfg = Config("/tmp/nonexistent-pyrprc")

        self.assertEqual(cfg.get("OutputBaseDirectory"), "/home/listener/Music")


if __name__ == "__main__":
    unittest.main()
