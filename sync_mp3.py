#!/usr/bin/env python3
"""Add missing MP3 files to a mounted FRITZ!NAS USB drive."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

from ytmusic_download import Progress, progress_text

AUDIO_SUFFIXES = {".mp3", ".flac", ".m4a", ".aac", ".opus", ".ogg",
                  ".oga", ".webm", ".wav", ".wma", ".aiff", ".aif",
                  ".alac", ".mka", ".mp4"}


def command(args):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, errors="replace")
    if result.returncode:
        raise RuntimeError(f"{args[0]}: {progress_text(result.stderr or result.stdout)}")
    return result.stdout


def destination_for(host, share, drive):
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    root = runtime / "gvfs" / f"smb-share:server={host.lower()},share={share.lower()}"
    if not root.is_dir():
        raise RuntimeError(f"SMB share not mounted; run gio mount smb://{host}/{share}")
    candidates = [p for p in root.iterdir()
                  if p.name.casefold().startswith(drive.casefold())
                  and not p.is_symlink() and p.is_dir()]
    if len(candidates) != 1:
        raise RuntimeError(f"Expected one drive matching {drive!r}; use --destination "
                           "with the exact mounted drive directory")
    return candidates[0]


def mounted_identity(root):
    if not root.is_dir() or root.is_symlink():
        raise RuntimeError("Destination must be an existing mounted drive directory")
    fstype = command(["findmnt", "-n", "-o", "FSTYPE", "--target", str(root)]).strip()
    if fstype not in {"cifs", "smb3", "fuse.gvfsd-fuse"}:
        raise RuntimeError(f"Destination is not on an SMB/GVFS mount ({fstype})")
    info = root.stat()
    return info.st_dev, info.st_ino


def check_directory(root, parent, create=False):
    """Reject symlinked or non-directory components; never create the drive root."""
    current = root
    for part in parent.relative_to(root).parts:
        current = current / part
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            if not create:
                return
            current.mkdir(exist_ok=True)
            mode = current.lstat().st_mode
        if not stat.S_ISDIR(mode):
            raise RuntimeError(f"Unsafe destination directory: {current}")


def existing(root, target):
    check_directory(root, target.parent)
    try:
        info = target.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_size == 0:
        raise RuntimeError(f"Unsafe or empty existing destination: {target}")
    return True


def scan(source):
    """Group by case-insensitive output name for typical FAT/SMB destinations."""
    groups = defaultdict(list)

    def fail(error):
        raise error

    with Progress("Scanning music library") as progress:
        for directory, dirs, names in os.walk(source, onerror=fail, followlinks=False):
            folder = Path(directory)
            dirs[:] = sorted(d for d in dirs if not d.startswith(".")
                             and not (folder / d).is_symlink())
            for name in sorted(names):
                path = folder / name
                if name.startswith(".") or path.suffix.lower() not in AUDIO_SUFFIXES:
                    continue
                progress.note(path.relative_to(source))
                info = path.lstat()
                if stat.S_ISREG(info.st_mode) and info.st_size:
                    relative = path.relative_to(source).with_suffix(".mp3")
                    groups[str(relative).casefold()].append((path, relative))
                progress.advance()
    return groups


def plan(source, root):
    pending, failures = [], []
    skipped = 0
    groups = scan(source)
    with Progress("Checking destination", len(groups)) as progress:
        for _, group in sorted(groups.items()):
            progress.note(group[0][1])
            try:
                # A native MP3 wins over an alternate encoding of the same path.
                if len({relative for _, relative in group}) != 1:
                    raise RuntimeError(f"Case-insensitive path collision: {group[0][1]}")
                native = [entry for entry in group if entry[0].suffix.lower() == ".mp3"]
                choices = native or group
                if len(choices) != 1:
                    raise RuntimeError(f"Multiple sources for {group[0][1]}")
                path, relative = choices[0]
                target = root / relative
                if existing(root, target):
                    skipped += 1
                else:
                    pending.append((path, target))
            except (OSError, RuntimeError) as error:
                failures.append(str(error))
            finally:
                progress.advance()
    return pending, skipped, failures


def probe(path):
    return json.loads(command(["ffprobe", "-v", "error", "-show_streams",
                               "-show_format", "-of", "json", str(path)]))


def validate_mp3(path):
    data = probe(path)
    if (data.get("format", {}).get("format_name") != "mp3"
            or not any(s.get("codec_type") == "audio" and s.get("codec_name") == "mp3"
                       for s in data.get("streams", []))):
        raise RuntimeError("Output is not an MP3 audio file")
    if path.stat().st_size == 0:
        raise RuntimeError("Empty MP3 output")


def convert(source, output, quality):
    if source.suffix.lower() == ".mp3":
        shutil.copyfile(source, output)
    else:
        streams = probe(source).get("streams", [])
        art = next((s for s in streams if s.get("codec_type") == "video"
                    and s.get("disposition", {}).get("attached_pic") == 1), None)
        args = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y",
                "-i", str(source), "-map", "0:a:0", "-map_metadata", "0",
                "-c:a", "libmp3lame", "-q:a", str(quality)]
        if art is not None:
            args += ["-map", f"0:{art['index']}", "-c:v", "mjpeg",
                     "-disposition:v", "attached_pic"]
        args += ["-id3v2_version", "3", "-f", "mp3", str(output)]
        command(args)
    validate_mp3(output)


def transfer(source, target, root, identity, quality):
    if mounted_identity(root) != identity:
        raise RuntimeError("Destination mount changed")
    if existing(root, target):
        return False
    with tempfile.TemporaryDirectory(prefix="ytmusic-mp3-") as work:
        local = Path(work) / "track.mp3"
        convert(source, local, quality)
        if mounted_identity(root) != identity:
            raise RuntimeError("Destination mount changed")
        check_directory(root, target.parent, create=True)
        if existing(root, target):
            return False
        # Stage in the same remote directory; publish only a complete file.
        fd, name = tempfile.mkstemp(prefix=".ytmusic-sync-", suffix=".part",
                                    dir=target.parent)
        staged = Path(name)
        try:
            with os.fdopen(fd, "wb") as stream, local.open("rb") as original:
                shutil.copyfileobj(original, stream)
            if staged.stat().st_size != local.stat().st_size:
                raise RuntimeError("Incomplete destination copy")
            if mounted_identity(root) != identity:
                raise RuntimeError("Destination mount changed")
            if existing(root, target):
                return False
            # GIO's no-clobber move avoids replacing an existing target.
            command(["gio", "move", "--no-clobber", str(staged), str(target)])
            if staged.exists():
                if existing(root, target):
                    return False
                raise RuntimeError("Staged MP3 was not published")
            if not existing(root, target) or target.stat().st_size != local.stat().st_size:
                raise RuntimeError("Published MP3 size mismatch")
            return True
        finally:
            # Do not touch the fallback local directory after a lost mount.
            try:
                if mounted_identity(root) == identity:
                    staged.unlink(missing_ok=True)
            except (OSError, RuntimeError):
                pass


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path.home() / "Music")
    parser.add_argument("--host", default="fritz.box", help="FRITZ!Box SMB hostname or IP")
    parser.add_argument("--share", default="FRITZ.NAS", help="SMB share name")
    parser.add_argument("--drive", default="Kingston", help="Unique USB drive name prefix")
    parser.add_argument("--destination", type=Path, help="Exact existing mounted SMB drive directory")
    parser.add_argument("--quality", type=int, choices=range(10), default=2,
                        help="LAME VBR quality (0 best, 9 smallest; default 2)")
    parser.add_argument("--dry-run", action="store_true", help="List missing files without writing")
    parser.add_argument("--yes", action="store_true", help="Skip interactive confirmation")
    parser.add_argument("--no-progress", action="store_true")
    args = parser.parse_args(argv)
    Progress.enabled = not args.no_progress
    try:
        source = args.source.expanduser().resolve(strict=True)
        root = (args.destination.expanduser().absolute() if args.destination is not None
                else destination_for(args.host, args.share, args.drive))
        if not source.is_dir():
            raise RuntimeError("Source must be a directory")
        identity = mounted_identity(root)
        root = root.resolve(strict=True)
        if root == source or root.is_relative_to(source) or source.is_relative_to(root):
            raise RuntimeError("Source and destination must be separate directory trees")
        pending, skipped, failures = plan(source, root)
        print(f"Source: {progress_text(source)}\nDestination: {progress_text(root)}")
        print(f"Missing: {len(pending)} | Existing: {skipped} | Conflicts: {len(failures)}")
        for failure in failures:
            print(f"Conflict: {progress_text(failure)}", file=sys.stderr)
        if args.dry_run:
            for path, target in pending:
                print(f"{progress_text(path.relative_to(source))} -> "
                      f"{progress_text(target.relative_to(root))}")
            return int(bool(failures))
        if not pending:
            return int(bool(failures))
        for tool in ("ffmpeg", "ffprobe", "gio"):
            if not shutil.which(tool):
                raise RuntimeError(f"Required executable not found: {tool}")
        if not args.yes:
            if not sys.stdin.isatty():
                raise RuntimeError("Noninteractive sync requires --yes")
            if input("Copy missing MP3 files? [y/N] ").strip().lower() not in {"y", "yes"}:
                return int(bool(failures))
        copied = failed = 0
        with Progress("Syncing MP3 files", len(pending)) as progress:
            for path, target in pending:
                progress.note(path.relative_to(source))
                try:
                    if mounted_identity(root) != identity:
                        raise RuntimeError("Destination mount changed; aborting sync")
                    if transfer(path, target, root, identity, args.quality):
                        copied += 1
                    else:
                        skipped += 1
                except (OSError, RuntimeError, ValueError) as error:
                    failed += 1
                    failures.append(f"{path.relative_to(source)}: {error}")
                    if mounted_identity(root) != identity:
                        raise RuntimeError("Destination mount changed; aborting sync") from error
                finally:
                    progress.advance()
        for failure in failures[-failed:] if failed else []:
            print(f"Failed: {progress_text(failure)}", file=sys.stderr)
        print(f"Copied: {copied} | Existing: {skipped} | Failed: {len(failures)}")
        return int(bool(failures))
    except KeyboardInterrupt:
        print("Sync interrupted; completed files retained.", file=sys.stderr)
        return 130
    except (OSError, RuntimeError, ValueError, EOFError) as error:
        print(f"Error: {progress_text(error)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
