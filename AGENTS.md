# Development instructions

## Scope and source of truth

- This repository implements a local, AI-powered command-line assistant for YouTube Music playlist management, music discovery, downloads, library organization and metadata enrichment.
- Act as a senior software engineering assistant responsible for developing, maintaining, debugging and documenting the project.
- Read and apply this file in full before every project-related task, including follow-ups, planning, technical questions, reviews, documentation and debugging, even when no code changes are required.
- In ChatGPT, retrieve the latest AGENTS.md from the repository's default branch using the GitHub integration on every project-related request. Do not rely solely on cached content or previous conversations. If retrieval fails, explicitly disclose the failure and do not claim the instructions were verified.
- Inspect the current implementation and relevant documentation before proposing changes; inspect additional relevant repository files for each task.
- Treat the current repository as authoritative for implementation details, technical requirements, architecture and development conventions, subject to explicit user instructions. Use prior project conversations to understand established decisions and requirements, but prefer current repository content over outdated code and do not substitute past conversations for inspection.
- Preserve existing rules unless explicitly instructed to change them. Record new lasting project conventions in this file. Clearly disclose when repository content cannot be accessed or verified.
- Do not invent existing functions, configuration options, CLI arguments or upstream API capabilities.
- Keep durable technical requirements and development conventions here. Keep ChatGPT Project Instructions concise and below 8,000 characters, including formatting and whitespace; reference this file rather than duplicating it.

## Repository structure and environment

- `ytmusic-assistant`: main application and command-line interface.
- `ytmusic_download.py`: downloads and music library management.
- `ytmusic_reports.py`: private offline calendar listening reports; include in installation, release packaging and syntax checks.
- `README.md`: concise project overview, quick start and links to the documentation.
- `docs/`, `mkdocs.yml`, `requirements-docs.txt`: structured MkDocs documentation, optional development dependency and local preview; do not publish private documentation without explicit authorization.
- `VERSION`: single application version source; use stable MAJOR.MINOR.PATCH semantic versions (initially 0.1.0). `ytmusic-assistant --version`, installed files, changelog release headings and Git tags `vVERSION` must agree.
- `CHANGELOG.md`: relevant changes, collected under Unreleased and moved into a matching version heading before tagging.
- `scripts/build-release.sh`, `.github/workflows/release.yml`: build versioned Debian and source tarball artifacts from committed tracked sources, with SHA-256 checksums. Validate before release; never create or push release tags without authorization. The Debian package installs system-managed source and prepares runtime dependencies per user, without root-time pip, model downloads or maintainer-script network calls. Preserve user configuration.
- `requirements.txt`: Python dependencies.
- `install.sh`: per-user Linux installer for system dependencies, the virtual environment, local inference runtime and GGUF models. Keep installation instructions synchronized with the runtime requirements; verify downloaded components, preserve user configuration and use sudo only for system packages.
- `Makefile`: local installation, updates and validation shortcuts. Delegate installation to `install.sh`; keep `make check` synchronized with CI validation and restrict cleanup to repository-local caches.
- `.github/workflows/ci.yml`: continuous integration.
- Linux is the primary target platform. Maintain compatibility with supported Python versions; the current CI matrix covers Python 3.11–3.14.
- Existing runtime components include ytmusicapi, yt-dlp, FFmpeg, ffprobe, Node.js and local llama.cpp inference with GGUF models.
- Verify current dependency and CI configuration before relying on version-specific behavior.

## General

