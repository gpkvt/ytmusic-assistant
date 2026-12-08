# Development and maintenance

## Makefile shortcuts

With GNU Make installed (`sudo apt install make` on Debian/Ubuntu), run these commands from the repository root:

```bash
make                         # Show available targets
make install                 # Full installer, including local AI
make install MODEL=small     # Select the lightweight GGUF model
make install-dry-run         # Preview installation
make update                  # Reinstall, skipping system packages
make dev-deps                # Install Python dependencies and pytest
make syntax                  # Bash and Python syntax checks
make check                   # Syntax checks and pytest
make test                    # Regression tests only
make clean                   # Remove repository Python/pytest caches
```

`make update` reruns the installer with `--skip-system` using the current checkout. It updates Python dependencies and application files, reuses the configured model by default, and does not pull Git changes automatically. `MODEL`, `PYTHON` and `BUILD_JOBS` can be overridden on the command line. For example, `make install MODEL="/path/to/my model.gguf" BUILD_JOBS=4` selects an existing model. Install and update targets delegate to `install.sh`; they preserve user data. The clean target removes only the named repository-local caches, not the installed application, models, configuration or music.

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

The GitHub Actions workflow is configured to validate syntax and run tests on Python 3.11–3.14. Private-repository workflow quota can prevent jobs from running; use `make check` locally when CI is unavailable. A quota-blocked run is not evidence that the regression tests failed. Use an isolated development virtual environment to avoid unrelated pytest plugins from the system Python installation. Automated tests must mock external services, not use real authenticated accounts. See [AGENTS.md](https://github.com/gpkvt/ytmusic-assistant/blob/main/AGENTS.md) for development rules.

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

To distribute the documentation privately, copy or archive the **entire** `site/` directory, not just `index.html`. Verify offline operation by disconnecting from the internet, opening `site/index.html`, searching for `complete-albums` and `refresh-tag-cache`, and following a search result. Browser JavaScript must be enabled.

For live editing:

```bash
make docs-serve
```

Open http://127.0.0.1:8000/ while the preview server is running. `make docs-clean` removes only the generated directory. Override `PYTHON` when creating the documentation environment (for example, `make docs-deps PYTHON=python3.12`). `make docs-clean` preserves `.venv-docs/`. No GitHub Pages deployment or public hosting is configured. Keep the documentation private unless publication is explicitly approved. Update the relevant page and the command reference whenever adding or changing a CLI option or operation.
