"""Pure functions that turn download options into a yt-dlp argv, and back into text.

The GUI, "Show command" and command mode all go through this module, so what the user
sees is always what runs.
"""

import math
import re
import shlex
from collections.abc import Sequence
from pathlib import Path

from easy_ytdlp.core import paths, progress
from easy_ytdlp.core.options import (
    LOSSLESS_AUDIO_FORMATS,
    DownloadOptions,
    Mode,
    Organize,
    SponsorBlock,
    format_hms,
    parse_time,
)

DISPLAY_EXE = "yt-dlp"
MASK = "********"

# Options whose value must never be shown or stored in clear text.
SECRET_OPTIONS = {
    "--cookies",
    "-p",
    "--password",
    "-u",
    "--username",
    "--video-password",
    "--ap-password",
    "--ap-username",
    "--client-certificate-password",
}
SECRET_HEADERS = ("cookie:", "authorization:")

# yt-dlp sanitizes "/" inside field values, so folders are literal "/" between fields.
# A missing playlist title falls back to "." (the folder itself): an empty first
# segment would turn the path into an absolute one.
_ORGANIZE_PREFIX = {
    Organize.NONE: "",
    Organize.UPLOADER: "%(uploader,channel|Unknown)s/",
    Organize.PLAYLIST: "%(playlist_title|.)s/",
    Organize.UPLOADER_PLAYLIST: "%(uploader,channel|Unknown)s/%(playlist_title|.)s/",
}


class ManualCommandError(ValueError):
    """The manual argument string cannot be split into arguments."""


_EXT_SUFFIX = re.compile(r"\.%\(ext\)s$")

# ffmpeg output arguments for a precise cut: the video is re-encoded so the clip starts on
# a frame of its own instead of the keyframe before it. No -r: the frame rate is kept.
_PRECISE_CUT_H264 = "-c:v libx264 -crf 16 -preset medium -pix_fmt yuv420p -c:a aac -b:a 192k"
_PRECISE_CUT_ENCODERS = {
    "mp4": _PRECISE_CUT_H264,
    "mkv": _PRECISE_CUT_H264,
    "webm": (
        "-c:v libvpx-vp9 -crf 31 -b:v 0 -row-mt 1 -deadline good -cpu-used 4"
        " -pix_fmt yuv420p -c:a libopus -b:a 160k"
    ),
}
# Audio mode: ffmpeg keeps the container's default encoder (Opus for webm, AAC for m4a);
# -x converts the result afterwards. -vn skips the video of a "b" fallback format.
_PRECISE_CUT_AUDIO = "-vn -b:a 192k"


def output_template(options: DownloadOptions) -> str:
    """Template passed to ``-o``, including the folder-organization prefix.

    A clip gets its range in the name ("... [clip 00.01.30-00.02.45].mp4"), so it never
    takes the name of the whole video or of a clip of another range.
    """
    template = options.output.template.strip() or "%(title)s [%(id)s].%(ext)s"
    clip = clip_range(options)
    if clip is not None:
        start, end = clip
        end_text = format_hms(end).replace(":", ".") if end is not None else "end"
        suffix = f" [clip {format_hms(start).replace(':', '.')}-{end_text}]"
        match = _EXT_SUFFIX.search(template)
        if match:
            template = template[: match.start()] + suffix + template[match.start() :]
        else:
            template += suffix
    return _ORGANIZE_PREFIX[options.output.organize] + template


def _format_args(options: DownloadOptions) -> list[str]:
    if options.mode == Mode.SUBTITLES:
        return ["--skip-download"]

    if options.mode == Mode.AUDIO:
        audio = options.audio
        args = ["-f", "ba/b", "-x"]
        if audio.format != "best":
            args += ["--audio-format", audio.format]
            if audio.format not in LOSSLESS_AUDIO_FORMATS:
                quality = "0" if audio.bitrate == "best" else f"{audio.bitrate}K"
                args += ["--audio-quality", quality]
        return args

    fmt = options.format
    if fmt.quality == "best":
        selector = "bv*+ba/b"
    else:
        selector = f"bv*[height<={fmt.quality}]+ba/b[height<={fmt.quality}]/bv*+ba/b"
    args = ["-f", selector]
    if fmt.container == "mp4":
        args += ["-S", "res,ext:mp4:m4a"]
    elif fmt.container == "webm":
        args += ["-S", "res,ext:webm:webm"]
    args += ["--merge-output-format", fmt.container]
    return args


