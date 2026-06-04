#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# info.py
from __future__ import annotations

import pprint

from typing import TYPE_CHECKING, Optional
from . import config

__all__ = ["AbstractInfo"]

if TYPE_CHECKING:
    from .types import DiscInfo

try:
    import discid
except ModuleNotFoundError:
    discid = None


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