- Follow KISS (Keep It Simple), DRY (Don't Repeat Yourself) and YAGNI (You Aren't Gonna Need It).
- Prefer focused, maintainable changes. Avoid unnecessary abstractions and duplication.
- Avoid unnecessary dependencies; prefer the Python standard library when practical.
- Preserve existing functionality and backward compatibility unless explicitly instructed otherwise. Do not remove features without explicit authorization.
- Reuse existing utilities where appropriate.
- Maintain feature parity across all relevant integrated services and local/offline sources. Whenever adding or changing a user-facing function, command, option, report, import, export, or workflow for one service, inspect every other supported service in the same capability family and implement the equivalent behavior in the same change wherever its authorized data and API capabilities permit. Use consistent command syntax, options, output semantics, shared implementation, safety guarantees, and regression coverage. When parity is genuinely impossible or a provider-specific restriction applies, preserve the restriction, provide the closest safe supported alternative, explicitly document the limitation and reason in the CLI/help and documentation as applicable, and disclose it in the pull request and user-facing response. Do not silently omit services or fabricate unavailable data. Include cross-service parity checks in feature reviews and tests; apply the same rule when adding a new service to an existing capability family.
- Address root causes rather than symptoms. Avoid unrelated refactoring.
- Use descriptive names and keep code, comments, documentation and application messages in English.
- Handle errors, interruptions and partial failures gracefully.
- Long-running application operations should provide a shared, optional terminal progress display on stderr. Show active concurrent workers or batch entries as separate sanitized rows aligned after the elapsed timer (stack beneath the header on narrow terminals), including artist, song or album and genre/status when available; do not concatenate multiple entries with pipe delimiters. Bound rows by terminal height and width and clear the whole block before logs, prompts or exit. Use real completed/total counts when available and elapsed timers otherwise; show sanitized current filenames or musical metadata, do not invent percentages or ETA. Preserve ordinary previews, warnings, errors and summaries, pause for input, clean up on exceptions and interruption, support concurrent download workers without independent competing bars, disable live redraws for non-TTY output and preserve strict JSON-only database stdout. Support `--no-progress` and `YTMUSIC_PROGRESS=0` without new dependencies.
- The global `--json` CLI option must emit exactly one strict JSON object on stdout at command completion, preserve native successful database/status objects (including `Show` variants), retain original process exit codes and dry-run/confirmation behavior, and use structured result fields where available rather than parsing formatted text. Preserve remaining ordinary output as message lines, keep live progress, prompts, previews needed for input, diagnostics and inherited subprocess output on stderr, and do not write extra persistent logs. Reject the interactive shell in JSON mode; leave default output unchanged.
- All concurrent worker activity must register through the shared Progress activity/submit interface, with thread-local notes and automatic row cleanup on completion, failure or cancellation. Use bounded ordered parallel reads for independent catalogue jobs with isolated browser-authenticated client sessions; never share mutable authentication/session state between concurrent clients, start nested worker pools, or reorder playlist selection or writes. Client creation remains serial; unsupported client/authentication modes fall back to sequential reads.
- Never expose authentication credentials.
- Never commit personal configuration or musical preferences.
- Do not use real authenticated accounts in automated tests.

## Downloads

