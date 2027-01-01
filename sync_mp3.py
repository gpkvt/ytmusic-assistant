#!/usr/bin/env python3
"""Add missing MP3 files to another directory; standalone CLI defaults to FRITZ!NAS."""
import argparse
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, CancelledError, ThreadPoolExecutor, wait
import ctypes
import errno
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import threading

from ytmusic_download import (command_summary, Progress, TerminalArgumentParser, progress_text, status_print, application_version,
                              progress_print as print, progress_input as input, record_json_result, default_worker_count,
                              operation_resume_recipe, run_resumable_operation, operation_resume_work, DownloadError)

MAX_WORKERS = 1024
DEFAULT_WORKERS = default_worker_count(MAX_WORKERS)
SMB_FILESYSTEMS = {"cifs", "smb3", "fuse.gvfsd-fuse"}
AT_FDCWD = -100
RENAME_NOREPLACE = 1
G_FILE_COPY_NO_FALLBACK_FOR_MOVE = 1 << 4
G_IO_ERROR_EXISTS = 2

AUDIO_SUFFIXES = {".mp3", ".flac", ".m4a", ".aac", ".opus", ".ogg",
                  ".oga", ".webm", ".wav", ".wma", ".aiff", ".aif",
                  ".alac", ".mka", ".mp4"}


def command(args):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, errors="replace")
    if result.returncode:
        raise RuntimeError(f"{args[0]}: {progress_text(result.stderr or result.stdout)}")
    return result.stdout


@lru_cache(maxsize=1)
def renameat2_function():
    """Load the Linux no-replace rename syscall wrapper, if libc exports it."""
    rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if rename is not None:
        rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                           ctypes.c_char_p, ctypes.c_uint]
        rename.restype = ctypes.c_int
    return rename


class GError(ctypes.Structure):
    _fields_ = [("domain", ctypes.c_uint32), ("code", ctypes.c_int),
                ("message", ctypes.c_char_p)]


@lru_cache(maxsize=1)
def gio_library():
    """Bind the required stable GIO C APIs without a CLI or PyGObject."""
    try:
        lib = ctypes.CDLL("libgio-2.0.so.0")
    except OSError as error:
        raise RuntimeError("No native no-replace rename; install libgio/GVFS "
                           "or use a kernel CIFS mount") from error

    ptr = ctypes.c_void_p
    error_ptr = ctypes.POINTER(GError)
    signatures = {
        "g_file_new_for_path": ([ctypes.c_char_p], ptr),
        "g_file_has_uri_scheme": ([ptr, ctypes.c_char_p], ctypes.c_int),
        "g_file_move": ([ptr, ptr, ctypes.c_int, ptr, ptr, ptr,
                         ctypes.POINTER(error_ptr)], ctypes.c_int),
        "g_io_error_quark": ([], ctypes.c_uint32),
        "g_error_free": ([error_ptr], None),
        "g_object_unref": ([ptr], None),
    }
    for name, (args, result) in signatures.items():
        function = getattr(lib, name)
        function.argtypes = args
        function.restype = result
    return lib


def gio_move_noreplace(staged, target, expected_scheme="smb"):
    """Request a native GIO move without OVERWRITE or copy/delete fallback."""
    lib = gio_library()
    source_file = lib.g_file_new_for_path(os.fsencode(staged))
    target_file = lib.g_file_new_for_path(os.fsencode(target))
    error = ctypes.POINTER(GError)()
    try:
        # GVFS reverse-maps its FUSE paths to remote GFiles. Do not silently
        # fall back to a GLocalFile move on an unsupported filesystem.
        scheme = expected_scheme.encode("ascii")
        if not (lib.g_file_has_uri_scheme(source_file, scheme)
                and lib.g_file_has_uri_scheme(target_file, scheme)):
            raise RuntimeError("GVFS did not resolve both paths to SMB; "
                               "use a kernel CIFS mount for no-replace publication")
        if lib.g_file_move(source_file, target_file,
                           G_FILE_COPY_NO_FALLBACK_FOR_MOVE,
                           None, None, None, ctypes.byref(error)):
            return
        if error:
            info = error.contents
            if (info.domain == lib.g_io_error_quark()
                    and info.code == G_IO_ERROR_EXISTS):
                raise FileExistsError(errno.EEXIST, "Destination exists", str(target))
            message = (info.message or b"Unknown error").decode("utf-8", "replace")
            raise RuntimeError(f"GIO native move failed: {message}")
        raise RuntimeError("GIO native move failed without an error message")
    finally:
        if error:
            lib.g_error_free(error)
        if source_file:
            lib.g_object_unref(source_file)
        if target_file:
            lib.g_object_unref(target_file)


