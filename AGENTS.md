# Development instructions

## General

- Follow the KISS principle.
- Prefer focused, maintainable changes.
- Avoid unnecessary dependencies.
- Preserve existing functionality.
- Never expose authentication credentials.
- Never commit personal configuration or musical preferences.
- Do not use real authenticated accounts in automated tests.

## Downloads

- Preserve separate album editions and recordings.
- Never deduplicate downloads across album directories.
- Do not maintain a persistent download inventory.
- Use the filesystem as the source of truth.
- Resume interrupted downloads where possible.
- Do not classify duration mismatches alone as corruption.
- Preserve existing files until replacements are validated.
- Respect service restrictions and rate limits.
- Keep download output compact by default.

## Metadata

- Preserve valid existing metadata by default.
- Support explicit metadata replacement.
- Prefer verified catalogue information.
- Resolve genres primarily per album, then artist.
- Do not perform blocking MusicBrainz retries.
- Preserve legitimate Unicode characters in filenames.

## Local AI

- Use local llama.cpp models.
- Do not introduce cloud AI dependencies.
- Validate structured model output.
- Never invent catalogue identifiers.
- Use SQLite only for musical knowledge and preferences.

## Quality assurance

- Add regression tests for bug fixes.
- Mock external API requests.
- Verify dry-run safety.
- Verify cancellation and error handling.
- Update README.md and CHANGELOG.md for relevant changes.
