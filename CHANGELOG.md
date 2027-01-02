# Changelog

## Unreleased

- `make install` now clears the terminal and pulls the checkout with fast-forward only before running the installer. Use `UPDATE=0` or `make install-current` to install the checkout as it is. Release archives are installed without pulling.

## 0.4.2

- Show the music request as the first log line (`Request: ...`), so a copied log shows what was asked. It goes to stderr and is not saved to a file.
- Give personal DJ playlists names, such as `Neon Afterglow`, before the artists they are based on.

## 0.4.1

- Accept `long playlists` in personal DJ requests, such as `Be my DJ, but make long playlists`, for 50 songs each. Other unrecognized DJ wordings now get a specific hint without starting the local model.

## 0.4.0

Highlights:

- Your personal DJ: say `Be my DJ` and get playlists built from your own taste, mostly with songs that are new to you.
- The project is now open source under the MIT License.

All changes:

- Add a personal DJ: `Be my DJ` turns saved taste profiles, YouTube Music likes and recent plays into new unlisted playlists of mostly unfamiliar songs, without a theme or local AI. It avoids known dislikes and songs from its recent playlists.
- Add maintainer instructions for Claude in `CLAUDE.md`, importing the existing development rules from `AGENTS.md` and requiring the owner's approval before merging.
- Release the project under the MIT License, and include the license in the source archive and Debian package.

## 0.3.0

First release with downloadable packages. The v0.2.0 tag was published without files because its build failed; use this version instead.

Highlights:

- Ways to get music: soundtracks for Steam games and Letterboxd films, every playlist in your library, and songs from your listening history.
- Playlists: two-way sync between local and YouTube Music playlists, Spotify export import, duplicate cleanup, merging and generated covers.
- Library care: repair of missing metadata, and recoverable cleanup of orphaned or disliked songs.
- MP3 copies to a local folder or mounted share from the main command, including names that differ only in upper or lower case.
- Downloads and long maintenance tasks can be resumed after an interruption.
- One interactive terminal display with a command menu, a manual page and Zsh completion.

All changes:

- Copy songs whose MP3 names differ only in upper or lower case instead of skipping all of them: give conflicting files stable `[case-…]` suffixes, reuse existing destination folder spelling, and protect existing case variants during planning and publication. Names such as `Maße` and `Masse` are no longer treated as conflicting.
- Describe the repository as public in the development guidance, and require passing CI checks before merging.
- Ask for a name or link when a request names a single playlist without saying which (`Download playlist`, `Download my playlist`) instead of downloading the whole library. Redirected and JSON runs stop with guidance. `Download all playlists`, `Download every playlist` and `Download my playlists` still select every playlist.
- Restore the processing rate beside the full-size progress bar and ETA on wide terminals, and the worker bullets for explicitly listed active items; both were lost in PR #202.
- Report a playlist renamed after the duplicate-cleanup preview as a title change before re-reading contents, instead of an uncertain deletion outcome. No playlist was deleted in either case.
- Keep the simulated terminal active while progress tests run under pytest output capture, isolate progress settings between tests, and align stale expectations with the documented sixteen-row message area, one-second graph sampling, status glyphs and final syslog transcript.
- Fix playlist download dispatch when option objects are truthy but do not explicitly enable album selection; preserve ordinary playlist and all-playlists target resolution.
- Match dated Last.fm loved-track history by title and artist rather than treating the event timestamp as a track field.
- Accept ordinary iterators in listening-report exports, and retain partial-period and bounded-sample coverage labels in the generated overview.
- Use the process's available logical CPU count for the default MP3 synchronization worker pool, capped at 1024, while preserving explicit worker overrides.
- Recognize singular and plural all-playlists requests without invoking local AI; keep the active phase header above explicit worker rows in the terminal progress view.
- Preserve the reviewed duplicate-playlist identity when keeper and duplicate are renamed together but exact IDs and track evidence remain unchanged; continue after a definitive rejected deletion while recording it, and stop on genuinely uncertain outcomes.
- Mark interactive prompt questions in the session transcript with the shared informational status glyph.
- Keep compact album-selection summaries visible by default, distinguish pending tracks from the aggregate not-completed count, and report manifest-only context entries without printing per-track details unless verbose mode is enabled.
- Preserve the original session output stream for the final syslog transcript, route fallback session messages through the transcript buffer, keep active phase names visible on compact terminals, and render explicit multi-row worker batches without duplicate phase rows.
- Stop duplicate-playlist deletion after an uncertain remote mutation, revalidate playlist titles as well as contents and ownership, and retain clear legacy summary labels.
- Use case-consistent playlist verification diagnostics when created playlist contents do not match the requested track multiset.


- Fix the all-playlists request recognizer: correct over-escaped whitespace tokens in its raw regex, which caused the PR #200 command to fall through to local AI target extraction.

- Recognize explicit “Download all playlists” requests deterministically by expanding the authenticated YouTube Music playlist library into verified playlist-ID targets, bypassing local AI target extraction and preserving normal download, tag-overwrite and playlist-directory processing.

- Continue duplicate-playlist cleanup when some playlists are unreadable: exclude unreadable entries from comparison, but delete candidates verified among readable owned playlists after fresh ownership/content checks; report the incomplete inventory and its limitation.

- Keep duplicate-playlist cleanup running when YouTube Music returns an unexpected deletion status: verify each result against a fresh library listing, continue after confirmed non-deletions, and never retry a remote deletion automatically.

- Allow configurable near-duplicate playlist matching when differences are confined to a small ordered suffix (default three tracks); retain the longer playlist, recheck the exact sequence and ownership before deletion, and keep interior differences strict.