def publish_staged(staged, target):
    """Use atomic Linux no-replace rename where supported, otherwise native SMB GIO."""
    if staged.parent != target.parent:
        raise ValueError("MP3 staging and destination must share a directory")
    rename = renameat2_function()
    if rename is not None:
        if rename(AT_FDCWD, os.fsencode(staged), AT_FDCWD,
                  os.fsencode(target), RENAME_NOREPLACE) == 0:
            return
        code = ctypes.get_errno()
        # Never retry permission, I/O, mount loss or collision errors through
        # another API. Only a genuinely unsupported rename flag can fall back.
        if code not in {errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP}:
            raise OSError(code, os.strerror(code), str(target))
    gio_move_noreplace(staged, target)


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


def mount_record(fd):
    """Identify the actual opened mount, even with nested or stacked mounts."""
    with open(f"/proc/self/fdinfo/{fd}", encoding="ascii") as info:
        mount_id = next((line.split()[1] for line in info
                         if line.startswith("mnt_id:")), None)
    if mount_id is None:
        raise RuntimeError("Cannot determine destination mount ID")
    # mountinfo encodes path whitespace; matching by mount ID avoids having to
    # decode names or guess which of several mounts covers a path.
    with open("/proc/self/mountinfo", encoding="utf-8", errors="surrogateescape") as mounts:
        for line in mounts:
            before, separator, after = line.partition(" - ")
            if separator and before.split()[0] == mount_id:
                return int(mount_id), after.split()[0]
    raise RuntimeError("Destination mount no longer present")


