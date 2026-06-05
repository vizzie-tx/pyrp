# encoder.py
from . import command
from . import config
from .progress import ProgressEvent
from .types import DiscInfo, TrackInfo
from typing import Callable, Optional, override


class AbstractEncoder(command.Command):
    def __init__(self, cfg: config.Config, info: DiscInfo | None):
        super().__init__(cfg, info)
        self._type: Optional[str] = "Encoder"
        self._extension: str = ""

    def name(self):
        return self.__class__.__name__

    def get_extension(self) -> str:
        return self._extension

    @override
    def output_path(self, track: Optional[int] = None) -> Optional[str]:
        return self._output_path_from_template(self._cfg.get("EncTemplate"), track)

    @override
    def run_track(
        self,
        track: TrackInfo,
        emit_progress: Optional[Callable[[ProgressEvent], None]] = None,
    ) -> command.CommandResult:
        return self.execute(
            track=track.number,
            stage="encode",
            label=track.title,
            emit_progress=emit_progress,
        )


# end encoder.py