- Treat a playlist as redundant when all its track occurrences are contained in a more complete playlist, not only when two playlists have identical contents. Keep the most complete copy, preserve repeated-track multiplicity, and recheck the containment relationship before deletion.

- Fix duplicate playlist cleanup to use ownership from the library listing instead of the unsupported `isEditable` field in playlist details, allowing owned duplicates to be deleted while protecting explicitly non-owned playlists.

- Detect duplicate YouTube Music playlists by their complete track-ID multisets, independent of playlist titles and order, while preserving repeated-track counts and rechecking content before deletion.

- Report duplicate-playlist scan coverage, unreadable playlists, identical-content groups and deletion candidates. Mark partial scans INCOMPLETE with a nonzero exit status and structured JSON details, while still comparing all readable playlists and allowing independently verified duplicate groups to be previewed or cleaned. Include the last read failure reason; never treat unreadable contents as empty or delete based on incomplete evidence.

- Retry transient playlist read-back errors and delayed track visibility up to three times using read-only requests; never replay a playlist mutation, and distinguish persistent read failures from confirmed content mismatches.

- Add conservative duplicate YouTube Music playlist cleanup: detect identical normalized titles and ordered track IDs, retain the first copy, preview/confirm, recheck permissions and contents before each deletion, and verify each removal.

- List YouTube Music playlists with 1-based numeric references and accept those references in additive playlist merge commands, so duplicate titles can be selected unambiguously.

- Report exact missing and unexpected track IDs and occurrence counts when playlist creation read-back differs from the requested contents; never retry the uncertain write automatically.
- Add an explicit additive merge between two named YouTube Music playlists. Recheck destination before mutation, preserve its existing order and entries, add only source track occurrences it lacks, require an editable destination, support preview/confirmation/JSON and verify the resulting occurrence counts.

- Verify newly created playlist contents by track multiplicity rather than strict order, so an API-returned ordering difference does not falsely report failure; still reject missing or unexpected tracks and warn when ordering differs. Add regression coverage.

- Import all Spotify Account-data playlists with optional automatic numbered renaming of duplicate playlist titles and additive updates to existing playlists; preserve existing entries and visibility. When a same-name YouTube Music destination is not confirmed editable, or multiple library playlists share its title, create a private copy with a `(Spotify)` suffix (numbered if needed) instead of aborting or modifying them. Add regression coverage.

- Download distinct songs from all accessible lifetime listening histories (Last.fm, ListenBrainz, Limusic and YouTube Music), excluding known explicit dislikes. Reject ambiguous recordings and configured source failures before downloading; history and feedback coverage is partial, and a ListenBrainz ZIP alone contains no hate feedback. Resume discovery from current sources and retain separate download checkpoints; support confirmation, dry-run and JSON.

- Generate offline 600×600 JPEG playlist cover collages from up to four distinct existing album covers, with source-digest sidecars, album and artist-photo fallback exclusion, preview, confirmation, no-overwrite publication and managed resume. No remote artwork upload or new image downloads.

- Consolidate deterministic Limusic taste command recognition across startup, resume and execution; accept source-last phrasing, quoted input and punctuation for Limusic and ListenBrainz, and report unsupported Limusic taste refresh syntax before starting inference.

- Explain the failing YouTube Music feedback endpoint and allow explicitly scoped Limusic/ListenBrainz dislike cleanup without live YouTube Music protections, with warnings and preserved resume scope.

- Add explicit dislike-only local quarantine for Limusic and ListenBrainz together or separately, and partial YouTube Music feedback, with known playlist/positive feedback protection, read-only previews and scoped resume.

- Add an offline section 1 manual with command examples, install it alongside Zsh completion via source installs and updates, and include both in release packages.

- Add additive bidirectional local/YouTube Music playlist synchronization with occurrence-aware merging, album exclusion, verified downloads, manifest backups, previews and structured outcomes.

- Distinguish albums from actual playlists before local library imports using explicit generated collection markers and conservative legacy layout/metadata evidence. Report ambiguous collections separately and preserve legacy resume compatibility.

- Add named and bulk local library playlist imports to YouTube Music, with album-manifest filtering, local tag matching, repeat-aware verified additive merges, previews, JSON outcomes and command-picker entries.

- Add an offline categorized command picker to interactive startup, after resume selection, with numbered menus, parameter prompts, direct free-form requests, normal command dispatch, model reuse and per-command summaries.

- Use distinct disliked songs from Limusic and ListenBrainz as soft artist penalties (5% per song, capped at 25%, strongest source only) in local recommendation hints and overall taste rankings. Preserve positive source counts, song/album/genre scores and explicit requests; show separate artist penalties in status and HTML.

- Include explicit cached Limusic dislikes in musical taste as a separate song-only negative preference profile, with status and taste cloud reporting, conflict handling and recommendation hints; playback-time ratings may be stale or incomplete.

- Improve Steam and Letterboxd soundtrack discovery with additional bounded queries, media-specific title validation, radio/volume qualifiers, an AppID-scoped publisher-documented Portal 2 alias, contained EP/sampler filtering and aggregate rejection/eligibility diagnostics, explicit album-level credit handling and bounded parallel detail checks.

- Omit soundtrack album candidates with fewer than five distinct catalogue tracks with valid available video IDs before selection, for both Steam and Letterboxd. Exclude labelled language-specific and orchestral editions and retain the best Original Soundtrack/OST, Deluxe, Remastered preference tier; preserve manual selection for ties.