def directory_identity(root):
    """Identify an existing destination directory and its actual Linux mount."""
    if not root.is_dir() or root.is_symlink():
        raise RuntimeError("Destination must be an existing non-symlink directory")
    fd = os.open(root, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        mount_id, fstype = mount_record(fd)
        info = os.fstat(fd)
        return mount_id, info.st_dev, info.st_ino, fstype
    finally:
        os.close(fd)


def mounted_identity(root):
    identity = directory_identity(root)
    if identity[3] not in SMB_FILESYSTEMS:
        raise RuntimeError(f"Destination is not on an SMB/GVFS mount ({identity[3]})")
    return identity


def current_identity(root, identity):
    # The legacy helper still requires SMB; a generic explicit destination
    # may use a local filesystem, but must retain its mount and inode.
    if len(identity) == 4 and identity[3] not in SMB_FILESYSTEMS:
        return directory_identity(root)
    return mounted_identity(root)


def case_key(text):
    """Compare names as FAT/SMB does: one character at a time, so ß is not ss."""
    return "".join(folded if len(folded := char.casefold()) == 1 else char
                   for char in str(text))


def casefold_child(parent, name, cache=None):
    """Find an existing child ignoring case, preferring its exact spelling."""
    if cache is None:
        # The hot transfer path can use the native lookup first, including
        # on case-insensitive SMB. Planning uses actual directory spellings.
        exact = parent / name
        try:
            exact.lstat()
            return exact
        except FileNotFoundError:
            pass
    if cache is not None and parent in cache:
        names = cache[parent]
    else:
        names = defaultdict(list)
        try:
            with os.scandir(parent) as entries:
                for entry in entries:
                    names[case_key(entry.name)].append(entry.name)
        except FileNotFoundError:
            pass
        if cache is not None:
            cache[parent] = names
    matches = names.get(case_key(name), [])
    if name in matches:
        return parent / name  # Exact spelling is never ambiguous.
    if len(matches) > 1:
        raise RuntimeError(f"Ambiguous case-insensitive destination: {parent / name}")
    return parent / matches[0] if matches else None


def check_directory(root, parent, create=False, *, cache=None, planned=None):
    """Resolve existing casing, reject unsafe components, and never create the root."""
    current = root
    for part in parent.relative_to(root).parts:
        child = casefold_child(current, part, cache)
        if child is None:
            child = current / part
            if planned is not None:
                key = case_key(child.relative_to(root))
                child = planned.setdefault(key, child)
            if not create:
                current = child
                continue
            child.mkdir(exist_ok=True)
        if not stat.S_ISDIR(child.lstat().st_mode):
            raise RuntimeError(f"Unsafe destination directory: {child}")
        current = child
    return current


def existing(root, target, *, cache=None, planned=None):
    parent = check_directory(root, target.parent, cache=cache, planned=planned)
    match = casefold_child(parent, target.name, cache)
    if match is None:
        return False
    info = match.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size == 0:
        raise RuntimeError(f"Unsafe or empty existing destination: {match}")
    return True


def conflict_relative(relative, source_relative, reserved):
    """Allocate a stable portable filename without colliding with natural names."""
    digest = hashlib.sha256(os.fsencode(str(source_relative))).hexdigest()[:16]
    attempt = 0
    while True:
        marker = f" [case-{digest}]" if not attempt else f" [case-{digest}-{attempt}]"
        suffix = marker + ".mp3"
        stem = relative.stem
        # FAT/SMB and ordinary Linux filesystems commonly limit components
        # to 255 bytes or characters. Do not split a Unicode code point.
        while len(os.fsencode(stem + suffix)) > 255:
            stem = stem[:-1]
        candidate = relative.with_name(stem + suffix)
        key = case_key(candidate)
        if key not in reserved:
            reserved.add(key)
            return candidate
        attempt += 1


def scan(source):
    """Group by case-insensitive output name for typical FAT/SMB destinations."""
    groups = defaultdict(list)

    def fail(error):
        raise error

    Progress.start_phase("Scanning library")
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
                    groups[case_key(relative)].append((path, relative))
                progress.advance()
    return groups


def plan(source, root):
    pending, failures = [], []
    skipped = 0
    groups = scan(source)
    # Reserve every natural output name before assigning disambiguated ones.
    # Cache only this read-only planning pass; workers recheck the filesystem.
    reserved = set(groups)
    cache, planned_dirs = {}, {}
    Progress.start_phase("Checking destination")
    with Progress("Checking destination", len(groups)) as progress:
        for _, group in sorted(groups.items()):
            progress.note(group[0][1])
            try:
                exact = defaultdict(list)
                for path, relative in group:
                    exact[relative].append((path, relative))
                candidates = []
                for relative, entries in sorted(exact.items(), key=lambda item: str(item[0])):
                    # Prefer native MP3 over alternate encodings of the exact
                    # same path, but retain case-only variants of one format.
                    native = [entry for entry in entries if entry[0].suffix.lower() == ".mp3"]
                    choices = native or entries
                    if len({path.suffix.casefold() for path, _ in choices}) > 1:
                        failures.append(f"Multiple sources for {relative}")
                        continue
                    candidates.extend(choices)
                if not candidates:
                    continue
                candidates.sort(key=lambda entry: (str(entry[1]), str(entry[0].relative_to(source))))
                colliding = len(exact) > 1 or len(candidates) > 1
                parent = check_directory(root, root / candidates[0][1].parent,
                                         cache=cache, planned=planned_dirs)
                natural = casefold_child(parent, candidates[0][1].name, cache)
                plain = candidates[0] if not colliding else None
                if colliding:
                    # Directory aliases can share a destination folder. Only
                    # the basename, not the chosen directory spelling, may
                    # distinguish the plain file from other source variants.
                    names = defaultdict(list)
                    for entry in candidates:
                        names[entry[1].name].append(entry)
                    if natural is not None:
                        matches = names.get(natural.name, [])
                        if len(matches) == 1:
                            plain = matches[0]
                    else:
                        # Never assign the plain name to a source if another
                        # source has the very same basename (including
                        # extension-case variants). That is not recoverable
                        # from the destination name on the next invocation.
                        plain = next((entry for entry in candidates
                                      if len(names[entry[1].name]) == 1), None)
                for entry in candidates:
                    path, relative = entry
                    try:
                        if entry != plain:
                            relative = conflict_relative(relative, path.relative_to(source), reserved)
                        target = parent / relative.name
                        if existing(root, target, cache=cache, planned=planned_dirs):
                            skipped += 1
                        else:
                            pending.append((path, target))
                    except (OSError, RuntimeError) as error:
                        failures.append(str(error))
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


class MountChanged(RuntimeError):
    """Stop the entire batch if the selected destination disappears."""


def require_mount(root, identity):
    try:
        if current_identity(root, identity) == identity:
            return
    except (OSError, RuntimeError) as error:
        raise MountChanged("Destination mount lost; aborting sync") from error
    raise MountChanged("Destination mount changed; aborting sync")


def require_running(stop):
    if stop.is_set():
        raise CancelledError()


def transfer(source, target, root, identity, quality, stop=None, progress=None):
    if stop is None:
        stop = threading.Event()
    require_running(stop)
    require_mount(root, identity)
    if existing(root, target):
        return False
    with tempfile.TemporaryDirectory(prefix="ytmusic-mp3-") as work:
        local = Path(work) / "track.mp3"
        if progress is not None:
            progress.note("Preparing MP3" if source.suffix.lower() == ".mp3" else "Converting")
        convert(source, local, quality)
        # Each worker owns a unique destination and private staging file.
        # mkdir(exist_ok=True) tolerates concurrent creation of shared directories;
        # check_directory still rejects symlinks and non-directory components.
        require_running(stop)
        require_mount(root, identity)
        target = check_directory(root, target.parent, create=True) / target.name
        if existing(root, target):
            return False
        fd, name = tempfile.mkstemp(prefix=".ytmusic-sync-", suffix=".part",
                                    dir=target.parent)
        staged = Path(name)
        try:
            if progress is not None:
                progress.note("Transferring")
            with os.fdopen(fd, "wb") as stream, local.open("rb") as original:
                while True:
                    require_running(stop)
                    chunk = original.read(1024 * 1024)
                    if not chunk:
                        break
                    stream.write(chunk)
            if staged.stat().st_size != local.stat().st_size:
                raise RuntimeError("Incomplete destination copy")
            require_running(stop)
            require_mount(root, identity)
            if existing(root, target):
                return False
            if progress is not None:
                progress.note("Publishing")
            # No shared publication lock: planned output paths are distinct.
            try:
                publish_staged(staged, target)
            except FileExistsError:
                require_mount(root, identity)
                if staged.exists() and existing(root, target):
                    return False
                raise
            require_mount(root, identity)
            if staged.exists():
                raise RuntimeError("Staged MP3 was not published")
            if not existing(root, target) or target.stat().st_size != local.stat().st_size:
                raise RuntimeError("Published MP3 size mismatch")
            return True
        finally:
            # Do not touch the fallback local directory after a lost mount.
            try:
                if current_identity(root, identity) == identity:
                    staged.unlink(missing_ok=True)
            except (OSError, RuntimeError):
                pass


def sync_pending(pending, source, root, identity, quality, workers, progress):
    """Keep at most workers jobs in flight; aggregate outcomes on the caller thread."""
    if not 1 <= workers <= MAX_WORKERS:
        raise ValueError(f"Worker count must be between 1 and {MAX_WORKERS}")
    stop = threading.Event()
    # The planner already groups case-insensitive paths; guard direct callers too.
    destinations = set()
    for _, target in pending:
        key = case_key(target.relative_to(root))
        if key in destinations:
            raise ValueError(f"Duplicate sync destination: {target}")
        destinations.add(key)
    copied = skipped = 0
    failures = []
    remaining = iter(pending)
    active = {}

    def job(path, target):
        try:
            return transfer(path, target, root, identity, quality, stop, progress)
        except MountChanged:
            stop.set()
            raise
        except (OSError, RuntimeError, ValueError):
            try:
                require_mount(root, identity)
            except MountChanged:
                stop.set()
                raise
            raise

    def submit_next(pool):
        if stop.is_set():
            return
        try:
            path, target = next(remaining)
        except StopIteration:
            return
        try:
            future = progress.submit(pool, str(path.relative_to(source)),
                                     job, path, target, count=True)
        except RuntimeError as error:
            stop.set()
            raise RuntimeError(
                f"Unable to start a sync worker: {error}; retry with fewer workers (-j)") from error
        active[future] = path

    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="mp3-sync")
    try:
        for _ in range(workers):
            submit_next(pool)
        while active:
            done, _ = wait(active, return_when=FIRST_COMPLETED)
            # A mount failure sets stop before the worker returns; do not refill.
            for future in done:
                path = active.pop(future)
                try:
                    if future.result():
                        copied += 1
                    else:
                        skipped += 1
                except MountChanged:
                    stop.set()
                    raise
                except CancelledError:
                    # A different worker detected a lost mount. Its result will
                    # propagate the fatal error, so no cancelled job is counted.
                    continue
                except (OSError, RuntimeError, ValueError) as error:
                    failures.append(f"{path.relative_to(source)}: {error}")
            for _ in done:
                submit_next(pool)
    finally:
        stop.set()
        for future in active:
            future.cancel()
        # Running copies stop between chunks. Already-running FFmpeg calls may
        # need to finish before the worker can discard its private staging file.
        pool.shutdown(wait=True, cancel_futures=True)
    return copied, skipped, failures


