from collections.abc import Callable, Mapping, Sequence
from typing import cast, override

import musicbrainzngs  # pyright: ignore[reportMissingModuleSource]
from ..info import AbstractInfo
from ..types import DiscInfo, TrackInfo
from .. import config
import os

JsonMap = Mapping[str, object]
MusicBrainzCall = Callable[..., object]


def _as_mapping(value: object) -> JsonMap:
    return cast(JsonMap, value) if isinstance(value, Mapping) else {}


def _as_sequence(value: object) -> Sequence[object]:
    return value if isinstance(value, Sequence) and not isinstance(value, str) else []


def _as_str(value: object, default: str = "") -> str:
    return value if isinstance(value, str) else default


def _as_int(value: object, default: int) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return default
    return default


class MusicBrainzInfo(AbstractInfo):
    def __init__(self, cfg: config.Config):
        super().__init__(cfg)
        set_useragent = cast(Callable[[str, str, str], None], musicbrainzngs.set_useragent)
        set_useragent("pyrp", "0.1", "https://github.com/vizzie/Pyrp")
        # Optional: Set a specific MusicBrainz server if configured
        if "MusicBrainz.Server" in cfg:
            set_hostname = cast(Callable[[str], None], musicbrainzngs.set_hostname)
            set_hostname(str(cfg.get("MusicBrainz.Server")))

    @override
    def get_info(self) -> DiscInfo:
        # 1. Manual Release ID Override
        release_id = self._cfg.get("MusicBrainz.ReleaseID") if "MusicBrainz.ReleaseID" in self._cfg else None
        if release_id:
            return self._get_release_by_id(str(release_id), disc_number=self._configured_disc_number())

        # 2. Manual DiscID Override
        disc_id = self._cfg.get("MusicBrainz.DiscID") if "MusicBrainz.DiscID" in self._cfg else None
        if disc_id:
            return self._get_release_by_discid(str(disc_id))

        # 3. Default: Automatic DiscID from TOC
        disc_id = self.read_toc()
        if disc_id:
            return self._get_release_by_discid(str(disc_id))

        # 4. Fallback: Search by Artist/Album
        artist = self._cfg.get("Artist") if "Artist" in self._cfg else None
        album = self._cfg.get("Album") if "Album" in self._cfg else None
        if artist and album:
            return self._search_release(str(artist), str(album))

        return DiscInfo("Unknown Artist", "Unknown Album", False, [])

    def _read_disc_id(self) -> str | None:
        # This is now handled by AbstractInfo.read_toc
        return self.read_toc()

    def _configured_disc_number(self) -> int | None:
        if "MusicBrainz.DiscNumber" not in self._cfg:
            return None
        return int(self._cfg.get("MusicBrainz.DiscNumber"))

    def _get_release_by_id(self, release_id: str, disc_id: str | None = None, disc_number: int | None = None) -> DiscInfo:
        get_release_by_id = cast(MusicBrainzCall, musicbrainzngs.get_release_by_id)
        result = _as_mapping(get_release_by_id(
            release_id,
            includes=["recordings", "artists", "release-groups", "discids"],
        ))
        release = _as_mapping(result.get("release"))
        artwork = self._download_album_artwork(release_id)

        return self._parse_release(
            release,
            disc_id=disc_id,
            disc_number=disc_number,
            artwork=artwork,
        )

    def _get_release_by_discid(self, disc_id: str) -> DiscInfo:
        try:
            get_releases_by_discid = cast(MusicBrainzCall, musicbrainzngs.get_releases_by_discid)
            result = _as_mapping(get_releases_by_discid(disc_id, includes=["recordings", "artists", "release-groups"]))
            disc = _as_mapping(result.get("disc"))
            releases = _as_sequence(disc.get("release-list"))
            if releases:
                release = _as_mapping(releases[0])
                # Re-fetch with full details to ensure we get all tracks if the discid result is partial
                return self._get_release_by_id(
                    _as_str(release.get("id")),
                    disc_id=disc_id,
                    disc_number=self._configured_disc_number(),
                )
        except musicbrainzngs.ResponseError:
            pass
        return DiscInfo("Unknown Artist", "Unknown Album", False, [])

    def _search_release(self, artist: str, album: str) -> DiscInfo:
        search_releases = cast(MusicBrainzCall, musicbrainzngs.search_releases)
        result = _as_mapping(search_releases(artist=artist, release=album))
        releases = _as_sequence(result.get("release-list"))
        if releases:
            best_match = _as_mapping(releases[0])
            return self._get_release_by_id(
                _as_str(best_match.get("id")),
                disc_number=self._configured_disc_number(),
            )
        return DiscInfo(artist, album, False, [])

    def _is_release_a_compilation(self, release_payload: JsonMap) -> bool:
        """
        Safely inspects the MusicBrainz release-group data 
        to determine if the album-wide compilation flag should be set.
        """
        # 1. Fallback check: If the album artist is literally Various Artists
        album_artist = _as_str(release_payload.get("artist-credit-phrase")).lower()
        if "various artists" in album_artist:
            return True

        # 2. Inspect the Release Group metadata block
        release_group = _as_mapping(release_payload.get("release-group"))
    
        # Check the general type string (older MB entries sometimes put it here)
        primary_type = _as_str(release_group.get("type")).lower()
        if primary_type == "compilation":
            return True
        
        # Check the modern secondary-type-list array
        secondary_types = _as_sequence(release_group.get("secondary-type-list"))
        # Normalize the array to lowercase strings for safe comparison
        secondary_types_lower = [_as_str(t).lower() for t in secondary_types]
        
        if "compilation" in secondary_types_lower:
            return True
        
        return False

    def _download_album_artwork(self, release_id: str, target_dir: str = "/tmp/pyrp") -> str | None:
        """
        Given a MusicBrainz Release ID, fetches the front cover
        and saves it locally as 'cover.jpg'.
        """
        artwork_dir = os.path.join(target_dir, release_id)
        target_path = os.path.join(artwork_dir, "cover.jpg")
    
        print(f"Fetching cover art for Release MBID: {release_id}...")
    
        try:
            # musicbrainzngs downloads the raw image bytes in-memory
            # size choices: '250', '500', '1200', or None (original maximum resolution)
            get_image_front = cast(MusicBrainzCall, musicbrainzngs.get_image_front)
            image_bytes = cast(bytes, get_image_front(release_id, size="500"))
        
            # Write binary file to disk
            os.makedirs(artwork_dir, exist_ok=True)
            with open(target_path, "wb") as f:
                _ = f.write(image_bytes)
            
            print(f"Success! Artwork saved to: {target_path}")
            return target_path

        except musicbrainzngs.ResponseError as e:
            # Fires a 404 if the specific pressing doesn't have artwork uploaded yet
            print(f"No specific artwork found in the Cover Art Archive ({e}).")
            return None

    def _select_medium(self, media: Sequence[JsonMap], disc_id: str | None = None, disc_number: int | None = None) -> JsonMap:
        if disc_id:
            for medium in media:
                discs = (_as_mapping(disc) for disc in _as_sequence(medium.get("disc-list")))
                if any(_as_str(disc.get("id")) == disc_id for disc in discs):
                    return medium

        if disc_number is not None:
            for medium in media:
                if _as_int(medium.get("position"), 0) == disc_number:
                    return medium
            raise ValueError(f"Disc {disc_number} was not found in the MusicBrainz release")

        if len(media) == 1:
            return media[0]

        message = "MusicBrainz release contains multiple discs; set MusicBrainz.DiscNumber or look up the inserted disc by Disc ID"
        raise ValueError(message)

    def _parse_release(
        self,
        release: JsonMap,
        disc_id: str | None = None,
        disc_number: int | None = None,
        artwork: str | None = None,
    ) -> DiscInfo:
        artist = _as_str(release.get("artist-credit-phrase"), "Unknown Artist")
        album = _as_str(release.get("title"), "Unknown Album")
        compilation = self._is_release_a_compilation(release)
        date = _as_str(release.get("date"))
        year = date.split("-")[0] if date else None

        # Try to get genre from tags
        genre: str | None = None
        tags = sorted(
            (_as_mapping(tag) for tag in _as_sequence(release.get("tag-list"))),
            key=lambda tag: _as_int(tag.get("count"), 0),
            reverse=True,
        )
        if tags:
            genre = _as_str(tags[0].get("name")).title()

        # Simple mapping for common genres to ID3 numbers (subset)
        genre_map = {"Rock": 17, "Pop": 13, "Jazz": 8, "Metal": 9, "Classical": 32}
        genre_id = genre_map.get(genre, 12) if genre else 12 # Default to 12 (Other)

        tracks: list[TrackInfo] = []
        media = [_as_mapping(medium) for medium in _as_sequence(release.get("medium-list"))]
        selected_disc_number = 1
        total_discs = len(media) or 1
        if media:
            medium = self._select_medium(media, disc_id=disc_id, disc_number=disc_number)
            selected_disc_number = _as_int(medium.get("position"), 1)
            for track_payload in _as_sequence(medium.get("track-list")):
                track = _as_mapping(track_payload)
                recording = _as_mapping(track.get("recording"))
                number = _as_int(track.get("number"), 1)
                title = _as_str(recording.get("title"), "Unknown Track")
                trackartist = _as_str(recording.get("artist-credit-phrase"), artist)
                tracks.append(TrackInfo(number, title, trackartist))

        return DiscInfo(
            artist,
            album,
            compilation,
            tracks,
            year=year,
            genre=genre,
            genre_id=genre_id,
            disc_number=selected_disc_number,
            total_discs=total_discs,
            artwork=artwork,
        )