- Automatically select the sole eligible soundtrack album for Steam and Letterboxd downloads without an extra choice prompt; retain multiple-candidate choices, final confirmation and explicit playlist selection.

- Support direct Letterboxd liked-film and combined pinned-favorites/likes soundtrack commands, deduplicating the combined selection by normalized film title and year while preserving distinct years.

- Accept Steam most-played soundtrack requests in either word order with an optional count (default 25), routing them directly to the configured API or an explicit source snapshot.

- Route favorites commands with an explicit soundtrack suffix or soundtrack-of/from/for prefix directly to the Steam and Letterboxd soundtrack handler, rather than AI download planning.

- Automatically detect the configured Steam account's local favorites collection cache (modern JSON or legacy VDF), join static membership with authorized game metadata, and retain explicit file fallback without prompting when detection succeeds.

- Show official account-export and Steam Cloud download links, legacy collection-file fallback instructions and Steam API key guidance before favorites-source prompts and in noninteractive diagnostics. Explain why username-only favorites retrieval is unavailable.

- Route Steam and Letterboxd favorites shorthand commands directly to soundtrack discovery or source listings before local AI planning, with an explicit interactive source-path prompt or actionable file-option error.

- Restore the colored genre, artist, song and album tag clouds in the live and final dashboards by removing daily listening rows from the terminal and prioritizing tag categories over extra prose and consumption details. Preserve cached listening history and reports.

- Retain per-phase measured peak throughput, interrupted/incomplete state and duration-share bars in the final benchmark panel.

- Preserve the live cached collection and taste dashboard at command completion, replacing only the graph with the overall result and full per-phase wall-clock benchmarks, followed by the unified syslog transcript. Preserve every benchmark row in terminal scrollback.

- Replace the interactive exit footer/graph and split message panes with the cached statistics plus final overall summary, followed by one complete chronological RFC 5424 stdout transcript including original stderr messages, capture timestamps and severity.

- Add offline replacement of explicitly labelled instrumental entries in local playlists with uniquely matched existing regular recordings, preserving audio and recoverable original playlists.

- Add offline local playlist cleanup of missing audio references and dangling local links, preserving surviving hardlinks, remote entries and all audio; preview, confirm, back up original manifests and resume the approved scope.

- Add offline native Zsh tab completion for CLI flags, option values, paths and natural-language request templates, installed by source setup and Debian packages.

- Add explicit recoverable local artist-song and playlist deletion with exact matching, local playlist backups, safe previews and scoped resume.
- Place completed command summaries in the shared overall footer, retain the cached stats dashboard after confirmation and keep additional details in the normal output areas.

- Parallelize shared audio-scan filesystem checks even for cached and resumed metadata, group durable scan checkpoints to reduce per-file sync overhead, streamline directory discovery, and parallelize independent playlist-reference and hardlink discovery reads using CPU-affinity-scaled workers.

- Keep missing-metadata repair previews compact in ordinary runs and resume: show file/field totals rather than per-track metadata lines; retain full dry-run previews and failure diagnostics.

- Fix recurring WebM format encoder preservation failures by verifying the actual EBML MuxingApp origin rather than guessing additional muxer names; retain real encoder tags and stream hashes, with bounded streaming-container inspection.

- Include authenticated YouTube Music history/library dislikes and liked/saved playlist protection in orphan cleanup, with conservative identity matching, refreshed evidence, and retained auth path on resume. Coverage is partial; neutral ratings never imply dislike.

- Fix WebM metadata repair and genre refresh for the YouTube `google/video-file` container muxer; keep stream hashes and all unrelated metadata checks.

- Route operational notices, resume restoration, cache fallbacks and downloader/runtime setup to stderr; preserve stdout results and transient phase progress.

- Route restored catalogue lookup announcements to stderr, separately from active phase progress and stdout reports.

- Fix false metadata-repair and genre-refresh verification failures caused by regenerated WebM/Matroska libavformat version tags; retain media hashes and unrelated tag checks, and identify actual mismatching fields.

- Add Remove orphan files / --remove-orphan-files with a reasoned preview, local playlist protection, explicit ListenBrainz and cached Limusic feedback, recoverable quarantine, and scoped resume.

- Separate the fixed sixteen-row stdout/active-work area from flexible stderr, cap the stats dashboard at fourteen rows without the trailing blank line, and use the same one-cell Braille geometry for static informational/warning markers as the animated spinner. Preserve both streams in chronological scrollback.

- Reserve a fixed maximum of sixteen visible rows for the shared stdout/stderr pane, including prompts and final frames, with full scrollback and adaptive small-terminal layout.

- Offer a unified numbered resume chooser for all valid download and maintenance checkpoints on interactive startup and `--resume`, retaining noninteractive newest-checkpoint behavior.

- Add optional live GPU utilization to the header and a horizontal separator between active workers and the message pane. Parallelize missing-metadata staging, remux and verification with bounded CPU-scaled workers, retaining serialized verified publication and SQLite updates.

- Display live system load averages in the application header and prefix unmarked application stderr lines with the informational dot rectangle while retaining existing status markers and unstyled structured capture.

- Keep model announcements and provider fallback warnings in the bottom-aligned diagnostic pane, separate from active progress; preserve stderr and JSON diagnostic routing.

- Extend managed resume discovery and cleanup to typed maintenance operations, including metadata/genre/tag-cache repair, track numbering, hardlinks, artwork, MP3 sync, taste refresh and reports; restore verified scan/lookups, hashes, completed genre work and committed combined taste snapshots. Preserve safe replanning, dry runs and normal confirmation.