def worker_count(value):
    """Validate the range without printing 1024 individual argparse choices."""
    try:
        count = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Worker count must be an integer between 1 and {MAX_WORKERS}") from None
    if not 1 <= count <= MAX_WORKERS:
        raise argparse.ArgumentTypeError(
            f"Worker count must be between 1 and {MAX_WORKERS}")
    return count


def add_copy_options(parser, *, standalone=False):
    """Share conversion options; distinguish explicit main-tool flags."""
    parser.add_argument("--source", type=Path, default=Path.home() / "Music" if standalone else None,
                        help="Source directory (default ~/Music)")
    parser.add_argument("--destination", type=Path,
                        help="Exact existing mounted SMB drive directory" if standalone else
                        "Existing destination directory for MP3 sync (required)")
    parser.add_argument("--quality", type=int, choices=range(10), default=2 if standalone else None,
                        help="LAME VBR quality (0 best, 9 smallest; default 2)")
    parser.add_argument("--workers", "-j", type=worker_count,
                        default=DEFAULT_WORKERS if standalone else None, metavar=f"1-{MAX_WORKERS}",
                        help=f"Parallel conversion/transfer/publication jobs (default available CPU cores: {DEFAULT_WORKERS}, "
                             f"maximum {MAX_WORKERS}; subject to system resources)")
    if not standalone:
        parser.add_argument("--require-smb", action="store_true",
                            help="Reject destinations not on an SMB/GVFS mount (MP3 sync)")


