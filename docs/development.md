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

MkDocs is an optional development dependency, separate from the application's runtime requirements. From the repository root in a development virtual environment:

```bash
make docs-deps
make docs-build
make docs-serve
```

Open http://127.0.0.1:8000/ while the preview server is running. The strict build generates `site/`; `make docs-clean` removes only that generated directory. Override `PYTHON` to select the environment. No GitHub Pages deployment or public hosting is configured. Keep the documentation private unless publication is explicitly approved. Update the relevant page and the command reference whenever adding or changing a CLI option or operation.
