#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import pprint
from typing import Union, Optional, Dict

def _default_output_base_directory() -> str:
    return os.environ.get(
        "XDG_MUSIC_PATH",
        os.path.join(os.environ.get("HOME", ""), "Music"),
    )


DEFAULTS = {
    "OutputBaseDirectory": None,
    "WavTemplate": "%A/%d/%n - %t.wav",
    "EncTemplate": "%A/%d/%n - %t.%x",
    "PadTrackNumbers": "1",
    "VerboseCommands": "0",
    "DiagnosticTailLines": "40",
    "ProgressUpdateInterval": "0.5",
    "VerifyRips": "0",
    "Verifier": "LocalChecksum",
    "ReuseVerifiedWavs": "1",
    "RequireVerifiedRips": "0",
}


class Config:
    def __init__(self, configpath: Optional[str] = None) -> None:
        self.configpath: Optional[str] = configpath
        self.config: Dict[str, Union[str, int]] = {}

        self.configpath = os.path.expanduser("~/.pyrprc")
        if configpath is not None:
            self.configpath = os.path.expanduser(configpath)

        # Load DEFAULTS
        for key in DEFAULTS:
            if key == "OutputBaseDirectory":
                self.config[key] = _default_output_base_directory()
            elif (default := DEFAULTS[key]) is not None:
                self.config[key] = default

        try:
            with open(self.configpath, "r") as file:
                for line in file:
                    content = line.lstrip()
                    if not content or content.startswith("#"):
                        continue
                    if "=" not in line:
                        continue
                    key, val = line.split("=", 1)
                    self.config[key.strip()] = val.strip()
        except FileNotFoundError:
            # No config file found, it's OK, we'll just use defaults
            pass

    def __contains__(self, key: str) -> bool:
        return key in self.config

    def set(self, key: str, value: Union[str, int]) -> None:
        self.config[key] = value

    def get(self, key: str) -> Union[str, int]:
        return self.config[key]

    def get_module_target(self, module_name: str) -> Optional[str]:
        # First check for direct "ModuleName" key (e.g., Encoder=Lame)
        if module_name in self.config:
            return str(self.config[module_name])

        # Then check for "ModuleName.XXX" keys (e.g., Encoder.Lame=1)
        for key, val in self.config.items():
            if key.startswith(f"{module_name}."):
                if str(val).lower() in ("1", "true", "yes", "on"):
                    parts = key.split(".")
                    # Ensure it's exactly ModuleName.Implementation
                    if len(parts) == 2:
                        return parts[1]
        return None

    def dump(self) -> None:
        pprint.pp(self.config)


if __name__ == "__main__":
    c = Config()
    c.dump()

    print("================")

    c2 = Config("~/.perprc")
    c2.dump()