def copy_request(command):
    """Recognize the explicit local copy command without inference."""
    import re
    return bool(re.fullmatch(r"(?:copy|sync)\s+(?:music\s+as\s+)?mp3", command.strip(), re.I))


@Progress.operation()
def main(argv=None):
    parser = TerminalArgumentParser(description=__doc__, epilog=f"sync_mp3.py {application_version()}")
    parser.add_argument("--version", action="version", version=f"sync_mp3.py {application_version()}")
    add_copy_options(parser, standalone=True)
    parser.add_argument("--host", default="fritz.box", help="FRITZ!Box SMB hostname or IP")
    parser.add_argument("--share", default="FRITZ.NAS", help="SMB share name")
    parser.add_argument("--drive", default="Kingston", help="Unique USB drive name prefix")
    parser.add_argument("--dry-run", action="store_true", help="List missing files without writing")
    parser.add_argument("--yes", action="store_true", help="Skip interactive confirmation")
    parser.add_argument("--no-progress", action="store_true")
    Progress.add_options(parser)
    args = parser.parse_args(argv)
    Progress.enabled = not args.no_progress
    Progress.configure_options(args)
    return Progress.run_terminal(lambda: run_sync(args, standalone=True))


def run_sync(args, *, standalone=False):
    """The standalone helper uses the same durable recipe as the main CLI."""
    if not standalone or args.dry_run or operation_resume_work() is not None:
        return _run_sync(args, standalone=standalone)
    from copy import copy
    try:
        args = copy(args)
        args.source = (args.source or Path.home() / "Music").expanduser().absolute()
        args.destination = (args.destination.expanduser().absolute() if args.destination is not None
                            else destination_for(args.host, args.share, args.drive))
        # Never resume a standalone NAS copy as an ordinary local copy.
        args.require_smb = True
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "ytmusic-assistant"
        recipe = operation_resume_recipe("sync", args)
        return run_resumable_operation(config, recipe, args, lambda: _run_sync(args, standalone=True))
    except (OSError, RuntimeError, ValueError, DownloadError) as error:
        status_print("failure", f"Error: {progress_text(error)}", file=sys.stderr)
        return 1


