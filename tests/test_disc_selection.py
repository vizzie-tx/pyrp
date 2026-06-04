import io
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch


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

from pyrp.command import Command
from pyrp.config import Config
from pyrp.encoders.fdkaac import FdkEncoder
from pyrp.types import DiscInfo, TrackInfo
from pyrp.infos.musicbrainz import MusicBrainzInfo
from pyrp.pipeline import Pipeline
from pyrp.taggerFactory import taggerFactory
from pyrp.taggers.atomicparsley import AtomicParsleyTagger
from pyrp.taggers.eyed3 import EyeD3Tagger
from pyrp.taggers.id3v2 import Id3v2Tagger


def release_payload():
    return {
        "artist-credit-phrase": "Test Artist",
        "title": "Test Album",
        "medium-list": [
            {
                "position": "1",
                "disc-list": [{"id": "disc-one"}],
                "track-list": [
                    {"number": "1", "recording": {"title": "Disc One Track"}},
                ],
            },
            {
                "position": "2",
                "disc-list": [{"id": "disc-two"}],
                "track-list": [
                    {"number": "1", "recording": {"title": "Disc Two Track"}},
                ],
            },
        ],
    }


class MusicBrainzDiscSelectionTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config("/tmp/nonexistent-pyrprc")
        self.info = MusicBrainzInfo(self.cfg)
        self.info._download_album_artwork = Mock(return_value=None)
        musicbrainzngs.get_release_by_id.reset_mock()
        musicbrainzngs.get_releases_by_discid.reset_mock()
        musicbrainzngs.get_image_front.reset_mock()
        musicbrainzngs.search_releases.reset_mock()

    def test_disc_id_selects_matching_medium_after_release_refetch(self):
        musicbrainzngs.get_releases_by_discid.return_value = {
            "disc": {"release-list": [{"id": "release-id"}]},
        }
        musicbrainzngs.get_release_by_id.return_value = {"release": release_payload()}

        disc_info = self.info._get_release_by_discid("disc-two")

        self.assertEqual(disc_info.disc_number, 2)
        self.assertEqual(disc_info.total_discs, 2)
        self.assertEqual(disc_info.tracks[0].title, "Disc Two Track")
        self.assertIn(
            "discids",
            musicbrainzngs.get_release_by_id.call_args.kwargs["includes"],
        )

    def test_configured_disc_number_selects_medium_for_release_id(self):
        self.cfg.set("MusicBrainz.ReleaseID", "release-id")
        self.cfg.set("MusicBrainz.DiscNumber", "2")
        musicbrainzngs.get_release_by_id.return_value = {"release": release_payload()}

        disc_info = self.info.get_info()

        self.assertEqual(disc_info.disc_number, 2)
        self.assertEqual(disc_info.tracks[0].title, "Disc Two Track")

    def test_release_artwork_path_is_saved_on_disc_info(self):
        self.info._download_album_artwork.return_value = "/tmp/pyrp/release-id/cover.jpg"
        musicbrainzngs.get_release_by_id.return_value = {"release": release_payload()}

        disc_info = self.info._get_release_by_id("release-id", disc_number=2)

        self.assertEqual(disc_info.artwork, "/tmp/pyrp/release-id/cover.jpg")

    def test_artwork_download_uses_release_specific_directory(self):
        musicbrainzngs.get_image_front.return_value = b"image-bytes"
        with tempfile.TemporaryDirectory() as target_dir:
            artwork = MusicBrainzInfo._download_album_artwork(
                self.info,
                "release-id",
                target_dir,
            )

            self.assertEqual(artwork, str(Path(target_dir) / "release-id" / "cover.jpg"))
            self.assertEqual(Path(artwork).read_bytes(), b"image-bytes")

    def test_configured_disc_number_selects_medium_for_search(self):
        self.cfg.set("Artist", "Test Artist")
        self.cfg.set("Album", "Test Album")
        self.cfg.set("MusicBrainz.DiscNumber", "2")
        self.info.read_toc = Mock(return_value=None)
        musicbrainzngs.search_releases.return_value = {
            "release-list": [{"id": "release-id"}],
        }
        musicbrainzngs.get_release_by_id.return_value = {"release": release_payload()}

        disc_info = self.info.get_info()

        self.assertEqual(disc_info.disc_number, 2)
        self.assertEqual(disc_info.tracks[0].title, "Disc Two Track")

    def test_ambiguous_multi_disc_release_requires_selection(self):
        with self.assertRaisesRegex(ValueError, "MusicBrainz.DiscNumber"):
            self.info._parse_release(release_payload())

    def test_missing_configured_disc_number_fails_clearly(self):
        with self.assertRaisesRegex(ValueError, "Disc 3 was not found"):
            self.info._parse_release(release_payload(), disc_number=3)

    def test_single_disc_release_uses_defaults(self):
        release = release_payload()
        release["medium-list"] = release["medium-list"][:1]

        disc_info = self.info._parse_release(release)

        self.assertEqual(disc_info.disc_number, 1)
        self.assertEqual(disc_info.total_discs, 1)


class DiscTemplateTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config("/tmp/nonexistent-pyrprc")
        self.cfg.set("OutputBaseDirectory", "")
        tracks = [TrackInfo(1, "Track", "Artist")]
        self.disc_info = DiscInfo(
            "Artist",
            "Album",
            False,
            tracks,
            disc_number=2,
            total_discs=3,
            artwork="/tmp/pyrp/release-id/cover.jpg",
        )

    def test_disc_substitutions_for_object_metadata(self):
        command = Command(self.cfg, self.disc_info)

        self.assertEqual(command._substitute_templates("Disc %D of %M", 1), "Disc 2 of 3")

    def test_disc_substitutions_for_dictionary_metadata(self):
        command = Command(self.cfg, self.disc_info.to_dict())

        self.assertEqual(command._substitute_templates("Disc %D of %M", 1), "Disc 2 of 3")
        self.assertEqual(command._substitute_templates("%a", 1), "Artist")

    def test_filename_templates_normalize_unicode_metadata(self):
        self.disc_info.artist = "Everybody\u2019s Gone"
        self.disc_info.album = "Caf\u00e9\u00a0Sessions"
        self.disc_info.tracks[0].title = "Woodtop (non\u2013album cut)"
        command = FdkEncoder(self.cfg, self.disc_info).get_cmd(1)

        self.assertEqual(
            command[command.index("-o") + 1],
            "Everybody's Gone/Cafe Sessions/01 - Woodtop (non-album cut).m4a",
        )

    def test_output_base_directory_prefixes_relative_output_templates(self):
        self.cfg.set("OutputBaseDirectory", "/library")

        encoder = FdkEncoder(self.cfg, self.disc_info)
        command = encoder.get_cmd(1)

        self.assertEqual(encoder.output_path(1), "/library/Artist/Album/01 - Track.m4a")
        self.assertEqual(command[command.index("-o") + 1], "/library/Artist/Album/01 - Track.m4a")

    def test_output_base_directory_does_not_prefix_absolute_output_templates(self):
        self.cfg.set("OutputBaseDirectory", "/library")
        self.cfg.set("EncTemplate", "/archive/%A/%d/%n - %t.%x")

        encoder = FdkEncoder(self.cfg, self.disc_info)

        self.assertEqual(encoder.output_path(1), "/archive/Artist/Album/01 - Track.m4a")

    def test_tag_values_retain_original_unicode_metadata(self):
        self.disc_info.artist = "Everybody\u2019s Gone"
        self.disc_info.album = "Caf\u00e9 Sessions"
        self.disc_info.tracks[0].title = "Woodtop (non\u2013album cut)"
        self.cfg.set("Tagger", "AtomicParsley")
        command = taggerFactory(self.cfg, self.disc_info, "m4a").get_cmd(1)

        self.assertEqual(command[command.index("--artist") + 1], "Artist")
        self.assertEqual(command[command.index("--album") + 1], "Caf\u00e9 Sessions")
        self.assertEqual(
            command[command.index("--title") + 1],
            "Woodtop (non\u2013album cut)",
        )

    def test_atomic_parsley_tags_disc_number_and_total(self):
        command = AtomicParsleyTagger(self.cfg, self.disc_info).get_cmd(1)

        disk_index = command.index("--disk")
        self.assertEqual(command[disk_index + 1], "2/3")

    def test_atomic_parsley_tags_artwork_when_available(self):
        command = AtomicParsleyTagger(self.cfg, self.disc_info).get_cmd(1)

        artwork_index = command.index("--artwork")
        self.assertEqual(command[artwork_index + 1], "/tmp/pyrp/release-id/cover.jpg")

    def test_atomic_parsley_omits_artwork_when_unavailable(self):
        self.disc_info.artwork = None

        command = AtomicParsleyTagger(self.cfg, self.disc_info).get_cmd(1)

        self.assertNotIn("--artwork", command)

    def test_id3v2_tags_disc_number_and_total(self):
        command = Id3v2Tagger(self.cfg, self.disc_info).get_cmd(1)

        tpos_index = command.index("--TPOS")
        self.assertEqual(command[tpos_index + 1], "2/3")

    def test_eyed3_tags_metadata_disc_position_and_artwork(self):
        command = EyeD3Tagger(self.cfg, self.disc_info).get_cmd(1)

        self.assertIn("--track-total", command)
        self.assertEqual(command[command.index("--disc-num") + 1], "2")
        self.assertEqual(command[command.index("--disc-total") + 1], "3")
        self.assertEqual(
            command[command.index("--add-image") + 1],
            "/tmp/pyrp/release-id/cover.jpg:FRONT_COVER",
        )

    def test_eyed3_omits_artwork_when_unavailable(self):
        self.disc_info.artwork = None

        command = EyeD3Tagger(self.cfg, self.disc_info).get_cmd(1)

        self.assertNotIn("--add-image", command)

    def test_eyed3_tags_compilation_when_enabled(self):
        self.disc_info.compilation = True

        command = EyeD3Tagger(self.cfg, self.disc_info).get_cmd(1)

        text_frame_index = command.index("--text-frame")
        self.assertEqual(command[text_frame_index + 1], "TCMP:1")

    def test_eyed3_tagger_can_be_selected_explicitly(self):
        self.cfg.set("Tagger", "EyeD3")

        tagger = taggerFactory(self.cfg, self.disc_info, "mp3")

        self.assertIsInstance(tagger, EyeD3Tagger)

    def test_explicit_eyed3_tagger_rejects_m4a(self):
        self.cfg.set("Tagger", "EyeD3")

        with self.assertRaisesRegex(ValueError, r"EyeD3Tagger does not support \.m4a"):
            taggerFactory(self.cfg, self.disc_info, "m4a")

    def test_explicit_atomic_parsley_tagger_rejects_mp3(self):
        self.cfg.set("Tagger", "AtomicParsley")

        with self.assertRaisesRegex(ValueError, r"AtomicParsleyTagger does not support \.mp3"):
            taggerFactory(self.cfg, self.disc_info, "mp3")

    def test_unknown_explicit_tagger_is_rejected(self):
        self.cfg.set("Tagger", "Missing")

        with self.assertRaisesRegex(ValueError, "Tagger Missing was not found"):
            taggerFactory(self.cfg, self.disc_info, "mp3")