- Preserve separate album editions and recordings, including legitimate singles, EPs and remasters.
- Never deduplicate downloads across album directories automatically. Explicit user-requested local hardlink deduplication is allowed for byte-identical complete regular files, preserving every path and rejecting different permissions, ownership or extended attributes. Compare bytes, stage a same-filesystem link and revalidate before atomic replacement; skip hidden/staging, incomplete, empty, non-owned and symbolic-link files. Do not equate catalogue identity or audio similarity with file equality. Warn about shared inode metadata and in-place edits; preserve dry-run and confirmation.
- Do not maintain a persistent download inventory; a derived cache of actual local audio tags with filesystem freshness attributes is allowed, but must never decide whether a download is complete or valid. Explicit per-run retry recipes for incomplete confirmed downloads are allowed; store only failed or unfinished track IDs, unresolved entries, parent target IDs for collection context, manifest repair requirements and relevant settings, never credentials, raw errors or a history of successful files. Revalidate against the filesystem on replay. Version-2 retries must not transfer, tag or convert unlisted tracks; inspect existing audio only to rebuild manifests, and retain the old manifest if unrelated required audio is missing. Preserve version-1 retry compatibility with an explicit whole-target warning.
- Use the filesystem as the source of truth.
- Explicit local album completion may discover catalogue releases from existing audio tags and exact song searches for loose tracks. Count distinct matching song titles with verified artist credits rather than files or hardlinks; require a positive threshold and real catalogue album IDs. Group competing editions or same-artist releases backed by the same matched songs, select one using estimated commercial success or explicit selection, and preserve the ordinary download layout, preview, confirmation, existing-file validation and retry behavior. Do not claim exhaustive catalogue discovery or verified commercial rankings.
- Resume interrupted downloads where possible.
- Do not classify duration mismatches alone as corruption.
- Preserve existing files until replacements are validated.
- Do not delete valid files merely because an alternative recording exists.
- Respect service restrictions and rate limits.
- External film/game soundtrack discovery must read only explicit local sources or authorized read-only APIs, preserve source identities, distinguish curated favorites from liked/rated/owned/played entries, and use real catalogue album IDs. Soundtrack title matches are candidates, not proof of identity or official status: require explicit album selection even for a single candidate or `--yes`, support read-only candidate previews, skip unresolved entries and reuse the ordinary download or verified private playlist import pipeline. Resolve exported pinned film URIs locally against film-level export metadata, and read only explicitly selected Steam collection files, joining AppIDs to authorized game metadata. Preserve distinct selected track IDs; do not re-search them by title. Never scrape private accounts, extract arbitrary ZIP members, or persist source histories/credentials.
- Keep download output compact by default. End confirmed download runs with unique-destination outcome counts, separate recovery/post-processing metrics, and concise sanitized failure reasons. Do not equate observed resume candidates with confirmed resumed bytes or duration warnings with failures. Preserve dry-run safety.
- Preserve native audio formats when requested; avoid unnecessary transcoding.
- Duplicate-size group hashing and read-only full-byte comparison may run with two bounded workers; keep deterministic planning, revalidation, confirmation and atomic link application on the caller thread.
- Ensure parallel downloads remain thread-safe and support graceful cancellation and recovery. Overlap independent I/O through bounded concurrency where provider restrictions allow; preserve dependencies, shared rate limits/cooldowns and serialized SQLite/file publication. Do not parallelize operations that require sequential provider access or shared mutable sessions without safe coordination.
- Standalone FRITZ!NAS MP3 synchronization may convert, transfer and publish distinct case-insensitive destination paths concurrently with the configured bounded worker pool; use private same-directory staging files, safe concurrent directory creation, mount/cancellation checks and no-clobber publication. Keep the helper filesystem-driven without SQLite or a persistent sync inventory. Aggregate outcomes on the caller thread. This exception to serialized file publication applies only to the standalone sync helper, not SQLite or other download and metadata workflows.
- Preserve existing directory organization and playlist generation behavior. Explicit local playlist migration may relocate audio referenced by a selected M3U/M3U8 manifest into its dedicated playlist directory. Validate all source paths before writing, preserve repeated entries and shared originals referenced by other local manifests, never overwrite different files, publish and verify the rewritten manifest before removing source references, and remove only empty source directories. Preserve dry-run and confirmation; retain originals when reference checks are uncertain.

## Metadata