def _subtitle_args(options: DownloadOptions) -> list[str]:
    subs = options.subtitles
    if options.mode != Mode.SUBTITLES and not subs.enabled:
        return []
    languages = ",".join(lang.strip() for lang in subs.languages if lang.strip())
    embed = options.mode == Mode.VIDEO and subs.embed
    # --embed-subs implies writing them; an explicit --write-subs would keep the files.
    args = ["--embed-subs"] if embed else ["--write-subs"]
    if subs.auto_generated:
        args.append("--write-auto-subs")
    args += ["--sub-langs", languages or "en"]
    if not embed:
        args += ["--convert-subs", subs.format]
    return args


def clip_range(options: DownloadOptions) -> tuple[int, int | None] | None:
    """The clip as whole seconds (start, end or None for "to the end"), or None when
    nothing is cut: clip off, Subtitles mode, invalid times or the whole media."""
    clip = options.clip
    if not clip.enabled or options.mode == Mode.SUBTITLES:
        return None
    start = parse_time(clip.start) if clip.start.strip() else 0.0
    end = parse_time(clip.end) if clip.end.strip() else None
    if start is None or (clip.end.strip() and end is None):
        return None
    if math.floor(start) == 0 and end is None:
        return None  # from the beginning to the end: the whole media, nothing to cut
    # Whole seconds; older presets may hold fractions, so round outwards to keep them.
    return math.floor(start), math.ceil(end) if end is not None else None


def _clip_args(options: DownloadOptions) -> list[str]:
    clip = clip_range(options)
    if clip is None:
        return []
    start, end = clip
    end_text = format_hms(end) if end is not None else "inf"
    args = ["--download-sections", f"*{format_hms(start)}-{end_text}"]
    if options.clip.precise_cut:
        # yt-dlp cuts sections with ffmpeg; --force-keyframes-at-cuts drops its "-c copy"
        # and the downloader arguments choose the encoders. Audio needs it too: copied
        # webm audio starts at the cue point before the cut, seconds early.
        encoders = (
            _PRECISE_CUT_AUDIO
            if options.mode == Mode.AUDIO
            else _PRECISE_CUT_ENCODERS[options.format.container]
        )
        args += ["--force-keyframes-at-cuts", "--downloader-args", f"ffmpeg_o:{encoders}"]
    # The clip name holds its range; downloading the same range again (say, now with a
    # precise cut) must replace the old file instead of being skipped as already there.
    args.append("--force-overwrites")
    return args


def _advanced_args(options: DownloadOptions, archive_file: Path | None) -> list[str]:
    adv = options.advanced
    args: list[str] = []
    if adv.cookies_browser:
        args += ["--cookies-from-browser", adv.cookies_browser]
    if options.mode != Mode.SUBTITLES:
        if adv.embed_metadata:
            args.append("--embed-metadata")
        if adv.embed_thumbnail:
            args.append("--embed-thumbnail")
        if adv.embed_chapters and options.mode == Mode.VIDEO:
            args.append("--embed-chapters")
        if adv.sponsorblock != SponsorBlock.OFF and adv.sponsorblock_categories:
            flag = (
                "--sponsorblock-remove"
                if adv.sponsorblock == SponsorBlock.REMOVE
                else "--sponsorblock-mark"
            )
            args += [flag, ",".join(adv.sponsorblock_categories)]
    if adv.rate_limit.strip():
        args += ["-r", adv.rate_limit.strip()]
    if adv.use_archive and archive_file is not None:
        args += ["--download-archive", str(archive_file)]
    return args


def build(
    options: DownloadOptions,
    urls: Sequence[str],
    *,
    ytdlp: Path | None = None,
    playlist_items: str = "",
    archive_file: Path | None = None,
) -> list[str]:
    """Build the full argv for a download. URLs always go after ``--``."""
    argv = [str(ytdlp or paths.ytdlp_exe()), *progress.MACHINE_FLAGS]
    argv += _format_args(options)
    argv += _subtitle_args(options)
    argv += _clip_args(options)
    folder = options.output.folder.strip() or str(paths.default_download_dir())
    argv += ["-P", folder, "-o", output_template(options)]
    if playlist_items.strip():
        argv += ["-I", playlist_items.strip()]
    argv += _advanced_args(options, archive_file)
    if options.advanced.extra_args.strip():
        argv += split_arguments(options.advanced.extra_args)
    argv += ["--", *urls]
    return argv


