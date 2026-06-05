import random
from typing import List, Optional, Type
from . import config
from .ripper import AbstractRipper
from .types import DiscInfo
from . import rippers  # Ensure modules are loaded  # noqa: F401  # pyright: ignore[reportUnusedImport]


def ripperFactory(cfg: config.Config, info: DiscInfo) -> Optional[AbstractRipper]:
    # Check config for specific implementation
    target = cfg.get_module_target("Ripper")
    
    subclasses: List[Type[AbstractRipper]] = AbstractRipper.__subclasses__()
    
    # Filter by name if specified
    if target:
        for cls in subclasses:
            if cls.__name__ == target or cls.__name__.replace("Ripper", "") == target:
                return cls(cfg, info)
    
    if not subclasses:
        return None
        
    # Pick one randomly
    chosen_cls = random.choice(subclasses)
    return chosen_cls(cfg, info)
