from typing import Optional, override

import musicbrainzngs
from ..info import AbstractInfo
from ..types import DiscInfo, TrackInfo
from .. import config
import os

class MusicBrainzInfo(AbstractInfo):
    def __init__(self, cfg: config.Config):
        super().__init__(cfg)
        musicbrainzngs.set_useragent("pyrp", "0.1", "https://github.com/vizzie/Pyrp")
        # Optional: Set a specific MusicBrainz server if configured
        if "MusicBrainz.Server" in cfg:
            musicbrainzngs.set_hostname(cfg.get("MusicBrainz.Server"))

    @override
    def get_info(self) -> DiscInfo:
        # 1. Manual Release ID Override
        release_id = self._cfg.get("MusicBrainz.ReleaseID") if "MusicBrainz.ReleaseID" in self._cfg else None
        if release_id:
            return self._get_release_by_id(str(release_id), disc_number=self._configured_disc_number() or 0)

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

    def _read_disc_id(self):
        # This is now handled by AbstractInfo.read_toc
        return self.read_toc()

    def _configured_disc_number(self):
        if "MusicBrainz.DiscNumber" not in self._cfg:
            return None
        return int(self._cfg.get("MusicBrainz.DiscNumber"))

    def _get_release_by_id(self, release_id: str, disc_id: Optional[str] = None, disc_number: Optional[int] = None) -> DiscInfo:
        result = musicbrainzngs.get_release_by_id(
            release_id,
            includes=["recordings", "artists", "release-groups", "discids"],
        )
        release = result["release"]
        artwork = self._download_album_artwork(release_id)

        return self._parse_release(
            release,
            disc_id=disc_id,
            disc_number=disc_number,
            artwork=artwork,
        )

    def _get_release_by_discid(self, disc_id: str) -> DiscInfo:
        try:
            result = musicbrainzngs.get_releases_by_discid(disc_id, includes=["recordings", "artists", "release-groups"])
            if "disc" in result and "release-list" in result["disc"]:
                release = result["disc"]["release-list"][0]
                # Re-fetch with full details to ensure we get all tracks if the discid result is partial
                return self._get_release_by_id(
                    release["id"],
                    disc_id=disc_id,
                    disc_number=self._configured_disc_number(),
                )
        except musicbrainzngs.ResponseError:
            pass
        return DiscInfo("Unknown Artist", "Unknown Album", False, [])

    def _search_release(self, artist: str, album: str) -> DiscInfo:
        result = musicbrainzngs.search_releases(artist=artist, release=album)
        if result["release-list"]:
            best_match = result["release-list"][0]
            return self._get_release_by_id(
                best_match["id"],
                disc_number=self._configured_disc_number(),
            )
        return DiscInfo(artist, album, False, [])

    def _is_release_a_compilation(self, release_payload):
        """
        Safely inspects the MusicBrainz release-group data 
        to determine if the album-wide compilation flag should be set.
        """
        # 1. Fallback check: If the album artist is literally Various Artists
        album_artist = release_payload.get('artist-credit-phrase', '').lower()
        if "various artists" in album_artist:
            return True

        # 2. Inspect the Release Group metadata block
        release_group = release_payload.get('release-group', {})
    
        # Check the general type string (older MB entries sometimes put it here)
        primary_type = release_group.get('type', '').lower()
        if primary_type == 'compilation':
            return True
        
        # Check the modern secondary-type-list array
        secondary_types = release_group.get('secondary-type-list', [])
        # Normalize the array to lowercase strings for safe comparison
        secondary_types_lower = [t.lower() for t in secondary_types]
        
        if 'compilation' in secondary_types_lower:
            return True
        
        return False

    def _download_album_artwork(self, release_id, target_dir="/tmp/pyrp"):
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
            image_bytes = musicbrainzngs.get_image_front(release_id, size="500")
        
            # Write binary file to disk
            os.makedirs(artwork_dir, exist_ok=True)
            with open(target_path, "wb") as f:
                f.write(image_bytes)
            
            print(f"Success! Artwork saved to: {target_path}")
            return target_path

        except musicbrainzngs.ResponseError as e:
            # Fires a 404 if the specific pressing doesn't have artwork uploaded yet
            print(f"No specific artwork found in the Cover Art Archive (Error {e.status_code}).")
            return None

    def _select_medium(self, media: list, disc_id: str = None, disc_number: int = None) -> dict:
        if disc_id:
            for medium in media:
                if any(disc.get("id") == disc_id for disc in medium.get("disc-list", [])):
                    return medium

        if disc_number is not None:
            for medium in media:
                if int(medium.get("position", 0)) == disc_number:
                    return medium
            raise ValueError(f"Disc {disc_number} was not found in the MusicBrainz release")

        if len(media) == 1:
            return media[0]

        raise ValueError(
            "MusicBrainz release contains multiple discs; set MusicBrainz.DiscNumber "
            "or look up the inserted disc by Disc ID"
        )

    def _parse_release(
        self,
        release: dict,
        disc_id: str = None,
        disc_number: int = None,
        artwork: str = None,
    ) -> DiscInfo:
        artist = release.get("artist-credit-phrase", "Unknown Artist")
        album = release.get("title", "Unknown Album")
        compilation = self._is_release_a_compilation(release)
        date = release.get("date", "")
        year = date.split("-")[0] if date else None

        # Try to get genre from tags
        genre = None
        if "tag-list" in release:
            # Pick the most popular tag as a proxy for genre
            tags = sorted(release["tag-list"], key=lambda x: int(x["count"]), reverse=True)
            if tags:
                genre = tags[0]["name"].title()

        # Simple mapping for common genres to ID3 numbers (subset)
        genre_map = {"Rock": 17, "Pop": 13, "Jazz": 8, "Metal": 9, "Classical": 32}
        genre_id = genre_map.get(genre, 12) if genre else 12 # Default to 12 (Other)

        tracks = []
        media = release.get("medium-list", [])
        selected_disc_number = 1
        total_discs = len(media) or 1
        if media:
            medium = self._select_medium(media, disc_id=disc_id, disc_number=disc_number)
            selected_disc_number = int(medium.get("position", 1))
            if "track-list" in medium:
                for track in medium["track-list"]:
                    number = int(track.get("number", 1))
                    title = track.get("recording", {}).get("title", "Unknown Track")
                    trackartist = track.get("recording", {}).get("artist-credit-phrase", artist)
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