- Default independent parallel worker pools to available logical CPU cores, respecting CPU affinity, explicit MP3 sync overrides, provider limits and serialized publication.

- Add offline `Clean resume` / `--clean-resume` with safe preview, confirmation, active-download locking and structured removal counts; preserve audio, manual retries and cooldowns.

- Add a standalone missing-only library metadata repair command with filesystem-first title/artist/album recovery and catalogue matching, existing genre resolution, read-only previews, verified staged stream-copy tagging and structured summaries; bypass playlist inference.

- Make the shared terminal session the native interactive output path for both CLI entry points; route argument errors into it, separate transient phase rows from messages, show exit status once in the footer, and avoid replaying short reports twice. Keep explicit plain and machine-readable output modes.

- Render questions only once and clear the interactive message and input area after answering, retaining previous messages in the complete scrollback pager.

- Support standalone read-only YouTube Music catalogue searches (`Search for QUERY` and typed search variants) without local AI inference, with structured JSON results and verified identifier-based links.

- Retain the full interactive transcript in a less-style reflowable pager without the 4,096-row cap, wrap long prompts, and leave overflowing reports directly above a compact final footer.

- Advance the interactive frame and overall footer through terminal scrollback when messages exceed the available height; preserve blank report rows and replay each original output record only once.

- Expand the interactive message pane to fill unused viewport rows; keep questions and input directly above the overall footer and use the actual pane height for scrolling and mouse interaction.

- Fix startup command dispatch after the terminal-session refactor by restoring the MP3 request and sync imports in the dispatch scope.

- Keep startup, ordinary messages, interactive questions, previews, warnings and final exit status in one shared terminal session frame, with scrollable message history and in-frame input.

- Default the processing-rate graph to 1,000 ms sampling intervals instead of 5,000 ms.

- Populate the local audio-tag cache as verified download destinations become available, including during restricted runs, rather than waiting for network metadata tagging.

- Refresh live collection and taste dashboard snapshots every 15 seconds, retaining the last successful values during transient cache-read failures.

- Retain provider cooldowns across download resumes, suppress duplicate bot-verification warnings, and skip redundant deferred processing scopes and manifest context probes while preserving independent local work.

- Reduce terminal flicker during download phases by buffering permanent diagnostics across nested scopes and keeping the active frame stable during per-album post-processing.

- Eliminate the separate saved-track revalidation phase on resume; restore unchanged committed regular files using filesystem stamps, and probe only changed, missing or unsaved destinations.

- Log exact download restrictions and aggregate deferred work, continue safe local collection processing after the transfer gate closes, and retain network-dependent work for resume without bypassing service limits.

- Restore the single full-width active-phase terminal layout for downloads, retaining the fixed header/footer, statistics, graph, diagnostic reserve and sequential phase execution.

- Restore sequential logical download phases: complete checks and canonical reuse before transfers, and transfers before post-processing. Keep bounded within-phase workers, phase panels, and durable resume checkpoints.

- Fix streamed track handoffs for canonical albums and resumed runs: narrow reuse protection to conflicting destinations, complete independent reuse decisions promptly, and admit saved pending transfers during revalidation.

- Give declared download phases stable, adaptive open-table panels with independent status, progress and concurrent worker rows; preserve the fixed terminal header, footer, diagnostic reserve and shared graph.

- Pipeline checked, durably queued independent tracks into the throttled download pool while other checks run; retain alias and canonical-source safety, resume high-water progress and deterministic manifests.

- Preserve the furthest saved download phase and original pending recipe when a resumed operation is interrupted during earlier revalidation or track-check reconstruction.

- Parallelize known-ID catalogue target resolution with isolated clients, fresh destination checks across albums, and manifest-only context probes; preserve deterministic queue ordering, checkpoint writes, and safe audio publication.

- Revalidate saved track checks with four bounded parallel local workers and shared progress; preserve checkpoint and download admission safety.

- Resume committed track transfers before resolving missing or partially unavailable catalogue plans, retain deferred discovery and prior named-target plans, checkpoint drained workers on interruption, and restore verified transfer queue counts without inflating throughput or ETA.

- Keep compact interactive transfer warnings and errors in the live diagnostic pane without clearing the full terminal frame; replay permanent messages together when transfers finish or are interrupted.

- Save completed phase snapshots and original phase order in the resume journal; skip prior discovery and resolution phases, restore canonical candidate indices and verified check/queue decisions, and bypass empty transfer stages.
- Save durable per-run phase work alongside download resume recipes, including revalidated local scan tags, catalogue lookup results, release choices, resolved track plans and completed processing marks; restore resolved target counts and avoid repeating committed work.
- Retain 4096 diagnostic lines per operation with keyboard and mouse-wheel scrollback in the existing twelve-row pane; preserve a scrolled view as new messages arrive.
- Defer individual known-ID catalogue resolution failures instead of aborting the download batch; retain exact failed target scopes in resume checkpoints.
- Integrate the existing additive MP3 sync engine into the installed main CLI with configurable local or mounted destination, optional SMB guard, dry-run, JSON and shared progress; retain standalone NAS compatibility.
- Use a shared low-to-high tag weight color scale instead of category-specific colors in the terminal cloud.
- Color terminal taste tags by category and emphasize high-weight tags without changing dashboard layout or adjacent graph colors.
- Preserve current, archived and in-flight throughput measurements when changing graph speed; snap controls to the 100 ms grid above the 250 ms minimum.
- Load the newest private download checkpoint on normal interactive startup, preserve explicit commands and confirmation, validate checkpoint writes and update resumed recipes in place.
- Use yellow Braille dot rectangles for warnings and red crosses for errors in terminal status messages and live diagnostics.
- Prevent duplicate warning and error severity prefixes in shared status messages and live progress diagnostics.
- Label the graph's measured interval average as Avg and clarify that Peak is the maximum sampled interval average; cover burst, idle and delayed sampling.
- Invert the entire fixed application header, matching the bottom status row.
- Add a fixed terminal application/version header with a right-aligned quit hint; `q` uses the normal Ctrl+C cancellation and resume-checkpoint path.
- Use robust phase-local throughput graph scaling to keep normal rates visible despite extreme peaks, retaining raw measured current/peak values and labeling clipped scales. Move the interval buttons into the metrics row in place of the full-width history label.

