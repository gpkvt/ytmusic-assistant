"""Read available listening histories and download distinct, non-disliked songs.

Only song identities and catalogue IDs are retained for this invocation. Source
events and explicit feedback are never written to the persistent taste cache.
"""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path
import os
import re
import sys
import time
from threading import Event

from ytmusic_download import (
    DownloadError, Progress, api, catalogue_results, check_taste_cancelled,
    command_summary, credits as catalogue_credits, default_worker_count,
    inspect_connection, limusic_database_path, limusic_taste_entries,
    listenbrainz_export_events, listenbrainz_feedback, norm,
    orphan_limusic_evidence, orphan_song_key, progress_text,
    progress_print as print,
    read_listenbrainz_config, record_json_result, status_print,
    valid_id, validate_limusic_schema, _listenbrainz_window,
)

MAX_UNIQUE_SONGS = 100000
MAX_LISTENS = 10000000


def listening_history_request(command):
    """Recognize only explicit lifetime listening downloads, never likes."""
    return bool(re.fullmatch(
        r"(?:download|get)\s+(?:(?:all\s+)?(?:the\s+)?(?:songs|tracks)\s+"
        r"(?:i\s+have|i['’]ve)\s+ever\s+listened\s+to"
        r"|(?:all\s+)?my\s+(?:entire\s+|full\s+)?listening\s+history)"
        r"(?:\s*\(?except\s+(?:dislikes|disliked\s+(?:songs|tracks))\)?)?\s*[.!]?",
        command.strip(), re.I))


def _song_key(title, artists):
    if (not isinstance(title, str) or not 0 < len(title.strip()) <= 400
            or not isinstance(artists, (list, tuple)) or not 1 <= len(artists) <= 16
            or any(not isinstance(name, str) or not 0 < len(name.strip()) <= 300
                   for name in artists)):
        return None
    return orphan_song_key(title, artists)


def _played_entries(rows, *, with_id=False, cancelled=None):
    """Bound memory by distinct songs; count plays without retaining events."""
    result = OrderedDict()
    events = 0
    for row in rows:
        if cancelled is not None and cancelled.is_set():
            raise DownloadError("Listening history collection cancelled.")
        check_taste_cancelled()
        events += 1
        if events > MAX_LISTENS:
            raise DownloadError("Listening history is too large; provide an export or a smaller source.")
        title, artists, album = row[:3]
        identity = _song_key(title, artists)
        if identity is None:
            continue
        if not isinstance(album, str) or len(album) > 400:
            album = ""
        video_id = row[3] if with_id and len(row) > 3 and valid_id(row[3], "song") else None
        previous = result.get(identity)
        if previous is None:
            if len(result) >= MAX_UNIQUE_SONGS:
                raise DownloadError("Listening history exceeds 100,000 distinct songs; narrow the source.")
            result[identity] = (title, tuple(artists), album, video_id)
        elif (video_id and not previous[3]) or (album and not previous[2]):
            result[identity] = (previous[0], previous[1], album or previous[2],
                                video_id or previous[3])
    return result, events


def _lastfm_history(source, cancelled):
    with closing(source()) as events:
        return (*_played_entries(events, cancelled=cancelled), set(), set(), [])


def _listenbrainz_history(config, export, cancelled):
    configured = (os.path.lexists(Path(config) / "listenbrainz.json")
                  or os.environ.get("LISTENBRAINZ_USER")
                  or os.environ.get("LISTENBRAINZ_TOKEN"))
    user = token = None
    if configured:
        user, token = read_listenbrainz_config(config)
    if export is not None:
        iterator = ((title, artists, album) for _, title, artists, album, _ in
                    listenbrainz_export_events(export))
        scope = "complete supplied ZIP"
    else:
        if not user:
            raise DownloadError("ListenBrainz live history requires a configured username.")
        iterator = ((title, artists, album) for _, title, artists, album, _ in
                    _listenbrainz_window(user, token, 1, int(time.time()) + 1,
                                         max_pages=100000))
        scope = "live paginated API (as available)"
    with closing(iterator) as events:
        songs, listens = _played_entries(events, cancelled=cancelled)

    negatives = set()
    warnings = []
    if user:
        def collect(entry):
            identity = _song_key(entry[0], entry[1])
            if identity is not None:
                negatives.add(identity)
        summary = listenbrainz_feedback(user, token, -1, lambda *_: (), collect=collect)
        if summary["feedback_without_metadata"]:
            warnings.append("ListenBrainz feedback without song metadata cannot be filtered.")
    else:
        warnings.append("ListenBrainz ZIP excludes explicit feedback; configure ListenBrainz to filter its dislikes.")
    return songs, listens, negatives, set(), warnings + [f"ListenBrainz scope: {scope}."]


