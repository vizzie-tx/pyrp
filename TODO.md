# TODO - Planned Enhancements for pyrp

This document outlines future improvements for the pyrp CD ripping pipeline.

## 1. Metadata & Aesthetics
- **ReplayGain**: Implement a post-encoding stage to calculate and write ReplayGain tags for consistent volume.
- **Interactive Selection**: Provide a CLI menu to choose between multiple matches found in the metadata database.

## 2. Audio Quality & Integrity
- **Multi-Format Encoding**: Support simultaneous encoding to multiple formats (e.g., FLAC and MP3) from a single rip.
- **AccurateRip Verification**: Expand ARver integration with richer disc-level invocation and output parsing based on real-world reports.

## 3. Robustness
- **State Persistence (Resume)**: Save progress to a temporary file to allow resuming interrupted ripping/encoding sessions.
- **Logging**: Transition from `print` statements to a structured logging framework for better troubleshooting.

## 4. User Experience
- **Rich Progress Bars**: Integrate `rich` or `tqdm` for multi-line progress tracking (track vs. disc).
- **Post-Processing Hooks**: Allow user-defined commands to run after a successful disc rip (e.g., rsync, library refresh).