- Identify the installed build with a PR suffix in version and help displays while retaining the base release version.

- Simplify live graph interaction to minus/plus sampling controls and retain enough measured history to fill the existing side-by-side graph panel.

- Enable graph keyboard and mouse controls by default on foreground terminals, display btop-style millisecond interval buttons, and adjust sampling in 100 ms steps.

- Save automatic atomic download resume checkpoints, retain them on Ctrl+C and errors, announce them on startup, and support explicit --resume and --no-resume-notice.

- Retain the graph across logical phases with independent peak scales and five-column gaps; reuse the live terminal frame across planned phase transitions.

- Add a compact live graph control strip with clickable history length, height, auto-fit and graph mode alongside refresh and sampling controls.

- Preserve throughput history across album/item boundaries and auxiliary nested progress in download selection, resolution, checking, transfer and processing stages; count only primary stage work.

- Simplify the terminal dashboard with open top and sides, a lighter spaced vertical divider and a retained bottom rule.

- Frame the live statistics and throughput graph with Unicode box-drawing borders, responsive dividers and ASCII fallback; preserve graph alignment and clickable controls.

- Display live graph refresh and sampling interval controls, support unshifted keyboard shortcuts and opt-in clickable terminal buttons, and keep input handling separate from provider pacing.

- Separate the statistics/graph dashboard from active progress with one full-width blank row, without changing graph alignment or the bottom footer.

- Match the side-by-side throughput graph to the rendered statistics height (including separator rows) and anchor the active progress header immediately below the compact dashboard; retain the fixed overall footer and reserved diagnostics.

- Separate cached statistics into sections with adaptive blank lines, add an on-screen graph-control legend and restrict throughput plots to a configurable fixed height.

- Limit live taste tags to one row per category and prioritize daily listening dates over optional tag rows on constrained terminals.

- Wrap ranked taste tags across multiple lines, expand throughput graphs into available terminal height, and display bounded UTC daily listening aggregates from dated taste refreshes.

- Add shared graph interval, history, screen refresh and style options plus opt-in live keyboard controls for both the assistant and NAS sync.

- Render the processing-rate history as a btop-inspired, right-aligned colored Braille graph, preserving measured samples and ASCII fallback.

- Add a compact scored taste tag cloud and separate cached listening-consumption statistics to the live collection dashboard without new requests or cache writes.

- Invert the entire overall progress status row, including its text, timing fields and padding, without interrupting reverse video at the bar segments.

- Reduce terminal flicker by updating only changed rows in the allocated progress frame and skipping identical redraws.

- Show a completed-phase count bar before a work-unit total is known, reverse its filled and empty colors explicitly, and include a compact cached musical taste narrative in the live collection dashboard.

- Reset the live throughput history on active phase changes and render a four-row rate chart scaled to the current phase.

- Describe musical taste in prose in calendar listening reports, the saved cross-service taste cloud and the stats overview, based on existing observed or normalized positive rankings without new requests or inference.

- Add a live per-minute processing-rate graph beside collection statistics on large terminals, and reverse the overall progress bar colors.

- Show a compact cached music collection summary above the live progress display on large terminals, without rescanning the library or moving the overall footer.

- Use a white 3×3 Braille-style dot grid (⠿⠇) for informational status markers, matching the animated spinner’s dot style.

- Anchor the overall progress footer to the terminal's bottom row, reserve blank diagnostic and item slots, and redraw the live frame in place instead of shifting it as workers change.

- Expand the progress task-name column to the available terminal width without a fixed maximum, retain the aligned numeric and timing fields, and stack active items beneath the phase.

- Place the overall progress bar and elapsed timer on the last row, report explicit album-completion and discography stages, show measured throughput and approximate ETA where supported, and reserve up to twelve rows for recent diagnostics without truncating permanent logs.

- Extend numbered phases and measurable work totals to report exports, track numbering and genre benchmarks; retain the shared footer and bounded live diagnostics.

- Reduce audio download concurrency and request bursts, react to streaming HTTP 429 diagnostics with immediate admission cooldown and single-worker operation, stop on repeat limits or bot verification, preserve deferred retries/manifests, and summarize unfinished tracks by count instead of individual messages.

- Replace the filled informational status square with a hollow dotted square (⬚), retaining existing colors and encoding fallbacks.

- Cache unresolved album discovery exclusions in private SQLite with expiry, evidence-aware invalidation, read-only inspection, skip counts and a `--recheck` bypass/standalone shortcut. Keep failed transfers retryable.

- Use consistent white informational squares, green success checks, yellow warning markers and red failure crosses across download, library maintenance, playlist, report and NAS sync status messages, preserving color and encoding fallbacks.

- Prefix unqualified and unresolved album messages with a red cross, with unstyled and ASCII fallbacks.

