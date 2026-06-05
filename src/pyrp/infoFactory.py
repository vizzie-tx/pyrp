import random
from typing import List, Optional, Type
from . import config
from .info import AbstractInfo
from . import infos  # Ensure modules are loaded  # pyright: ignore[reportUnusedImport]  # noqa: F401


def infoFactory(cfg: config.Config) -> Optional[AbstractInfo]:
    # Check config for specific implementation
    target = cfg.get_module_target("Info")
    
    subclasses: List[Type[AbstractInfo]] = AbstractInfo.__subclasses__()
    
    # Filter by name if specified
    if target:
        for cls in subclasses:
            if cls.__name__ == target or cls.__name__.replace("Info", "") == target:
                return cls(cfg)
    
    if not subclasses:
        return None
        
    # Pick one randomly
    chosen_cls = random.choice(subclasses)
    return chosen_cls(cfg)