class PipelineTaggerCompatibilityTests(unittest.TestCase):
    def test_pipeline_exits_before_processing_tracks_for_incompatible_tagger(self):
        cfg = Config("/tmp/nonexistent-pyrprc")
        disc_info = DiscInfo("Artist", "Album", False, [TrackInfo(1, "Track", "Artist")])
        pipeline = Pipeline(cfg)
        pipeline._execute = Mock()

        with (
            patch("pyrp.pipeline.infoFactory.infoFactory", return_value=Mock(get_info=Mock(return_value=disc_info))),
            patch("pyrp.pipeline.ripperFactory.ripperFactory", return_value=Mock()),
            patch("pyrp.pipeline.encoderFactory.encoderFactory", return_value=Mock(get_extension=Mock(return_value="m4a"))),
            patch(
                "pyrp.pipeline.taggerFactory.taggerFactory",
                side_effect=ValueError("Tagger EyeD3Tagger does not support .m4a files"),
            ),
            redirect_stdout(io.StringIO()) as output,
        ):
            pipeline.run()

        pipeline._execute.assert_not_called()
        self.assertIn("Error: Tagger EyeD3Tagger does not support .m4a files", output.getvalue())
        self.assertFalse(pipeline.progress_tracker.snapshot().running)


if __name__ == "__main__":
    unittest.main()
