#!/usr/bin/env bash
# Build release artifacts from a committed, clean checkout.
set -euo pipefail
umask 022
cd "$(dirname -- "$0")/.."
version=$(cat VERSION)
[[ "$version" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] || { echo "VERSION must be MAJOR.MINOR.PATCH" >&2; exit 1; }
[[ $# -le 1 && ( $# -eq 0 || "$1" == "v$version" ) ]] || { echo "Release tag must match v$version" >&2; exit 1; }
git diff --quiet HEAD -- || { echo "Commit tracked changes before building a release." >&2; exit 1; }
grep -Fxq "## $version" CHANGELOG.md || { echo "Missing changelog section for $version" >&2; exit 1; }

name="ytmusic-assistant-$version"
deb_name="ytmusic-assistant_"$version"_all.deb"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/out" "$work/deb/DEBIAN" "$work/deb/usr/bin" "$work/deb/usr/share/ytmusic-assistant" "$work/deb/usr/share/doc/ytmusic-assistant"
# Only explicitly approved tracked source paths enter the archive.
git archive --format=tar --prefix="$name/" HEAD -- \
    VERSION PR_NUMBER LICENSE README.md AGENTS.md CHANGELOG.md Makefile install.sh \
    ytmusic-assistant ytmusic_download.py ytmusic_listening.py ytmusic_reports.py sync_mp3.py requirements.txt requirements-docs.txt \
    mkdocs.yml docs tests scripts completions man .github .gitignore | gzip -n > "$work/out/$name.tar.gz"
tar -xzf "$work/out/$name.tar.gz" -C "$work"
source="$work/$name"
share="$work/deb/usr/share/ytmusic-assistant"
doc="$work/deb/usr/share/doc/ytmusic-assistant"
install -m 755 "$source/ytmusic-assistant" "$source/install.sh" "$share/"
install -m 644 "$source/ytmusic_download.py" "$source/ytmusic_listening.py" "$source/ytmusic_reports.py" "$source/sync_mp3.py" "$source/requirements.txt" "$source/VERSION" "$source/PR_NUMBER" "$share/"
install -d -m 755 "$work/deb/usr/share/zsh/vendor-completions"
install -m 644 "$source/completions/_ytmusic-assistant" "$work/deb/usr/share/zsh/vendor-completions/"
install -d -m 755 "$work/deb/usr/share/man/man1"
gzip -n -c "$source/man/ytmusic-assistant.1" > "$work/deb/usr/share/man/man1/ytmusic-assistant.1.gz"
install -m 644 "$source/README.md" "$source/CHANGELOG.md" "$source/mkdocs.yml" "$source/requirements-docs.txt" "$doc/"
# Debian expects the license text at this path.
install -m 644 "$source/LICENSE" "$doc/copyright"
cp -r "$source/docs" "$doc/docs"
# Package-managed code, user-owned runtime. No root-time pip, downloads, or model setup.
cat > "$work/deb/usr/bin/ytmusic-assistant" <<'LAUNCHER'
#!/bin/sh
set -eu
source=/usr/share/ytmusic-assistant
app="$HOME/.local/share/ytmusic-assistant"
case "$*" in
    --version|-h|--help) exec /usr/bin/python3 "$source/ytmusic-assistant" "$@" ;;
esac
if [ ! -x "$app/venv/bin/python" ]; then
    echo "Run ytmusic-assistant-setup as your normal user first." >&2
    exit 1
fi
export PATH="$app/bin:$HOME/.local/bin:$PATH"
exec "$app/venv/bin/python" "$source/ytmusic-assistant" "$@"
LAUNCHER
cat > "$work/deb/usr/bin/ytmusic-assistant-setup" <<'SETUP'
#!/bin/sh
exec bash /usr/share/ytmusic-assistant/install.sh --skip-system --runtime-only "$@"
SETUP
chmod 755 "$work/deb/usr/bin/"*
cat > "$work/deb/DEBIAN/control" <<CONTROL
Package: ytmusic-assistant
Version: $version
Architecture: all
Maintainer: gpkvt <gpkvt@users.noreply.github.com>
Section: sound
Priority: optional
Depends: python3 (>= 3.11), python3-venv, ffmpeg, git, curl, ca-certificates, build-essential, cmake, libcurl4-openssl-dev, pkg-config, xz-utils
Description: Local natural-language YouTube Music assistant
 Manage playlists, downloads and local audio metadata.
 Run ytmusic-assistant-setup as a normal user to prepare Python dependencies,
 a compatible JavaScript runtime and local AI model.
CONTROL
dpkg-deb --root-owner-group --build "$work/deb" "$work/out/$deb_name"
[[ "$(dpkg-deb -f "$work/out/$deb_name" Version)" == "$version" ]]
[[ "$(dpkg-deb -f "$work/out/$deb_name" Architecture)" == all ]]
# Export the matching version's release notes.
awk -v heading="## $version" '$0 == heading {active=1; next} active && /^## / {exit} active {print}' CHANGELOG.md > "$work/out/release-notes.md"
(cd "$work/out"; sha256sum -- "$name.tar.gz" "$deb_name" > SHA256SUMS)
mkdir -p dist
for file in "$work/out/"*; do
    install -m 644 "$file" "dist/$(basename "$file")"
done
printf 'Release artifacts built in dist/ for v%s\n' "$version"
