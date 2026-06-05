import random
from typing import List, Optional, Type
from . import config
from .tagger import AbstractTagger
from .types import DiscInfo
from . import taggers  # Ensure modules are loaded  # noqa: F401  # pyright: ignore[reportUnusedImport]


def taggerFactory(cfg: config.Config, info: DiscInfo, extension: Optional[str] = None) -> Optional[AbstractTagger]:
    # Check config for specific implementation
    target = cfg.get_module_target("Tagger")
    
    subclasses: List[Type[AbstractTagger]] = AbstractTagger.__subclasses__()
    
    chosen_cls: Optional[Type[AbstractTagger]] = None

    # Filter by name if specified
    if target:
        for cls in subclasses:
            if cls.__name__ == target or cls.__name__.replace("Tagger", "") == target:
                chosen_cls = cls
                break
        if not chosen_cls:
            raise ValueError(f"Tagger {target} was not found")
    
    if not chosen_cls:
        # Filter by extension if specified
        if extension:
            subclasses = [cls for cls in subclasses if cls(cfg, info).is_compatible(extension)]
        
        if subclasses:
            # Pick one randomly
            chosen_cls = random.choice(subclasses)
    
    if chosen_cls:
        instance = chosen_cls(cfg, info)
        if extension:
            if not instance.is_compatible(extension):
                raise ValueError(
                    f"Tagger {instance.__class__.__name__} does not support .{extension} files"
                )
            instance.set_extension(extension)
        return instance
        
    return None