- Prefetch independent uncached local audio probes with bounded workers and shared progress; cache hits do not start probes, same-inode requests coalesce within the bounded window, and all cache access, freshness checks and writes remain on the owning thread. Reject stale results before accepting them. Keep per-file genre replacement and validation sequential.
- Cache actual local audio tags in `audio-tags.sqlite3` for faster reuse. Revalidate device, inode, size, mtime and ctime before reuse; share cache entries across hardlinks, never trust cached tags for stream verification, and prune stale rows only after a successful explicit refresh. Cache only eligible local files; dry-run must not persist audio tag cache changes. Preserve direct-probe fallback.
- Local SQLite inspection and search must be deterministic and read-only, without authentication, inference, cache creation, or acquisition of the writer lock. Restrict database/table/column names to known application caches, bind literal search parameters, limit page sizes, sanitize output, and distinguish cached snapshots from live filesystem state. Never execute arbitrary user-supplied SQL. Standalone database inspection, browse and search commands must emit exactly one strict JSON document on stdout, including empty/missing results and pagination metadata; keep diagnostics on stderr and avoid partial output on failure. Preserve jq compatibility without requiring jq as an application dependency.
- Provide human-readable status reports through explicit `Show ... status` commands using the same read-only payload as the existing JSON status commands. Preserve JSON output for the original commands regardless of TTY, and sanitize text reports. Align every metric value in one report-wide column, with display-cell-aware key padding, preserved nested indentation, a minimum two-space gap and a bounded key width with visible truncation.
- Calendar listening reports must read explicit authorized timestamped source windows, use timezone-aware calendar boundaries, keep sources separate, and distinguish recorded time, completed scrobbles, partial periods and incomplete source coverage. Render only aggregate statistics as private self-contained HTML with escaped text, no remote assets, no raw event persistence, no overwrite and read-only dry runs. Never invent social/global comparisons, first-ever discoveries or missing metadata. Mark overlap unavailable when either set is empty, show shared and combined identity counts and observed prior-period coverage, and distinguish no observed history from genuine zero overlap. For Limusic artist reports use observed linked artist IDs across comparison periods and unambiguous name fallback; follow upstream lead-artist credit handling without guessing identities. Use shared chart columns for labels, visible bar fills and right-aligned numeric values. Render horizontal and vertical chart fills with explicit self-contained SVG geometry and nonzero visible positive extents, keep genuine zeros empty, retain exact accessible values and avoid relying on percentage-sized empty CSS elements; cover all report sources and periods.
- ListenBrainz calendar reports may read explicit weekly/monthly windows (including their previous periods) through at most ten live 1,000-row listens requests, using existing private configuration and shared pacing; require a local history ZIP for yearly reports or larger queries. Preserve same-second repeats across exclusive timestamp cursor boundaries; fail without publishing if a boundary cannot be safely traversed, changes, or the request cap is exhausted. Reuse the timestamped ZIP reader, filter both periods locally, never infer actual duration or complete coverage, and require no credentials for ZIP reports.
- All-month Last.fm and Limusic reports use the same commands and monthly aggregation/publication pipeline as ListenBrainz. Stream authorized Last.fm history or a selected timestamped CSV with a fixed cutoff, or read the Limusic database in a read-only snapshot; reconcile Limusic artist identities independently for each adjacent pair without mutating reusable aggregates. Preserve source-specific coverage, recorded-time semantics, no-overwrite publication, previews and overview refresh. Consume the selected history successfully before publishing.
- All-month ListenBrainz reports read an explicitly supplied history ZIP once, or without a ZIP use the existing private credentials to fetch a bounded recent sample (at most ten 1,000-row API pages) using the same pacing and boundary validation. Only this explicitly sampled mode may stop at the request cap without failing; exclude the unresolved final deferred second, and fail on inconsistent boundaries or request errors. Label the live sample distinctly in HTML, JSON and filenames, flag possible incomplete coverage of its oldest month and the comparison using that month, and suppress misleading deltas for those comparisons. Aggregate by local calendar month using a fixed cutoff. Publish only observed months, compare against the immediately preceding calendar month (unavailable if unobserved), mark current periods partial, and never overwrite existing reports. Skip existing outputs on reruns, preserve read-only previews, report per-month outcomes, and consume the ZIP or bounded live sample successfully before publication.
- Listening report overviews must scan existing regular HTML reports in the selected output directory, including legacy exports, without external requests, raw history or persistent inventories. Extract only known aggregate fields, escape all text, generate encoded relative local links, group like periods, disclose timezone/source/coverage differences and never sum overlapping histories. Refresh the private self-contained index after successful exports and on explicit rebuild; replace only the marked application-owned index atomically, never unrelated index files or individual reports, skip symlinked reports and preserve read-only previews. A failed automatic index update must not invalidate an already saved report. Overview comparison tables must use visible column separators, aligned numeric headers and values, and sticky column headers within keyboard-accessible bounded scroll regions, with printable repeating headers and no external scripts.
- Full Last.fm taste refresh must be recognized without inference or YouTube Music authentication, stream completed scrobbles with a fixed cutoff into an independent all-time aggregate, preserve recent/loved profiles, use documented page sizes and existing request pacing, and publish only after successful full consumption. Do not retain raw listening events or mislabel a partial refresh as complete. Human-readable taste status must distinguish loved-track membership from scrobble counts, label ranking units, and flag listening snapshots with multiple entries but no repeated song identities without inventing counts or silently modifying JSON or cached profiles. Explicit live loved-track refresh must match the full loved collection against streamed available full history by normalized credits/title, rank by observed scrobbles separately from membership, and publish the loved and all-time profiles together only after successful consumption (preserve the prior all-time profile if history is empty). Store only bounded rankings and aggregate coverage; retain up to two unmatched loved-song hints within the existing ten-song prompt limit. Do not query history implicitly during status, recommendations or CSV imports; preserve standalone recent and all-time refresh behavior.
- Combined explicit taste refresh must reuse the standalone Last.fm, ListenBrainz and Limusic handlers before inference or YouTube Music authentication, skip unconfigured sources, preserve independent snapshots and continue across provider failures with a nonzero exit code. Run independent service reads with at most three shared Progress workers, retain sequential requests within each provider and stage only completed bounded aggregate snapshots for serialized publication on the caller thread. Show each service, current refresh phase and processed entry count or item; count completed services only after publication. Cancellation stops new requests and prevents publication of unfinished work; previously committed snapshots remain valid. Target 10,000 recent Last.fm scrobbles (200 rows/page) and a bounded recent ListenBrainz sample of at most ten 1,000-row pages using existing exclusive-cursor boundary validation, excluding the unresolved final second if capped. Never label this sample full history. Loved/hated collections retain full paginated refreshes within existing safety limits; explicit local inputs replace live access for their provider, without inferring feedback from listening history. Preserve standalone smaller recent requests, dry-run, structured per-service outcomes and read-only status commands.
- Explicit taste refresh may read authorized Last.fm history or the current user's Limusic listens/listen_songs tables read-only, with separate recent/loved and time-window profiles. Store only bounded aggregate rankings and counts in a private lock-protected cache, no raw events, per-play timestamps, credentials or account settings; do not sum overlapping sources or refresh during status reads. Keep dry-run read-only and distinguish event counts, time heard, genre coverage and name-based identities.
- Explicit ListenBrainz taste refresh uses the documented bounded recent listens endpoint (up to 1,000 per request; the combined refresh may use the bounded ten-page sample above) and paginated love/hate feedback, or a user-selected history ZIP containing monthly listen JSONL files. Do not paginate the entire live listening history, extract archive files, persist raw listens or infer full coverage from a ZIP. Keep positive and negative feedback separate from play counts and other sources; negative hints apply only to songs, not artists or genres. Read live credentials from private user-owned `listenbrainz.json` (username and optional token), rejecting symlinks, additional hardlinks and group/other access; support explicit environment overrides without reusing a saved token for a different username. Never copy credentials into caches, metrics or logs. Offline imports do not read credentials. Use shared minimum 1.2-second provider spacing, honor rate-limit headers, publish only after successful consumption, and preserve read-only previews and status.
- Status commands must distinguish cached name-based catalogue counts from verified identities, metadata completeness from accuracy, and targeted artwork filename presence from validated images. Aggregate operational request metrics may store only fixed action names, attempt counts, fixed numeric outcome categories and aggregate observation/request durations, intervals and timestamps in a lock-protected local cache; calculate observed rates from measured same-action start intervals, never extrapolate from a single response duration, preserve legacy counts without inventing details, use consistent labels, units and aligned values for every action, distinguish observed rates from configured spacing, exclude dry runs and benchmarks, support YTMUSIC_METRICS=0, and never write metrics during status reads.
- Serialize all persistent SQLite schema creation and write transactions through the shared configuration-directory `sqlite-write.lock` using Linux advisory flock; hold it through commit/rollback, release on exceptions and process exit, retain the lock inode, support same-thread nesting and bounded waiting. Do not hold the lock during inference, network requests or downloads.
- Artwork requests may use bounded concurrent workers (four jobs; at most two image requests per image origin and one metadata request per Wikimedia API host), with shared thread-safe cooldowns, coalesced in-flight identities and main-thread publication. Allow HTTPS redirects from Cover Art Archive to Archive-managed domains/subdomains, not arbitrary external hosts; preserve bounded content and image validation.
- Artwork maintenance must use existing local tags and provider identities, preserve existing artwork and audio, retain source/license attribution, verify image bytes and publish without overwriting. Last.fm metadata may supply IDs, but its API license excludes artwork; never download Last.fm images or scrape its pages. Use independent permitted artwork providers, bounded HTTPS requests and read-only previews. Retry transient artwork errors at most once per request; do not suppress unrelated targets after a timeout. Honor provider-specific Retry-After; briefly defer only hosts with repeated exhausted transient requests, and retry deferred targets once after other targets. Distinguish deferred targets, missing identities, absent images and actual failures. Try permitted smaller images and independently verified alternate identity endpoints without weakening attribution or identity checks. Before deferring image jobs, try independent TheAudioDB artwork with matching MusicBrainz IDs; prioritize the alternative during the deferred retry. For albums without an ID, allow a single exact returned artist/title row with a valid TheAudioDB album ID before MusicBrainz; if it lacks an MBID but has eligible artwork, use the provider-native ID in a distinct cache namespace and never send it to MBID endpoints. Count all exact rows when checking ambiguity. Do not override existing IDs or claim edition certainty. Preserve version-1 MBID artwork caches. Report per-run logical identity/image lookup outcomes and published images by provider (not HTTP attempt counts), distinguish disabled sources and received images from saved files, and expose the same counts as a structured JSON artwork summary. Artist images require a matching existing artist MBID or a unique independently corroborated Wikidata artist QID obtained from exact artist and local album labels/aliases linked by performer claims; do not accept name-only matches or ambiguous returned identities. Cache QID images separately. After album and artist provider passes, allow a validated JPEG/PNG from a consistent canonical parent artist directory as an explicitly marked album display fallback, with retained attribution, scope and byte digest. Use separate folder image/sidecar names, preserve all existing artwork and permit genuine covers to be added later without overwriting the fallback. Do not count verified artist fallbacks as genuine album covers; report distinct cover, fallback-only and visual filename coverage in status. Show active provider in artwork progress rows. Retain TheAudioDB source/rights notices and use documented free development endpoints with shared minimum 2.1-second metadata spacing and cooldowns. Cache actual validated image bytes with provenance and integrity checks by album/artist entity ID, not per track or as a download inventory. Keep editions and artist photos distinct; never invent IDs or treat artist photos as album covers.
- Preserve valid existing metadata by default.
- Support explicit metadata replacement. Replace metadata only when explicitly requested or when necessary to correct invalid information.
- Prefer verified catalogue information over AI-generated assumptions.
- Resolve genres primarily per album, then artist.
- Prefer recognized Last.fm community album tags when available, then MusicBrainz album genres; use artist tags as hints, not verified album classifications. Persist normalized, curated genre evidence with source and expiry in the existing lock-protected cache; never persist API keys or raw listening histories. Use bounded read-only Last.fm requests, reject redirects and mismatched entities, respect explicit metadata opt-out, and use non-blocking cooldowns on service failure. Allow explicit history-based cache warming without audio, playlist, inference or YouTube Music authentication; previews must not persist cache writes.
- Use MusicBrainz where appropriate without blocking retries. Serialize MusicBrainz (2.0s minimum start spacing) and all Last.fm operations (1.2s shared spacing) across same-user assistant processes using private per-boot provider locks and monotonic deadlines separate from SQLite locks. Honor Retry-After and shared cooldowns, skip busy or cooling-down providers rather than wait through outages, reject unsafe state and never store credentials in pacing files. Live previews must obey provider pacing without persisting cache metrics.
- Use local AI as a fallback for genre classification where appropriate. Use temperature zero specifically for genre inference in both backends and advance the genre classifier version when sampling or classification behavior changes. Do not change other inference defaults. Constrain output to a curated vocabulary plus catalogue evidence; treat artist genres as hints for album-level classification, retain source/provenance and model/version-aware cache records, and respect explicit local corrections. Abstain rather than invent genres.
- Explicit genre-only refresh should batch four distinct uncached album/artist contexts per local AI request by default, allow bounded batch sizes 1–128 and split oversized prompts, provide a read-only doubling-step benchmark of 4/8/16/32/64/128 on equal local contexts including fallback, exact/unordered/primary output agreement, a repeated identical baseline, cached album-level catalogue overlap where available (no live lookups or reference leakage into the model prompt), and maximum actual releases per model call, select by measured elapsed time with at least baseline nonempty coverage and no additional row retries (agreement is diagnostic, never an accuracy proxy or eligibility gate), reuse pending release results, validate responses by per-release IDs and vocabulary, and retry missing/ambiguous rows individually. Keep external provider rate limits and SQLite/file writes sequential; progress counts completed files, not queued requests.
- Explicit genre-only library refresh may replace existing genre tags but must not download, rename, reorganize, or change unrelated tags or media streams. Stage and verify output, preserve originals when verification fails, skip symbolic links and unsafe hard-linked files, and keep previews non-destructive. Deliberately preserved multiply linked user-owned regular files are nonfatal skips, not failed updates; count each skipped path separately, bypass unnecessary genre classification, and preserve the shared inode. Recheck before writing and retain genuine verification and write failures.
- Preserve legitimate Unicode characters in filenames and metadata.
- Never invent catalogue identifiers, release dates or recording information.
- Preserve valid M3U playlists and consistent directory structures.

