# Troubleshooting

## Troubleshooting

### Authentication failed

Refresh the browser headers:

```bash
cd ~/.config/ytmusic-assistant

~/.local/share/ytmusic-assistant/venv/bin/ytmusicapi browser
```

Copy headers from a new authenticated YouTube Music request.

Check that the intended Google account is active.

### No cookies found in Mullvad Browser

Private browsing sessions may not have a usable persistent cookie database.

Use the authenticated request-header import procedure instead of relying on browser-cookie extraction.

### Sign in to confirm your age

The assistant attempts an authenticated retry when appropriate.

If this fails, verify that:

- The Google account can access the content in the browser.
- The imported session is current.
- The authentication file contains valid cookies.

### JavaScript runtime missing

Check for supported runtimes, including the installer's local binary directory:

```bash
export PATH="$HOME/.local/share/ytmusic-assistant/bin:$PATH"
command -v node || true
command -v nodejs || true
command -v deno || true
node --version 2>/dev/null || true
deno --version 2>/dev/null || true
```

The downloader requires Node.js 22+ or Deno 2.3+. Rerun the installer if neither is available; an older distribution Node.js package may not be sufficient.

Check the yt-dlp documentation for supported runtime versions:

https://github.com/yt-dlp/yt-dlp/wiki/EJS

### Model cannot be started

Verify the model path:

```bash
cat ~/.config/ytmusic-assistant/model-path
```

Verify the model is readable:

```bash
ls -lh "$(cat ~/.config/ytmusic-assistant/model-path)"
```

Check llama.cpp:

```bash
llama server --help
llama cli --help
```

If the machine runs out of memory, select a smaller quantized model.

### Invalid JSON returned by the model

Smaller models may produce invalid structured output for complex requests.

Try:

- Using a larger model.
- Reducing the number of requested songs.
- Splitting complex requests into smaller commands.
- Using a more explicit playlist description.

### MusicBrainz returns HTTP 503

MusicBrainz may be temporarily unavailable or rejecting requests.

The assistant should fall back immediately without blocking retries.

The download operation can continue using cached genres, configured Last.fm community tags or local classification. See [Last.fm genre cache](library.md#lastfm-genre-cache).

### Last.fm access fails

Check your API eligibility, username, key and private configuration permissions without printing credentials. Since December 1, 2026, live history and genre reads require Pro for the API key owner unless separately authorized (API error 33). If history is unavailable, supply a local CSV with `--lastfm-file`. Cache warming and fresh community tag lookups still require Last.fm API access; existing cached evidence is reusable. Avoid repeated requests while rate limited.

### MusicBrainz returns HTTP 429

The service is rate limiting requests.

The assistant temporarily disables further MusicBrainz requests.

Check that the configured contact information is valid and allow the rate limit to clear.

### Download reaches 100% but reports a duration mismatch

The selected recording may differ from the expected album recording.

For example, a radio edit may be shorter than the original album version.

The assistant attempts to locate a matching recording.

If none can be found, intact audio is retained with a warning instead of repeatedly downloading the same file.

### Interrupted download

Repeat the original command.

Existing `.part` files and recoverable fragment state are reused when compatible with the selected download format.

### Album selection displays internal release IDs

The interactive selector should display album titles and available release years.

If only IDs beginning with `MPRE` are displayed, the installed version may be missing the catalogue metadata enrichment update.

### HTTP 429 or bot verification from YouTube

Stop the download operation.

Allow the service restriction to clear before retrying.

High parallelism and shared VPN exit addresses may contribute to rate limiting.

### MP3 conversion fails

Verify that FFmpeg supports the LAME encoder:

```bash
ffmpeg -hide_banner -encoders | grep libmp3lame
```

Check available disk space and directory permissions.

Original audio files are retained.

### M4A preference still produces WebM

The selected recording may not provide a native M4A audio stream.

The assistant falls back to the best available native format.

Existing valid WebM files are also reused.

## Limitations

- YouTube Music does not provide an official public API covering all assistant functionality.
- Changes to YouTube Music may temporarily break ytmusicapi or yt-dlp.
- Catalogue availability depends on account and region.
- Some recordings may be unavailable.
- Different album editions may have inconsistent metadata.
- Correct release years and genre information are not always available.
- Local models can produce inaccurate classifications or invalid structured output.
- Audio duration discrepancies do not necessarily indicate corruption.
- Complete audio decoding adds validation overhead.
- Download concurrency is not guaranteed to remain below service rate limits.
- Automatic cross-album download deduplication is deliberately disabled; explicit `--hardlink-identical` is limited to byte-identical local files.
- Identical filenames within a single album directory may require manual handling.
- Existing malformed directory names are not automatically migrated.
- Embedded cover artwork is not currently supported.
- Some external playlist imports may leave unmatched tracks that require manual resolution.
- Live Spotify API imports are subject to Premium, developer-app permissions and ownership restrictions. Local Account data exports are snapshots and may not include all current playlist entries; only the supported playlist JSON schema is read.
- Import matching is based on available catalogue metadata, not a guaranteed cross-service recording identity. Existing merge destinations must be uniquely named and confirmed editable.
- AI-ranked albums are catalogue-based estimates, not verified chart or sales rankings.
