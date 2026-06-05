# Pyrp

Pyrp is a configurable CD ripping pipeline for building a tagged music library
from an audio CD. It reads disc metadata, rips each track to WAV, encodes the
WAV to a chosen audio format, writes metadata tags, and can optionally verify
the ripped WAVs before encoding.

The project is organized around replaceable backends for each stage:

- **Info**: reads album and track metadata, currently through MusicBrainz.
- **Ripper**: extracts WAV audio, currently through `cdparanoia`.
- **Encoder**: converts WAV files, currently through `fdkaac` or `lame`.
- **Tagger**: writes metadata, currently through AtomicParsley, eyeD3, or
  `id3v2`.
- **Verifier**: checks ripped WAVs, currently through local checksums, ARver, or
  a test stub.

## Status

Pyrp is usable, but it is still a small, config-file-driven tool rather than a
polished command-line application. The current entry point reads configuration
from `~/.pyrprc` and runs the full pipeline:

```sh
uv run pyrp
```

The sample configuration in `pyrprc.example` is the best reference for all
available options.

## Requirements

Pyrp is packaged with a `src/` layout and uses `pyproject.toml` plus `uv.lock`
as the primary project configuration. It requires Python 3.12 or newer.

Install the Python and development dependencies:

```sh
uv sync --dev
```

You also need the external command-line tools for the backends you enable. For
example:

- `cdparanoia` for ripping.
- `fdkaac` for AAC/M4A encoding.
- `lame` for MP3 encoding.
- `AtomicParsley` for M4A tagging.
- `eyeD3` or `id3v2` for MP3 tagging.
- `arver` if using AccurateRip verification.

## Configuration

Create a personal config file:

```sh
cp pyrprc.example ~/.pyrprc
```

Then edit `~/.pyrprc` for your preferred tools and output paths.

A minimal M4A setup looks like this:

```ini
Info=MusicBrainz
Ripper=Cdparanoia
Encoder=Fdk
Tagger=AtomicParsley

OutputBaseDirectory=~/Music
WavTemplate=%A/%d/%n - %t.wav
EncTemplate=%A/%d/%n - %t.%x
```

A minimal MP3 setup looks like this:

```ini
Info=MusicBrainz
Ripper=Cdparanoia
Encoder=Lame
Tagger=EyeD3
```

Boolean options accept values such as `1`, `0`, `true`, `false`, `yes`, `no`,
`on`, and `off`.

## Output Templates

`WavTemplate` and `EncTemplate` control where files are written. Relative paths
are rooted under `OutputBaseDirectory`. Absolute paths are used as-is.

Supported placeholders:

- `%A`: album artist
- `%a`: track artist
- `%d`: album title
- `%t`: track title
- `%n`: track number
- `%N`: total track count
- `%D`: disc number
- `%M`: total disc count
- `%y`: release year
- `%g`: genre
- `%G`: genre ID
- `%x`: encoded file extension

Path components are sanitized for portable filenames.

## MusicBrainz

By default, Pyrp tries to read the inserted disc's table of contents and look it
up in MusicBrainz. You can force specific metadata when needed:

```ini
MusicBrainz.ReleaseID=release-mbid
MusicBrainz.DiscID=disc-id
MusicBrainz.DiscNumber=1
```

If no disc ID can be read, Pyrp can search by configured artist and album:

```ini
Artist=Album Artist
Album=Album Title
```

For multi-disc releases, set `MusicBrainz.DiscNumber` unless the inserted disc
can be matched by disc ID.

## Verification

Rip verification is optional:

```ini
VerifyRips=1
Verifier=LocalChecksum
ReuseVerifiedWavs=1
RequireVerifiedRips=0
```

`LocalChecksum` records a PCM checksum next to each WAV as
`.pyrp-verify.json`. On later runs, matching WAVs can skip the physical rip
stage and continue directly to encode/tag.

`ARver` checks WAVs against AccurateRip through the `arver` command:

```ini
VerifyRips=1
Verifier=ARver
Verifier.Command=arver
Verifier.Args=
```

When `RequireVerifiedRips=1`, Pyrp will skip encode/tag for tracks whose rip
cannot be accepted by the selected verifier.

## Diagnostics and Progress

Pyrp hides routine command output by default and prints recent command output
when a backend fails:

```ini
VerboseCommands=0
DiagnosticTailLines=40
ProgressUpdateInterval=0.5
```

Set `VerboseCommands=1` to stream full backend output.

## Project Layout

- `src/pyrp/`: package source for the pipeline, configuration, command
  execution, and progress reporting.
- `src/pyrp/infos/`: metadata backends.
- `src/pyrp/rippers/`: WAV extraction backends.
- `src/pyrp/encoders/`: audio encoding backends.
- `src/pyrp/taggers/`: metadata tagging backends.
- `src/pyrp/verifiers/`: WAV verification backends.
- `tests/`: pytest coverage for configuration, metadata selection, diagnostics,
  progress, and verification behavior.
- `typings/`: local third-party stubs used by basedpyright.

## Development

Run tests with:

```sh
uv run pytest
```

Run static type checking with:

```sh
uv run basedpyright
```

The pytest suite is currently the passing validation target. The basedpyright
configuration exists, but the full `uv run basedpyright` check is not yet clean;
current errors are concentrated in test doubles and local third-party stubs,
with additional warnings around verifier and command/output boundaries.

## Roadmap

Planned improvements include:

- A proper CLI with config selection, dry-run, and backend discovery.
- Output-format-driven backend resolution instead of direct stage selection.
- Format-scoped backend weights, so a multi-format backend like `ffmpeg` can be
  preferred for one format and treated as a fallback for another.
- Interactive MusicBrainz release selection when multiple matches are found.
- Persisted run state for resume/status support.
- Disc-level summary reports after a run.