- Replace verbose default album track/path previews with compact album tables, name album checking and post-processing progress after the release, and align counts and percentages across album sizes. Preserve detailed previews with `--verbose-downloads`.

- Align shared terminal progress bars across phases and final summaries, compact the display on narrow terminals, and show as many parallel worker rows as fit the current viewport without the previous twelve-row cap. Modernize interactive progress with animated spinners, colored Unicode bars, worker bullets, completion markers, NO_COLOR and ASCII fallback.

- Add `Complete all albums` / `--complete-all-albums` to complete discoverable releases represented by at least one local song, reuse conservatively validated same-release audio, and prefer canonical album hardlinks for byte-identical existing copies while preserving playlist paths and shared metadata.

- Fix album filename numbering aborting on unrelated readable linked playlists; protect only affected tracks from linked/non-owned or aliased references, preserve legacy M3U encodings, ignore remote file-share entries, and report specific blocking playlist inspection errors.

- Add offline album track-number filename maintenance (`--number-album-tracks`, `Rename album tracks`) with disc-aware zero-padded prefixes, no-clobber publication, playlist reference updates, safe reruns, dry-run/confirmation and verified numbered-file recognition during downloads.

- Add overall cross-service genre, artist, song and album clouds using normalized positive listening and loved-track rankings with equal service weighting, no summed overlapping play counts, and explicit score/evidence labels.

- Keep a single current managed HTML taste cloud per report directory, safely replace it and retire verified older exports, link only the current cloud in the index, and match the existing dark calendar-report design.

- Include existing and newly exported HTML taste tag clouds in a separate stats overview section, refresh the managed index automatically after cloud exports, and preserve calendar-report counts and unrelated indexes.

- Add a private offline HTML taste tag cloud with independently weighted genre, artist, song and album rankings per saved source/scope, exact count units, refresh/coverage notes, separate negative song feedback, responsive light/dark styling and safe no-overwrite publication. Support dry-run and structured JSON results without inference or service refreshes.

- Refresh all configured taste services concurrently with up to three workers, clearer per-service phase and entry progress, serialized aggregate publication and cooperative cancellation. Increase the combined recent Last.fm target to 10,000 scrobbles and the ListenBrainz sample to at most ten 1,000-row pages with safe timestamp boundaries; keep complete paginated feedback and offline inputs separate.

- Add a combined `Refresh taste` command for all configured taste sources, including Last.fm recent/loved/all-time history, ListenBrainz recent and feedback, and Limusic time windows. Support local source overrides, dry-run, JSON outcomes and independent failure handling without inference.

- Fix FRITZ!NAS sync publication by replacing external GIO moves with Linux no-replace rename and a direct libgio native SMB move fallback; read mount identity from procfs without invoking findmnt, retaining staged verification and parallel publication.

- Allow distinct FRITZ!NAS sync workers to create directories and publish staged MP3 files concurrently, retaining no-clobber moves, unique destination checks and caller-thread outcome accounting without SQLite.

- Raise the configurable FRITZ!NAS MP3 sync worker limit to 1024, keep the default at four, and provide compact range validation and actionable worker-start failure messages.

- Run FRITZ!NAS MP3 synchronization with a bounded worker pool (four by default, configurable from one to sixteen), shared per-file progress, cooperative cancellation and serialized final publication.

- Add an independent incremental MP3 sync helper for mounted FRITZ!NAS USB drives, preserving the local directory layout, native MP3 files and existing destination files, with read-only previews and shared terminal progress.

- Rank successful-song playlist requests using YouTube Music views and artist top songs, prefer original recordings, and include a remix alongside its original only when the catalogue supports it.

- Infer genre preferences from playlist request wording, such as hip-hop from “the rapper”, and use them when ranking catalogue candidates for additions and recommendations.

- Replace CSS-sized listening report bar fills with explicit inline SVG geometry across all services and report periods, preserving aligned labels and exact counts.

- Extend all-month HTML report exports to Last.fm (live or CSV) and Limusic (local database), retaining ListenBrainz coverage limits, independent adjacent-period artist reconciliation, safe reruns and overview updates. Require feature parity across applicable services in AGENTS.md.

- Improve report overview comparison tables with distinct column backgrounds and dividers, sticky headers, aligned numeric labels and keyboard-accessible scrolling.

- Add an automatically refreshed private HTML listening-report overview with legacy report discovery, linked period groups and side-by-side aggregate comparisons; provide an explicit rebuild command.

- Make ListenBrainz all-month reports work without a ZIP using a bounded recent live sample with existing credentials, distinct coverage labels and no unbounded history pagination.

- Support all-month ListenBrainz HTML report batches from one local history ZIP pass, with timezone-aware observed months, previous-month comparisons, resumable no-overwrite publication and dry-run summaries.

- Add ListenBrainz weekly, monthly and yearly HTML listening reports, bounded live weekly/monthly queries and offline history ZIP support for all periods, including previous-period overlap comparisons. Preserve repeated listens across timestamp page boundaries and reject incomplete bounded fetches without publishing.

- Add read-only ListenBrainz taste refreshes for recent listens, loved/hated feedback and local monthly JSONL history ZIP exports. Keep sources separate, use shared pacing and progress, and supply bounded positive and negative song preferences to local recommendations. Read live credentials from private `listenbrainz.json` with optional environment overrides.

- Add independent Wikidata artist-photo lookup corroborated by local album/performer evidence, reuse local parent artist images as attributed album display fallbacks, report separate cover/fallback/visual coverage, and identify active providers in progress rows.

