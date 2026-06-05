import random
from typing import Any, List, Optional, Type

from . import config
from .verifier import AbstractVerifier
from . import verifiers  # Ensure modules are loaded


def verifierFactory(cfg: config.Config, info: Any) -> Optional[AbstractVerifier]:
    target = cfg.get_module_target("Verifier")
    subclasses: List[Type[AbstractVerifier]] = AbstractVerifier.__subclasses__()

    if target:
        for cls in subclasses:
            if cls.__name__ == target or cls.__name__.replace("Verifier", "") == target:
                return cls(cfg, info)
        raise ValueError(f"Verifier {target} was not found")

    if not subclasses:
        return None

    return random.choice(subclasses)(cfg, info)