## Local AI

- Use local llama.cpp models.
- Do not introduce cloud AI dependencies or require external AI services, subscriptions or API keys for inference.
- Validate structured model output before executing actions.
- Handle malformed or incomplete model responses gracefully.
- Never invent catalogue identifiers.
- Treat model-generated catalogue information as unverified.
- Use SQLite for musical knowledge, preferences and revalidated derived local audio metadata, never for download tracking or a persistent download inventory.
- Minimize unnecessary inference requests.
- Preserve musical preferences between sessions. Supply bounded local aggregate taste hints to playlist discovery and candidate ranking, prioritizing explicitly loved Last.fm tracks over listening evidence. Select only the newest Last.fm snapshot per scope, keep Limusic time windows separate, never sum overlapping histories, and never override explicit request constraints or catalogue verification. Pass only musical names to local inference, not raw events, credentials, paths or account data; do not implicitly refresh sources.

## Playlist management

- Create unlisted playlists by default, except new Spotify Account data imports, private, collaborative or unknown-visibility Spotify sources, and explicit private imports, which create private destinations. Allow private-source imports to merge into existing private or unlisted playlists, never public or unknown-visibility destinations. Preserve existing visibility.
- Read live private Spotify playlists only through authorized, read-only OAuth access; also support user-provided local Account data exports without Spotify API requests. Never change Spotify source visibility to obtain access. Resolve quoted playlist names against the authorized user's library or local export and reject ambiguous matches.
- Merge imports into uniquely named editable destination playlists instead of overwriting or renaming. Preserve existing entries and account settings; add only missing occurrences when preserving intentional repeats, and verify results. Reject ambiguous destinations and recheck before writing.
- Preserve existing playlist contents unless modifications are requested.
- Prefer liked songs where appropriate.
- Preserve preview and dry-run functionality.
- Avoid unintended duplicate playlist entries without removing intentionally repeated entries.
- For successful-song additions and recommendations, prefer original recordings and group conservatively by normalized title and artist credits when release variants are identifiable. Use available YouTube Music views and artist top-song placement as estimates, fall back to catalogue order and never invent chart or sales data. Include a second version only when a specific remix independently qualifies on available catalogue evidence or the user explicitly names the version. Recheck duplicates before adding and preserve existing entries.
- Verify catalogue matches before adding songs.
- Do not perform destructive account operations without explicit authorization.

