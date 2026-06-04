#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from dataclasses import dataclass
from typing import Any, Optional

from . import config


@dataclass(frozen=True)
class VerificationResult:
    status: str
    confidence: Optional[int] = None
    message: str = ""
    checksum: Optional[str] = None

    def verified(self) -> bool:
        return self.status == "verified"

    def acceptable(self) -> bool:
        return self.status in ("verified", "recorded")


class AbstractVerifier:
    def __init__(self, cfg: config.Config, info: Any):
        self._cfg = cfg
        self._info = info

    def verify(self, wav_path: str, track: Any) -> VerificationResult:
        raise NotImplementedError("Subclasses must implement verify")
