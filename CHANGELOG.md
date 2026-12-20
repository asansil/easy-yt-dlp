# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Versions use the Python spelling (`2.0.0b1`); release tags use `v2.0.0-beta.1`.

## [Unreleased]

## [2.2.0] - 2026-12-20

Precise clips with their own file names, clearer file name buttons and new icons.

### Changed

- Clips are cut precisely by default: the clip starts and ends exactly at the chosen times. The cut re-encodes the video (H.264 and AAC for MP4 and MKV, VP9 and Opus for WebM) and keeps its frame rate. Audio clips are re-encoded at the cut too. Presets and options saved before this version also get the precise cut.
- Without the precise cut, the Clip section warns that the clip can start a few seconds early and play out of sync in some players.
- A new "Clip range" button in File name and folders inserts the clip range at the cursor, for example `Title [clip 00.03.33-00.03.45].mp4`. It is available only when a clip is enabled, and the range is left out of the name of a download without a clip. Downloading a clip again replaces the file with its name.
- The file name buttons are now rounded chips with readable names (Title, Upload date, Position in playlist...), grouped into Video, Channel, Playlist and Clip. They wrap onto new lines in a narrow window instead of being cut off.
- New app and installer icons: a download sign shaped like a turned terminal prompt, on a dark rounded tile; the installer adds a CD. The icon is drawn larger in the taskbar and title bar, where it is small, so it stays easy to read.

### Fixed

- A precise clip no longer keeps an earlier download with the same name: yt-dlp skipped it as "already downloaded", so the old clip without the precise cut, or even the whole video, was left in its place. The reverse case is fixed too: a whole video no longer takes the name of an earlier clip.

## [2.1.0] - 2026-11-21

Easier clip times, and a copied command that pastes into PowerShell and cmd.

### Changed

- Clip times are typed into `HH:MM:SS` fields with the ":" already in place. The cursor moves on from hours to minutes to seconds as you type, and a first digit from 6 to 9 in the minutes or seconds counts as `06` to `09`. Up and Down change the part under the cursor, and pasted times such as `1:30` are converted. "To the end" replaces an empty end time. For an analyzed video, the times are limited to its length and the clip length is shown.
- Clip sections are passed to yt-dlp as `HH:MM:SS` (for example `--download-sections "*00:01:30-00:02:45"`), easier to read in the command.
- A clip from 00:00:00 to the end adds no `--download-sections` (nor `--force-keyframes-at-cuts`): the whole media is downloaded without cutting it.

### Fixed

- The copied command now works when pasted into PowerShell or cmd. Arguments such as `%(ext)s`, `res,ext:mp4:m4a`, `<=` or `|` are now quoted.
- "Show command" no longer shrinks to a single line when the window is not maximized: it grows with the command (up to 10 lines) and the page scrolls instead.

## [2.0.0] - 2026-10-23

Easy yt-dlp 2: a desktop app that replaces the 1.x console menu.

### Added

- Graphical interface in English and Spanish, with light and dark themes that follow Windows.
- Downloads of videos, audio, playlists and channels (choose which items), subtitles (languages, auto-generated, embedded or separate files) and clips (a time range only).
- Quality, container, audio format and bitrate choices; file-name templates with a live preview and subfolders per uploader or playlist.
- Download queue with parallel downloads, progress, speed, time left, cancel, retry and logs.
- History of downloads with search, "download again" and "open folder".
- Presets: six built-in ones, plus your own; choose a default.
- Advanced options: cookies from the browser, embedded metadata, thumbnails and chapters, SponsorBlock, rate limit, download archive and extra yt-dlp arguments.
- "Show command" displays the exact yt-dlp command; the Command page runs any yt-dlp arguments.
- One installer (no administrator rights) with an optional PATH entry for yt-dlp and FFmpeg, and an uninstaller that can keep or remove your data.
- First-run setup that downloads yt-dlp, FFmpeg and deno (the JavaScript runtime yt-dlp needs for YouTube), all verified with SHA-256.
- Automatic daily updates of the tools, and in-app updates of Easy yt-dlp itself (optional beta channel).

### Changed

- The 1.x console menu and the separate installer executable are replaced by the app. Easy yt-dlp 2 offers to remove the 1.x tools folder (`%USERPROFILE%\.ytdlp_env`) and its PATH entry.
- Tools now live in `%LOCALAPPDATA%\EasyYtDlp\bin`.

### Removed

- The 1.x scripts. Version 1.0.1 remains available from its release page.

[Unreleased]: https://github.com/asansil/easy-yt-dlp/compare/v2.2.0...HEAD
[2.2.0]: https://github.com/asansil/easy-yt-dlp/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/asansil/easy-yt-dlp/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/asansil/easy-yt-dlp/compare/v1.0.1...v2.0.0
