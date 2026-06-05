#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from typing import Optional


class TrackInfo:
    def __init__(self, number: int, title: str, artist: str):
        self.number: int = number
        self.title: str = title
        self.artist: str = artist

    def to_dict(self) -> dict[str, object]:
        return {"number": self.number, "title": self.title, "artist": self.artist}


class DiscInfo:
    def __init__(
        self,
        artist: str,
        album: str,
        compilation: bool,
        tracks: list[TrackInfo],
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
        self.tracks: list[TrackInfo] = tracks
        self.year: Optional[str] = year
        self.genre: Optional[str] = genre
        self.genre_id: Optional[int] = genre_id
        self.disc_number: int = disc_number
        self.total_discs: int = total_discs
        self.artwork: Optional[str] = artwork

    def to_dict(self) -> dict[str, object]:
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