def _limusic_history(path, cancelled):
    import sqlite3
    database = Path(path).expanduser()
    try:
        with inspect_connection(database.parent, database.name) as db:
            if db is None:
                raise DownloadError("Limusic database not found.")
            db.execute("BEGIN")
            validate_limusic_schema(db)
            entries, events, _, excluded = limusic_taste_entries(db, 0, int(time.time()) + 1)
    except (OSError, sqlite3.Error) as exc:
        raise DownloadError(f"Cannot read Limusic listening history ({type(exc).__name__}).") from None
    songs, _ = _played_entries((entry[:3] for entry in entries), cancelled=cancelled)
    _, _, disliked, _, present = orphan_limusic_evidence(database)
    if not present:
        raise DownloadError("Limusic cached dislike evidence could not be read.")
    warnings = ["Limusic ratings are cached at playback, not a complete current dislike list."]
    if excluded:
        warnings.append(f"Limusic: {excluded:,} non-music or unidentifiable play(s) excluded.")
    return songs, events, set(disliked), set(), warnings


def _youtube_history(yt, cancelled):
    """History is listen evidence; library rows are feedback evidence only."""
    negative_keys, negative_ids = set(), set()
    history = api(yt.get_history)
    library = api(yt.get_library_songs, limit=None)
    if (not isinstance(history, list) or not isinstance(library, list)
            or any(not isinstance(item, dict) for item in history + library)):
        raise DownloadError("Invalid YouTube Music history or rating response.")

    def inspect(row):
        status = row.get("likeStatus")
        ident = row.get("videoId")
        identity = _song_key(row.get("title"), catalogue_credits(row))
        if status == "DISLIKE":
            if valid_id(ident, "song"):
                negative_ids.add(ident)
            if identity is not None:
                negative_keys.add(identity)
        return identity

    songs = []
    for row in history:
        if cancelled.is_set():
            raise DownloadError("Listening history collection cancelled.")
        identity = inspect(row)
        if (identity is not None and valid_id(row.get("videoId"), "song")
                and row.get("isAvailable") is not False):
            album = row.get("album")
            album = album.get("name") if isinstance(album, dict) else ""
            songs.append((row["title"], catalogue_credits(row), album or "", row["videoId"]))
    for row in library:
        inspect(row)
    played, count = _played_entries(songs, with_id=True, cancelled=cancelled)
    return played, count, negative_keys, negative_ids, [
        "YouTube Music history and library ratings are partial API views, not guaranteed lifetime coverage."]


def _match_catalogue(yt, tracks):
    """Use exact title/credit and release evidence; never infer a recording ID."""
    def search(client, entry):
        title, artists, album, _ = entry
        query = " ".join([*artists, title, *([album] if album else [])])
        return api(client.search, query, filter="songs", limit=30)

    unmatched = []
    ids = OrderedDict()
    search_entries = [(identity, entry) for identity, entry in tracks.items() if not entry[3]]
    for identity, entry in tracks.items():
        if entry[3]:
            ids.setdefault(entry[3], {"kind": "song", "id": entry[3]})
    for (identity, entry), rows in catalogue_results(
            yt, search_entries, "Matching listening history songs",
            lambda client, item: search(client, item[1]),
            lambda item: f"{', '.join(item[1][1])} — {item[1][0]}"):
        if not isinstance(rows, list):
            raise DownloadError("Invalid YouTube Music catalogue search response.")
        title, artists, album, _ = entry
        matches = []
        for candidate in rows:
            if not isinstance(candidate, dict) or candidate.get("isAvailable") is False:
                continue
            video_id = candidate.get("videoId")
            if not valid_id(video_id, "song") or norm(candidate.get("title") or "") != identity[1]:
                continue
            found_credits = {norm(name) for name in catalogue_credits(candidate)}
            if not set(identity[0]).issubset(found_credits):
                continue
            release = candidate.get("album")
            release = release.get("name") if isinstance(release, dict) else ""
            if album and norm(release or "") != norm(album):
                continue
            matches.append(candidate)
        if not matches:
            unmatched.append((artists, title))
            continue
        # Do not silently choose one of several different eligible
        # recordings. A catalogue title/credit match is not an identity proof.
        distinct_ids = {row["videoId"] for row in matches}
        if len(distinct_ids) != 1:
            unmatched.append((artists, title))
            continue
        video_id = next(iter(distinct_ids))
        ids.setdefault(video_id, {"kind": "song", "id": video_id})
    return list(ids.values()), unmatched


