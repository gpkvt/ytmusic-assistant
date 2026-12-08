# Changelog

## Unreleased

- Warn before playlist downloads use the default artist/album layout and central M3U8 directory; remind users of `--playlist-directory` without changing the existing default. Include previews and non-interactive downloads.
- Recognize full-library playlist listing commands directly, without local AI; retrieve all pages, preserve same-name entries, display a total count and handle malformed responses safely. Add mocked regression tests.
- Print a compact end-of-download summary with unique-file outcomes, partial data, observed retries, staged recovery, unavailable tracks and sanitized failure categories. Save private local retry recipes for incomplete or interrupted confirmed runs, replay affected catalogue targets with saved format/options, and reuse existing valid audio. Add mocked regression tests.
- Describe the backend, server, model, authentication and timeout options in CLI help, without changing option behavior.
- Discover current-user Chrome, Chromium, Firefox, Vivaldi and Mullvad Browser cookie-store locations during installation, without reading cookie contents. Offer optional interactive request-header setup, preserving existing authentication; add discovery-only and skip options and mocked tests.
- Refresh README quick start and navigation, clarify offline Spotify Account data imports and merge behavior, document all Makefile targets, local runtime paths and quota-blocked CI validation.
- Add a Makefile for installation, updates, installer previews, local syntax checks, regression tests and cache cleanup. Reuse the existing installer and support Python, model and build-job overrides.
- Import Spotify Account data ZIP archives, directories and playlist JSON without Spotify API access. List playlists offline, preview or import one or all playlists, prefer matching album metadata and preserve intentional repeats. Merge into existing uniquely named editable playlists without overwriting, renaming or changing visibility; allow private-source merges into private or unlisted destinations.
- Identify the Spotify API operation that failed and recognize safe authorization, permission and quota error categories without exposing credentials or raw responses; add mocked regression coverage.
- Add an automated per-user Linux installer for system packages, Python dependencies, a compatible JavaScript runtime, llama.cpp and verified Qwen GGUF models. Include a dry-run, existing-model reuse and configuration preservation.
- Import authorized Spotify playlists by exact library name, including private and collaborative playlists; keep private or unknown-visibility sources private on YouTube Music. Improve read-only authorization diagnostics and add mocked regression coverage.
- Fix missing playlist write verification after creation and themed append. Read back the playlist, check ordered contents for new playlists and requested track presence for additions, and report uncertain writes without retrying. Add mocked regression tests for successful, partial, malformed and cancelled operations.
- Synchronize README with the current command-line options, local model backends, playlist imports (M3U/M3U8/CSV/Spotify), ranked album selection, audio format settings, local caches, download progress and installation/update procedures. Document the existing playlist-write verification limitation.
- Initial repository import of the existing YouTube Music Assistant.