def _run_sync(args, *, standalone=False):
    """Shared offline additive MP3 copy; return the CLI exit code."""
    try:
        source = (args.source or Path.home() / "Music").expanduser().resolve(strict=True)
        if args.destination is not None:
            root = args.destination.expanduser().absolute()
        elif standalone:
            root = destination_for(args.host, args.share, args.drive)
        else:
            raise RuntimeError("MP3 sync requires --destination")
        if not source.is_dir():
            raise RuntimeError("Source must be a directory")
        identity = (mounted_identity(root) if standalone or args.require_smb
                    else directory_identity(root))
        workers = DEFAULT_WORKERS if args.workers is None else args.workers
        quality = 2 if args.quality is None else args.quality
        root = root.resolve(strict=True)
        if root == source or root.is_relative_to(source) or source.is_relative_to(root):
            raise RuntimeError("Source and destination must be separate directory trees")
        Progress.plan_phases(("Scanning library", "Checking destination") if args.dry_run else
                             ("Scanning library", "Checking destination", "Syncing files"))
        pending, skipped, failures = plan(source, root)
        print(f"Source: {progress_text(source)}\nDestination: {progress_text(root)}")
        print(f"Missing: {len(pending)} | Existing: {skipped} | Conflicts: {len(failures)}")
        for failure in failures:
            status_print("failure", f"Conflict: {progress_text(failure)}", file=sys.stderr)
        def result(copied=0, cancelled=False):
            command_summary(f"Copied: {copied} | Existing: {skipped} | Failed: {len(failures)}"
                            + (" | preview" if args.dry_run else " | cancelled" if cancelled else ""))
            record_json_result("mp3_sync", {"source": str(source), "destination": str(root),
                "preview": args.dry_run, "cancelled": cancelled, "missing": len(pending),
                "copied": copied, "existing": skipped, "failed": len(failures)})
            return int(bool(failures))
        if args.dry_run:
            for path, target in pending:
                print(f"{progress_text(path.relative_to(source))} -> "
                      f"{progress_text(target.relative_to(root))}")
            return result()
        if not pending:
            return result()
        for tool in ("ffmpeg", "ffprobe"):
            if not shutil.which(tool):
                raise RuntimeError(f"Required executable not found: {tool}")
        if not args.yes:
            if not sys.stdin.isatty():
                raise RuntimeError("Noninteractive sync requires --yes")
            if input("Copy missing MP3 files? [y/N] ").strip().lower() not in {"y", "yes"}:
                return result(cancelled=True)
        status_print("info", f"Parallel workers: {workers}", file=sys.stderr)
        Progress.plan_overall(len(pending))
        Progress.start_phase("Syncing files")
        with Progress("Syncing MP3 files", len(pending), track_overall=True) as progress:
            copied, newly_skipped, transfer_failures = sync_pending(
                pending, source, root, identity, quality, workers, progress)
        skipped += newly_skipped
        failures.extend(transfer_failures)
        for failure in transfer_failures:
            status_print("failure", f"Failed: {progress_text(failure)}", file=sys.stderr)
        return result(copied)
    except KeyboardInterrupt:
        status_print("warning", "Sync interrupted; completed files retained.", file=sys.stderr)
        return 130
    except (OSError, RuntimeError, ValueError, EOFError) as error:
        status_print("failure", f"Error: {progress_text(error)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