def download_listening_history(yt, args, config, lastfm_source, download, confirm=input):
    """Fail closed on configured source/rating failures before any audio changes."""
    config = Path(config)
    incompatible = ("refresh_tag_cache", "refresh_genres", "hardlink_identical",
                    "complete_all_albums", "benchmark_genres", "download_artwork",
                    "number_album_tracks", "recheck", "select_albums")
    value_options = ("complete_albums", "db_limit", "db_offset", "stats_timezone",
                     "stats_output", "letterboxd_file", "steam_file",
                     "steam_collections_file", "steam_collection", "genre_batch_size")
    if (any(getattr(args, name, False) for name in incompatible)
            or any(getattr(args, name, None) is not None for name in value_options)):
        raise DownloadError("Listening-history downloads cannot be combined with unrelated commands or options.")
    if getattr(args, "playlist_directory", False):
        raise DownloadError("Listening-history downloads use canonical artist/album folders, not playlist directories.")

    cancelled = Event()
    sources = [("YouTube Music", lambda: _youtube_history(yt, cancelled))]
    if getattr(args, "lastfm_file", None) is not None or os.path.lexists(config / "lastfm.json"):
        sources.append(("Last.fm", lambda: _lastfm_history(lastfm_source, cancelled)))
    if (getattr(args, "listenbrainz_file", None) is not None
            or os.path.lexists(config / "listenbrainz.json")
            or os.environ.get("LISTENBRAINZ_USER") or os.environ.get("LISTENBRAINZ_TOKEN")):
        sources.append(("ListenBrainz", lambda: _listenbrainz_history(
            config, getattr(args, "listenbrainz_file", None), cancelled)))
    limusic = getattr(args, "limusic_db", None)
    if limusic is not None or os.path.lexists(limusic_database_path()):
        sources.append(("Limusic", lambda: _limusic_history(
            limusic if limusic is not None else limusic_database_path(), cancelled)))

    outcomes = {}
    with Progress("Reading listening history and dislike evidence", len(sources)) as progress:
        with ThreadPoolExecutor(max_workers=default_worker_count(len(sources))) as pool:
            futures = {pool.submit(reader): name for name, reader in sources}
            try:
                for future in as_completed(futures):
                    name = futures[future]
                    outcomes[name] = future.result()
                    progress.note(f"{name} complete")
                    progress.advance()
            except BaseException:
                cancelled.set()
                for future in futures:
                    future.cancel()
                raise

    combined = OrderedDict()
    negative_keys, negative_ids = set(), set()
    source_counts = {}
    for name, _ in sources:
        songs, listens, disliked, disliked_ids, notices = outcomes[name]
        source_counts[name] = {"observed_listens": listens, "distinct_songs": len(songs),
                               "disliked_song_keys": len(disliked)}
        negative_keys.update(disliked)
        negative_ids.update(disliked_ids)
        for notice in notices:
            status_print("warning" if "partial" in notice or "cached" in notice or "excludes" in notice
                         else "info", f"{name}: {notice}", file=sys.stderr)
        for identity, entry in songs.items():
            previous = combined.get(identity)
            if previous is None:
                if len(combined) >= MAX_UNIQUE_SONGS:
                    raise DownloadError("Combined history exceeds 100,000 distinct songs.")
                combined[identity] = entry
            elif (entry[3] and not previous[3]) or (entry[2] and not previous[2]):
                combined[identity] = (previous[0], previous[1],
                                      entry[2] or previous[2], entry[3] or previous[3])

    excluded = [identity for identity, entry in combined.items()
                if identity in negative_keys or entry[3] in negative_ids]
    for identity in excluded:
        del combined[identity]
    print(f"Listening history: {len(combined):,} distinct candidate songs after "
          f"{len(excluded):,} disliked song(s) excluded across {len(sources)} sources.")
    if not combined:
        record_json_result("listening_download", {"sources": source_counts,
                           "excluded_disliked": len(excluded), "matched": 0, "unmatched": 0,
                           "preview": args.dry_run})
        command_summary("No non-disliked listening-history songs available.")
        return 0

    targets, unmatched = _match_catalogue(yt, combined)
    print(f"Listening-history catalogue: {len(targets):,} unique song IDs, "
          f"{len(unmatched):,} unresolved songs.")
    for artists, title in unmatched[:20]:
        print("  Unmatched: " + progress_text(f"{', '.join(artists)} — {title}"))
    if len(unmatched) > 20:
        print(f"  ... and {len(unmatched) - 20:,} more unresolved songs.")
    record_json_result("listening_download", {
        "sources": source_counts, "distinct_candidates": len(combined),
        "excluded_disliked": len(excluded), "matched": len(targets),
        "unmatched": len(unmatched), "preview": args.dry_run})
    if not targets:
        raise DownloadError("No matching YouTube Music songs; nothing downloaded.")
    # The downloader verifies every target, checks local audio and owns its own
    # tracked transfer checkpoint; the outer operation checkpoint re-plans any
    # unfinished source discovery on replay without storing raw listen events.
    result = download(yt, None, "Download listening history songs", args, confirm,
                      config, targets_override=targets)
    if unmatched and not args.dry_run:
        raise DownloadError(f"{len(unmatched):,} listening-history song(s) could not be matched; "
                            "verified downloads retained. Use --resume to retry unresolved items.")
    command_summary(f"Listening history: {len(targets):,} verified song target(s), "
                    f"{len(excluded):,} disliked excluded, {len(unmatched):,} unmatched.")
    return result
