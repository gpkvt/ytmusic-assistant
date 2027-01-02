# Development and maintenance

## Pull-request-only development

All changes must use a separate branch and a pull request targeting `main`, including documentation and release preparation. Never push changes directly to `main`. Review the changes and run `make check` where available before requesting a merge. The repository owner decides when to merge.

The repository is public, so every commit, branch, pull request and CI log is world-readable; never include credentials or personal data. The pull-request workflow is a project convention that applies whether or not server-side branch protection is configured, including when CI is unavailable.

## Makefile shortcuts

With GNU Make installed (`sudo apt install make` on Debian/Ubuntu), run these commands from the repository root:

```bash
make                         # Show available targets
make install                 # Pull, then run the full installer, including local AI
make install UPDATE=0        # Full installer without pulling
make install-current         # Same, without clearing the terminal
make install MODEL=small     # Select the lightweight GGUF model
make install-dry-run         # Preview installation
make update                  # Reinstall, skipping system packages
make dev-deps                # Install Python dependencies and pytest
make syntax                  # Bash and Python syntax checks
make check                   # Syntax checks and pytest
make test                    # Regression tests only
make clean                   # Remove repository Python/pytest caches
```

`make install` clears the terminal, pulls with fast-forward only and runs the full installer. It stops before installing if the pull fails, and skips the pull in an extracted release archive. The application has no background process, so nothing is restarted.

`make update` reruns the installer with `--skip-system` using the current checkout. It updates Python dependencies and application files, reuses the configured model by default, and does not pull Git changes automatically. `MODEL`, `PYTHON` and `BUILD_JOBS` can be overridden on the command line. For example, `make install MODEL="/path/to/my model.gguf" BUILD_JOBS=4` selects an existing model. Install and update targets delegate to `install.sh`; they preserve user data. The clean target removes only the named repository-local caches, not the installed application, models, configuration or music.

## Semantic versioning and releases

`VERSION` is the canonical application version. Stable version numbers use `MAJOR.MINOR.PATCH`: major for incompatible public interface changes, minor for backward-compatible features, patch for backward-compatible fixes. While the major version is zero, the project is in initial development; increment minor for incompatible changes as well. This workflow accepts stable three-component versions only, not SemVer prerelease or build-metadata suffixes.

### Check the current version

```bash
cat VERSION
python3 ytmusic-assistant --version
```

### Build release files locally

From a clean committed checkout, with Git, GNU tar/gzip and `dpkg-deb` available:

```bash
make check
make release-build
(cd dist && sha256sum -c SHA256SUMS)
```

The build checks `VERSION` and a matching `## VERSION` changelog heading, packages tracked sources only, and writes the `.deb`, `.tar.gz`, `SHA256SUMS` and release notes to ignored `dist/`. The package uses architecture `all` because it contains Python and shell source, not native binaries. Runtime dependencies are prepared separately by the user. Local builds do not publish anything. Use a fresh `dist/` or check the exact versioned artifact names if earlier builds remain there.

### Prepare the next release

Choose the next version, edit `VERSION`, and move the relevant `## Unreleased` entries in `CHANGELOG.md` into a heading for that exact version (for example `## 0.2.0`). Keep a new empty Unreleased heading. Commit the reviewed changes and run the local validation and build. Never modify a version already published; increment the appropriate component instead.

### Trigger a GitHub release

After reviewing the committed version and confirming that its release is intended:

```bash
version=$(cat VERSION)
git tag -a "v$version" -m "Release v$version"
git push origin "v$version"
```

`.github/workflows/release.yml` runs for pushed version tags. It rejects mismatches, runs the test suite, builds both packages, verifies checksums, and publishes them with version-specific changelog notes through GitHub Releases. Only the publishing job has repository contents write permission. The workflow does not change repository visibility. An existing release is not overwritten. If the workflow fails, no automated release appears until a release workflow succeeds; the assets can still be built locally. Do not tag or publish without authorization.

## Dependency updates

The assistant checks whether its virtual-environment yt-dlp installation requires updating.

Automatic update checks are normally limited to once every 24 hours.

Update manually:

```bash
~/.local/share/ytmusic-assistant/venv/bin/python \
    -m pip install --upgrade 'yt-dlp[default]'
```

Update ytmusicapi:

```bash
~/.local/share/ytmusic-assistant/venv/bin/python \
    -m pip install --upgrade ytmusicapi
```

Display the installed versions:

```bash
~/.local/share/ytmusic-assistant/venv/bin/yt-dlp --version

~/.local/share/ytmusic-assistant/venv/bin/python \
    -m pip show ytmusicapi

ffmpeg -version

node --version
```

System dependencies remain managed by the distribution's package manager.

## Development and validation

From the repository root (use a development virtual environment):

```bash
make dev-deps PYTHON=python
make check PYTHON=python
```

Alternatively, run the underlying commands directly:

```bash
python -m pip install -r requirements.txt pytest
bash -n install.sh
python -m py_compile ytmusic-assistant ytmusic_download.py
# Run when a tests/ directory is present:
python -m pytest -q
```

The GitHub Actions workflow is configured to validate syntax and run tests on Python 3.11–3.14. Checks must pass before merging. Use `make check` locally before pushing, and when CI is unavailable. Use an isolated development virtual environment to avoid unrelated pytest plugins from the system Python installation. Automated tests must mock external services, not use real authenticated accounts. See [AGENTS.md](https://github.com/gpkvt/ytmusic-assistant/blob/main/AGENTS.md) for development rules.

## Build and preview the documentation

MkDocs is an optional development dependency, separate from the application's runtime requirements. `make docs-deps` creates or reuses the repository-local `.venv-docs/` virtual environment, installing the documentation dependencies there instead of modifying system Python. From the repository root:

```bash
make docs-deps && make docs-build && xdg-open site/index.html
```

If virtual environment creation fails on Debian/Ubuntu, install `python3-venv` (or the matching package for the selected interpreter, such as `python3.12-venv`):

```bash
sudo apt install python3-venv
make docs-deps
```

The build and preview targets always use `.venv-docs/bin/python`; no activation is required. They do not install dependencies or access package indexes, so they can be run offline after setup. Do not bypass PEP 668 with `--break-system-packages`.

The strict build generates a self-contained `site/` directory. Open `index.html` directly from the filesystem (`file://`), even without network connectivity. Material for MkDocs includes the offline and search plugins: the search index and search scripts are shipped with the site, and page links use explicit HTML filenames. System fonts avoid Google Fonts requests; the theme does not load repository statistics, analytics or instant navigation. Ordinary external reference links still require internet access if followed. The initial dependency installation requires connectivity or locally available packages; subsequent builds need no external assets.

The documentation follows the operating system's light/dark preference by default. Use the palette icon beside search to switch between system, light and dark modes. The bundled theme and icons work offline; no additional dependencies are required.

To distribute the documentation for offline use, copy or archive the **entire** `site/` directory, not just `index.html`. Verify offline operation by disconnecting from the internet, opening `site/index.html`, searching for `complete-albums` and `refresh-tag-cache`, and following a search result. Browser JavaScript must be enabled.

For live editing:

```bash
make docs-serve
```

Open http://127.0.0.1:8000/ while the preview server is running. `make docs-clean` removes only the generated directory. Override `PYTHON` when creating the documentation environment (for example, `make docs-deps PYTHON=python3.12`). `make docs-clean` preserves `.venv-docs/`. No GitHub Pages deployment or public hosting is configured. Do not deploy a hosted site without explicit approval. Update the relevant page and the command reference whenever adding or changing a CLI option or operation.
