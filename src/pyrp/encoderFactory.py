import random
from typing import List, Optional, Type

from .types import DiscInfo
from . import config
from .encoder import AbstractEncoder
# Ensure encoders are imported for enumeration
from . import encoders  # pyright: ignore[reportUnusedImport] # noqa: F401


def encoderFactory(cfg: config.Config, info: DiscInfo, extension: Optional[str] = None) -> Optional[AbstractEncoder]:
    # Check config for specific implementation
    target = cfg.get_module_target("Encoder")
    
    subclasses: List[Type[AbstractEncoder]] = AbstractEncoder.__subclasses__()
    
    # Filter by name if specified
    if target:
        for cls in subclasses:
            if cls.__name__ == target or cls.__name__.replace("Encoder", "") == target:
                return cls(cfg, info)
    
    # Filter by extension if specified
    if extension:
        subclasses = [cls for cls in subclasses if cls(cfg, info).get_extension().lower() == extension.lower()]
    
    if not subclasses:
        return None
        
    # Pick one randomly
    chosen_cls = random.choice(subclasses)
    return chosen_cls(cfg, info)