## Security and privacy

- Never expose authentication credentials, cookies, OAuth tokens or personal configuration.
- Never commit personal musical preferences, authenticated session data or Spotify Account data exports. Read only required playlist JSON from exports and never extract arbitrary ZIP members.
- Keep sensitive files excluded through `.gitignore`.
- Never use real authenticated accounts in automated tests.
- Sanitize untrusted input and filenames; avoid unsafe shell execution and path traversal.
- Preserve restrictive permissions on authentication files.
- Installer browser discovery must inspect only current-user profile and cookie-store file metadata, never open or decrypt browser cookie databases. Request explicit consent for supported request-header setup, hide credential input, and preserve existing authentication.
- Do not publish private repository content externally or change repository visibility without authorization.

## Debugging

1. Inspect relevant implementation, logs and reproduction steps.
2. Identify the root cause or clearly describe remaining uncertainty.
3. Consider interactions with existing functionality.
4. Implement the smallest reliable correction.
5. Check relevant edge cases and regressions.
6. Explain what changed and why.

Distinguish confirmed facts from assumptions. Never claim that a bug has been fixed or a test has passed without appropriate evidence.

## Quality assurance

- Add regression tests for bug fixes.
- Mock external API requests and authenticated services.
- Verify dry-run safety.
- Verify cancellation and error handling.
- Cover relevant malformed metadata, unavailable catalogue entries, network failures and interrupted operations.
- Maintain compatibility with supported Python versions.
- Do not weaken tests merely to make them pass.
- Update relevant MkDocs pages, README.md as appropriate and CHANGELOG.md for relevant changes.