- Accept independently matched TheAudioDB album IDs without a MusicBrainz ID when eligible artwork exists, retain namespaced validated image caches, and report provider-specific logical lookup and publication counts including structured JSON artwork summaries.

- Try independent TheAudioDB artwork on missing, failed or deferred primary requests, prioritize it on deferred retries, and resolve missing album IDs through its exact-name lookup before MusicBrainz. Preserve identity checks, attribution, provider pacing and cached artwork.

- Add global `--json` mode for single commands and maintenance actions, preserve native database JSON, provide structured results for common lists, taste refreshes, reports and download summaries, retain other output as message lines, and keep progress, confirmations and diagnostics on stderr.

- Rank all live Last.fm loved tracks by observed scrobbles during an explicit loved refresh, atomically update independent loved and all-time profiles, and reserve bounded preference hints for favorites without observed plays. Preserve membership counts, offline CSV behavior and read-only status.

- Distinguish Last.fm loved-track membership from actual scrobble counts in human-readable taste status, flag history snapshots without repeated song identities, and test that repeated scrobbles accumulate across album and case variations. Preserve JSON and cached snapshots.

- Fix invisible horizontal listening-report bar fills and misleading zero overlap when previous-period music data is unavailable. Show shared/combined counts, comparison sizes and prior observed music dates, and distinguish tiny positive overlap from zero. Align chart labels, bars and values in shared columns, show prior source/excluded events, and reconcile Limusic artist identities using linked IDs and upstream lead-artist credits.

- Fix misleading request-rate extrapolation for all measured operations. Report actual start intervals, duration, bounded HTTP/API outcomes and legacy counts using consistent aligned fields. Share MusicBrainz and Last.fm pacing across same-user processes; use 2s MusicBrainz spacing and honor shared cooldowns and Retry-After.

- Add private offline weekly, monthly and yearly listening HTML dashboards from timestamped Last.fm live/CSV history or direct read-only Limusic data, with calendar timezone boundaries, activity charts, rankings and prior-period comparisons. No raw history persisted.

- Align human-readable status values in one adaptive column across all sections and nested detail rows, including coverage, timestamps and Unicode music labels. Indicate truncated long keys with an ellipsis; preserve JSON unchanged.

- Recognize full Last.fm history taste refresh directly, stream all available scrobbles with 200 rows per API page, and preserve distinct all-time, recent and loved snapshots. Reject unrecognized Last.fm taste requests before inference and keep previous snapshots on failed refreshes.

- Prefetch uncached local audio metadata with up to four independent ffprobe workers, coalesce same-inode reads, revalidate freshness before serial cache writes, and replenish artwork worker slots as jobs complete rather than waiting for fixed batches. Run independent duplicate-size hashing groups with two bounded workers while preserving full-byte comparison and serial hardlink application. Keep parent worker rows visible during nested phases.

- Unify live concurrent progress through a shared worker tracker and run independent catalogue searches, playlist import matching, requested-song lookups, soundtrack reads, local album searches and track-location lookups with up to four isolated browser-auth clients. Keep ordered validation and writes on the caller thread.

- Accept legitimate Internet Archive HTTPS storage subdomains for Cover Art Archive redirects, report blocked hostnames without full URLs, and fetch artwork through four bounded concurrent jobs with per-origin limits, shared cooldowns, in-flight identity deduplication and serialized publication.


- Use cached Last.fm loved/recent and Limusic aggregate taste profiles during local playlist discovery and ranking. Prioritize explicit favorites, select the newest Last.fm snapshot per scope, keep overlapping listening sources separate, preserve explicit request constraints and avoid implicit history refreshes.

- Add private aggregate taste profiles, direct read-only Limusic playback statistics and Last.fm recent/loved refresh commands. Include taste in Music status and dedicated Taste status views, without merging overlapping sources or storing raw events.

- Add explicit human-readable `Show Catalog status`, `Show Technical status` and `Show Music status` reports with formatted counts, coverage, source distributions and request performance. Preserve the existing JSON status commands unchanged.

- Add JSON-only Catalog status, Technical status and Music status commands for local catalogue counts, metadata completeness, cached-folder artwork coverage, genre sources and evidence, and aggregate observed request/inference rates. Persist only fixed action names, counts and timing under the shared SQLite writer lock; exclude previews and genre benchmarks and support YTMUSIC_METRICS=0.

- Count intentionally preserved hard-linked audio files as nonfatal genre-refresh skips, not failures, in both previews and real runs; bypass genre classification for these paths and retain shared inodes and genuine failure reporting.

- Use temperature zero for genre inference only and advance the classifier version. Extend the benchmark with a repeated batch-4 baseline, unordered/primary genre agreement and read-only cached album-level catalogue overlap alongside exact agreement. Keep all agreement measures diagnostic rather than accuracy or ranking guarantees.

- Extend configurable genre batches to 128, benchmark doubling steps 4/8/16/32/64/128 on up to 128 local albums, clarify exact baseline agreement and report the maximum actual releases per model call after prompt splitting. Retain the existing context guard and default size four.

- Fix genre benchmark recommendations to select the fastest batch with baseline-or-better nonempty coverage and no additional row retries, regardless of exact genre agreement. Report the absolute fastest size separately. Extend batch sizes to 32 and compare 4/6/8/12/16/24/32 on up to 48 albums with existing prompt splitting.

- Fix artwork timeout cascades by replacing category-wide cooldowns with bounded retries, host-specific rate-limit/repeated-outage deferral and a final recovery pass. Add smaller archive covers, Wikimedia thumbnails, verified Wikidata Action API fallback and optional MusicBrainz identity fallback; distinguish missing identities, unavailable images, deferred targets and actual failures.

