#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# info.py

import pprint

from typing import List, Dict, Any, Optional
from . import config

try:
    import discid
except ModuleNotFoundError:
    discid = None


class TrackInfo:
    def __init__(self, number: int, title: str, artist: str):
        self.number: int = number
        self.title: str = title
        self.artist: str = artist

    def to_dict(self) -> Dict[str, Any]:
        return {"number": self.number, "title": self.title, "artist": self.artist}


class DiscInfo:
    def __init__(
        self,
        artist: str,
        album: str,
        compilation: bool,
        tracks: List[TrackInfo],
        year: Optional[str] = None,
        genre: Optional[str] = None,
        genre_id: Optional[int] = None,
        disc_number: int = 1,
        total_discs: int = 1,
        artwork: Optional[str] = None,
    ):
        self.artist: str = artist
        self.album: str = album
        self.compilation: bool = compilation
        self.tracks: List[TrackInfo] = tracks
        self.year: Optional[str] = year
        self.genre: Optional[str] = genre
        self.genre_id: Optional[int] = genre_id
        self.disc_number: int = disc_number
        self.total_discs: int = total_discs
        self.artwork: Optional[str] = artwork

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artist": self.artist,
            "album": self.album,
            "year": self.year,
            "genre": self.genre,
            "genre_id": self.genre_id,
            "disc_number": self.disc_number,
            "total_discs": self.total_discs,
            "artwork": self.artwork,
            "tracks": [t.to_dict() for t in self.tracks],
        }


class AbstractInfo:
    def __init__(self, cfg: config.Config):
        self._cfg: config.Config = cfg

    def read_toc(self) -> Optional[str]:
        device: str = str(self._cfg.get("Device")) if "Device" in self._cfg else "/dev/cdrom"
        if discid is None:
            print("Warning: Could not read CD TOC because python-discid is not installed.")
            return None
        try:
            disc = discid.read(device)
            pprint.pp(disc.toc_string)
            return disc.id
        except discid.DiscError as e:
            print(f"Warning: Could not read CD TOC from {device}: {e}")
            return None
        except Exception as e:
            print(f"Warning: Unexpected error reading CD TOC: {e}")
            return None

    def get_info(self) -> DiscInfo:
        raise NotImplementedError("Subclasses must implement get_info")