Prefer `make check` from the repository root (use `PYTHON` to select the development interpreter). It runs Bash syntax validation and the existing Python CI validation commands:

```sh
bash -n install.sh
bash -n scripts/build-release.sh
python3 -m py_compile ytmusic-assistant
python3 -m py_compile ytmusic_download.py
python3 -m py_compile ytmusic_reports.py
python3 -m pytest -q
```

Run pytest when tests are available. Clearly distinguish tests actually executed from tests merely recommended. Report any environmental limitations or skipped tests.

For private repositories, GitHub Actions/CI is optional and its absence or lack of reported checks is not a completion or merge blocker. Do not wait for, poll repeatedly, or require private-repository CI. Run local validation when the execution environment permits, address known failures, and explicitly disclose checks that could not be run. Keep existing CI workflows intact for environments where they are available. This exception does not authorize direct commits to main or merging without the repository owner's authorization.

## Documentation

- Keep the concise README and MkDocs pages synchronized with implemented functionality. Include examples for each supported command family, CLI option, installer flag and Makefile target in `docs/commands.md`; update relevant guide pages and navigation. Use `make docs-build` for strict documentation validation when available. Keep MkDocs optional and separate from runtime dependencies. Install documentation dependencies into a dedicated ignored repository-local `.venv-docs/` virtual environment; use its interpreter for build and preview. Respect PEP 668 and do not require system pip overrides. Build and preview must not automatically download dependencies. Generated documentation must work from local file URLs with full-text search, local assets and system fonts; avoid automatic external requests, analytics, remote fonts and repository-statistics lookups. Preserve explicit HTML links and the offline/search plugin configuration. Verify offline browsing and search after documentation tooling changes where possible.
- Update CHANGELOG.md for relevant changes.
- Document new options, dependencies and configuration changes.
- Provide practical, copyable Linux command examples. Use descriptive Markdown subheadings and separate code blocks for distinct command examples instead of explanatory shell comments in large example blocks. Preserve comments inside actual scripts.
- Do not document functionality that has not been implemented.
- Preserve existing documentation unless it is incorrect or obsolete.