- Display concurrent download workers and genre batch entries on separate aligned terminal rows, with whole-block cleanup and narrow-terminal clipping. Add configurable genre batch sizes (1–12) and a local-only 4/6/8/12 benchmark measuring elapsed time, throughput, output agreement and retries; retain the default of four until measured.

- Add standalone `--download-artwork` maintenance to fill missing album and artist images using existing MusicBrainz IDs or exact Last.fm identity lookups, Cover Art Archive and licensed Wikimedia Commons images. Persist validated image bytes and provenance by entity ID for reuse across tracks, folders and runs. Preserve audio, existing artwork, attribution, dry-run safety and provider restrictions; no Last.fm image scraping.

- Batch up to four distinct pending release genre classifications per local AI request during `--refresh-genres`, sharing results across album tracks and retrying malformed or missing batch rows individually. Preserve provider rate limits, cache locking, dry-run and per-file audio verification.

- Discover soundtrack album candidates from Letterboxd liked/rated films, exported pinned favorites or selected favorites and Steam selected favorites, local collection tags, owned games or most-played games. Support local sources, authorized read-only Steam access, candidate-only previews and explicit release selection before downloads or verified private playlist imports.
- Fix Last.fm genre-cache progress to show artist/album names and recognized genres instead of duplicate artist names. Report cached and new results, unavailable entities, invalid responses and service/cooldown failures separately, retaining strict identity checks and retryable failures.

- Add Last.fm loved-track and recent-history listing, private playlist imports and verified downloads; support local CSV input, progress, and explicit history-based warming of the SQLite community genre cache. Prefer recognized album tags, retain artist hints and provenance, and fall back safely to MusicBrainz or local AI. Protect credentials and preserve dry-run safety.

- Add single-line terminal progress bars, item counts and elapsed timers for downloads, metadata processing, local library scans, hardlinks, migration, album discovery, playlist imports and catalogue searches, release filtering, AI and database queries. Display current items on stderr, pause for prompts, preserve JSON stdout and support `--no-progress`/`YTMUSIC_PROGRESS=0`.

- Emit a single strict jq-compatible JSON document for database inspection, browsing and searching; include structured table status and pagination, keep errors on stderr, and normalize nonfinite numbers to null.

- Add offline `Inspect databases`, `Inspect database TABLE`, `Browse database TABLE` and `Search database TABLE [FIELD:]TEXT` commands for the audio tags, genre knowledge/evidence and release-year caches. Provide literal Unicode-aware searches, paginated JSON rows and read-only safety without authentication or AI.

## 0.1.0

- Introduce semantic versioning, a version-reporting CLI option, and tag-triggered Debian/source archive releases with SHA-256 checksums.
- Split command examples into individually titled Markdown sections.
- Enable Material for MkDocs automatic system appearance, light mode and dark mode with a local palette toggle, preserving offline search and assets.
- Fix documentation installation on PEP 668-managed Python distributions by creating a dedicated `.venv-docs/` environment and using it for MkDocs build and preview. Preserve offline builds after initial dependency installation.
- Configure Material for MkDocs with offline and search plugins, explicit HTML page links and system fonts. The generated site is intended for direct local-file browsing and search without a server or external assets; fix Makefile documentation interpreter expansion.
- Move the detailed README into ten navigable MkDocs pages, preserving command examples and guides; keep a short README landing page. Add optional documentation dependencies, strict build, local preview and cleanup targets. No public deployment configured.
- Cache actual local audio tags in SQLite with filesystem freshness checks, reuse for album completion, genre refresh, tagging and playlist imports, and add offline `--refresh-tag-cache` maintenance with a read-only preview.
- Serialize persistent genre, release-year and audio-tag cache writes with a shared private advisory `sqlite-write.lock`; use bounded waits and release on rollback, interruption or process exit.
- Add a consolidated README example reference covering every supported command family, CLI flag, backend, installer option and Makefile target; clarify album download syntax and maintenance flag compatibility.
- Add `--complete-albums N` to discover albums from local music tags and exact loose-track searches, verify at least N distinct local song matches, rank competing releases by estimated commercial success or manual selection, and reuse the normal download, preview and retry pipeline.
- Add explicit offline `--hardlink-identical` (`--hardlink`) maintenance for visible nonempty local files in `~/Music/`. Compare complete bytes and filesystem attributes, stage atomic hardlink replacements, preserve every path, support dry-run and confirmation, and report logical duplicate bytes saved. Keep automatic download deduplication unchanged.
- Improve local genre classification with a curated vocabulary, aliases, richer album context, MusicBrainz artist evidence, local corrections and version/model-aware cache provenance. Add `--refresh-genres` for recursively refreshing genre tags only under `~/Music/`, with dry-run, staged stream-copy verification and per-file failure reporting. No new mandatory dependencies.
- Accept both `Migrate playlist NAME` and `Migrate NAME playlist`; reject malformed migration requests before AI inference or authentication.
- Save version-2 retry files with only failed or unfinished track IDs, not complete album/playlist contents. Replay only those tracks, inspect other existing audio for manifest reconstruction, preserve manifests if context is missing, and retain version-1 compatibility with a warning.
- Add offline migration of the latest or named local M3U/M3U8 playlist into its dedicated directory. Preserve entry order and repeated references, retain audio shared by other local playlists, handle filename conflicts without overwriting, rewrite the manifest before removing unshared originals, and support dry-run and confirmation. Leave download layout defaults unchanged.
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