def user_args(argv: Sequence[str]) -> list[str]:
    """Strip the executable and the machine flags, leaving what the user would type."""
    args = list(argv[1:])
    flags = progress.MACHINE_FLAGS
    if args[: len(flags)] == flags:
        args = args[len(flags) :]
    return args


def mask_secrets(args: Sequence[str]) -> list[str]:
    masked: list[str] = []
    hide_next = False
    for arg in args:
        if hide_next:
            masked.append(MASK)
            hide_next = False
            continue
        name, eq, _value = arg.partition("=")
        if name in SECRET_OPTIONS and arg.startswith("--") and eq:
            masked.append(f"{name}={MASK}")
        elif arg in SECRET_OPTIONS:
            masked.append(arg)
            hide_next = True
        elif masked and masked[-1] == "--add-header" and arg.lower().startswith(SECRET_HEADERS):
            masked.append(arg.split(":", 1)[0] + ":" + MASK)
        else:
            masked.append(arg)
    return masked


# Characters that neither PowerShell nor cmd treat specially in a bare argument.
_BARE_ARG = re.compile(r"[A-Za-z0-9_\-+./:\\=]+")


def shell_quote(arg: str) -> str:
    """Quote one argument so it pastes the same into PowerShell and cmd.

    Bare text is limited to characters both shells leave alone; anything else, such as
    ``%(ext)s`` (a PowerShell subexpression), ``,`` (an array), ``|``, ``<`` or ``&``, is
    wrapped in double quotes. Limit: PowerShell still expands ``$`` and backticks inside
    double quotes; the arguments the app generates never contain them.
    """
    if _BARE_ARG.fullmatch(arg) and not arg.startswith("@"):
        return arg
    # Windows argument parsing: an inner quote becomes \" and the backslashes before it,
    # or before the closing quote, are doubled. cmd passes this through as is; PowerShell
    # only copes with inner quotes from 7.3 on.
    escaped = re.sub(r'(\\*)"', r'\1\1\\"', arg)
    escaped = re.sub(r"(\\+)$", r"\1\1", escaped)
    return f'"{escaped}"'


def to_display(argv: Sequence[str], *, include_machine_flags: bool = False) -> str:
    """Render an argv as a copyable command line with secrets masked."""
    args = list(argv[1:]) if include_machine_flags else user_args(argv)
    return " ".join(shell_quote(arg) for arg in [DISPLAY_EXE, *mask_secrets(args)])


def split_arguments(text: str) -> list[str]:
    """Split a command line typed by the user. Backslashes are literal (Windows paths)."""
    lexer = shlex.shlex(text, posix=True)
    lexer.whitespace_split = True
    lexer.escape = ""
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError as exc:
        raise ManualCommandError(str(exc)) from exc


def parse_manual(text: str, *, ytdlp: Path | None = None) -> list[str]:
    """Turn a manual command into a runnable argv with the progress flags the app needs."""
    args = split_arguments(text)
    if args and Path(args[0]).name.lower() in {"yt-dlp", "yt-dlp.exe"}:
        args = args[1:]
    if not args:
        raise ManualCommandError("no arguments")
    return [str(ytdlp or paths.ytdlp_exe()), *progress.MACHINE_FLAGS, *args]


def manual_argv(
    text: str, *, url: str = "", folder: str = "", ytdlp: Path | None = None
) -> list[str]:
    """Command-mode argv: the folder goes before the user's arguments (so their own ``-P``
    wins) and the optional URL goes last, after ``--``."""
    argv = parse_manual(text, ytdlp=ytdlp)
    head, user = argv[: 1 + len(progress.MACHINE_FLAGS)], argv[1 + len(progress.MACHINE_FLAGS) :]
    if folder.strip():
        head += ["-P", folder.strip()]
    tail = ["--", url.strip()] if url.strip() else []
    return [*head, *user, *tail]
