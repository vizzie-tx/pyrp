import pkgutil
import importlib

__all__ = []
for loader, module_name, is_pkg in pkgutil.walk_packages(__path__):
    __all__.append(module_name)  # pyright: ignore[reportUnsupportedDunderAll, reportUnknownMemberType]
    try:
        _ = importlib.import_module(f".{module_name}", __package__)
    except ModuleNotFoundError:
        pass