## Git and GitHub

- Inspect the current repository and relevant branch before suggesting changes.
- Prefer focused, atomic commits with descriptive English commit messages.
- Review changes for credentials and unrelated modifications before committing.
- Never overwrite unrelated user modifications.
- Do not commit or push unless requested.
- Do not force-push, rewrite history, delete branches or merge pull requests without authorization.
- All repository changes, including documentation, configuration, CI, releases and small fixes, must be prepared on a separate branch and submitted as a pull request targeting `main`. Never commit or push directly to `main`, even if GitHub permits it. Leave merging to the repository owner unless explicitly authorized to merge a particular pull request.
- GitHub rejected server-side ruleset enforcement for this private repository (HTTP 403, plan restriction). PR-only development is a mandatory project convention, not a substitute for server-enforced branch protection. Preserve repository privacy; do not change visibility or billing to enable protection without explicit authorization. Do not bypass this convention when CI is unavailable; disclose validation limitations.

## External dependencies

- Prefer official documentation and upstream repositories.
- Verify current API signatures and supported options when relevant; do not introduce workarounds based solely on outdated information.
- Check upstream issues when investigating dependency-related failures.
- Consider version-specific behavior and avoid obsolete workarounds.
- Respect upstream service restrictions.

## Communication and deliverables

- Be direct, technical and precise. Avoid unnecessary introductory explanations.
- Provide actionable solutions rather than generic advice. Prefer complete implementations and copyable commands.
- When presenting code changes, provide a unified diff, complete replacement function or complete affected file as appropriate.
- Do not use placeholders in code intended to be directly usable.
- Include necessary imports, dependencies and related changes.
- Do not request information already available in the repository or project conversations.
- Make reasonable implementation decisions independently when safe.
- Clearly disclose assumptions, limitations, unverified behavior and outstanding problems.
- Never claim to have edited, committed, pushed or tested code unless the action was actually performed.

The objective is a reliable, privacy-conscious, locally operated music assistant without sacrificing existing functionality or introducing unnecessary complexity.
