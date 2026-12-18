"""Private, offline calendar-period listening reports. No raw history persisted."""
from collections import Counter
from base64 import b64encode
from hashlib import sha256
from contextlib import closing
from datetime import date, datetime, time as midnight, timedelta, timezone
from html import escape, unescape
from urllib.parse import quote
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import calendar
import csv
import json
import os
import re
import sqlite3
import stat
import tempfile
import fcntl

from ytmusic_download import (command_summary, DownloadError, Progress, progress_print as print, status_print,
                              inspect_connection, limusic_database_path, limusic_music_metadata,
                              validate_limusic_schema, norm, taste_genre_lookup, progress_text,
                              record_json_result, listenbrainz_export_events, listenbrainz_window,
                              database_status_stats, artist_dislike_penalties)


def report_plan(command):
    if re.fullmatch(r"(?:export|generate)\s+(?:music(?:al)?\s+)?taste\s+tag\s+cloud(?:\s+(?:as\s+)?(?:website|html))?[.!]?",
                    command.strip(), re.I):
        return "taste-cloud", None, None
    if re.fullmatch(r"(?:export|generate|rebuild)\s+(?:stats|listening\s+reports?)\s+overview(?:\s+(?:website|html))?",
                    command.strip(), re.I):
        return "overview", None, None
    batch = re.fullmatch(
        r"(?:export|generate)\s+monthly\s+stats(?:\s+(?:website|html))?\s+"
        r"(?:from\s+(last\.?fm|limusic|listenbrainz)\s+for\s+all\s+months"
        r"|for\s+all\s+months\s+from\s+(last\.?fm|limusic|listenbrainz))",
        command.strip(), re.I)
    if batch:
        return "monthly", "all", (batch.group(1) or batch.group(2)).lower().replace(".", "")
    match = re.fullmatch(
        r"(?:export|generate)\s+(weekly|monthly|yearly)\s+stats(?:\s+(?:website|html))?"
        r"(?:\s+for\s+([0-9]{4}(?:-(?:W[0-9]{2}|[0-9]{2}))?))?\s+from\s+(last\.?fm|limusic|listenbrainz)",
        command.strip(), re.I)
    if match:
        kind, period, source = match.groups()
        return kind.lower(), period, source.lower().replace(".", "")
    if re.match(r"(?:export|generate)\s+(?:weekly|monthly|yearly)\s+stats\b", command.strip(), re.I):
        raise DownloadError("Use Export monthly stats website for YYYY-MM from Last.fm, Limusic or ListenBrainz; HTML is supported.")
    return None


def report_zone(name):
    try:
        if name:
            return ZoneInfo(name), name
        with open("/etc/localtime", "rb") as stream:
            return ZoneInfo.from_file(stream), "System local timezone"
    except (OSError, ValueError, ZoneInfoNotFoundError):
        raise DownloadError("Unknown report timezone; use --stats-timezone with an IANA timezone.") from None


def calendar_period(kind, label, zone, now=None):
    """Return previous start, current start/end and canonical label; exclusive ends."""
    now = datetime.now(zone) if now is None else now.astimezone(zone)
    today = now.date()
    try:
        if kind == "weekly":
            current = today - timedelta(days=today.weekday())
            if label:
                year, week = re.fullmatch(r"(\d{4})-[Ww](\d{2})", label).groups()
                start = date.fromisocalendar(int(year), int(week), 1)
            else:
                start = current - timedelta(days=7)
            previous, end = start - timedelta(days=7), start + timedelta(days=7)
            year, week, _ = start.isocalendar()
            label = f"{year:04d}-W{week:02d}"
        elif kind == "monthly":
            current = today.replace(day=1)
            if label:
                year, month = re.fullmatch(r"(\d{4})-(\d{2})", label).groups()
                start = date(int(year), int(month), 1)
            else:
                start = (current - timedelta(days=1)).replace(day=1)
            previous = (start - timedelta(days=1)).replace(day=1)
            end = (start + timedelta(days=calendar.monthrange(start.year, start.month)[1]))
            label = start.strftime("%Y-%m")
        elif kind == "yearly":
            start = date(int(label) if label else today.year - 1, 1, 1)
            if label and not re.fullmatch(r"\d{4}", label):
                raise ValueError
            previous, end = date(start.year - 1, 1, 1), date(start.year + 1, 1, 1)
            label = str(start.year)
        else:
            raise ValueError
        if start > today:
            raise ValueError
    except (AttributeError, ValueError, OverflowError):
        raise DownloadError("Invalid or future period; use YYYY-Www, YYYY-MM or YYYY as appropriate.") from None
    stamps = [int(datetime.combine(day, midnight.min, zone).timestamp()) for day in (previous, start, end)]
    cutoff = min(stamps[2], int(now.timestamp()) + 1)
    return previous, start, end, label, stamps[0], stamps[1], cutoff, cutoff < stamps[2]


def csv_timestamp(value):
    value = value.strip()
    if re.fullmatch(r"\d{1,12}", value):
        stamp = int(value)
    else:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("Timezone required")
        stamp = int(parsed.timestamp())
    if not 0 <= stamp <= 253402300799:
        raise ValueError("Timestamp out of range")
    return stamp


def dated_csv(path, since, until):
    path = Path(path).expanduser()
    try:
        if not path.is_file() or path.stat().st_size > 64 * 1024 * 1024:
            raise DownloadError("Timestamped Last.fm CSV must be a regular file of at most 64 MiB.")
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            fields = {name.strip().casefold(): name for name in reader.fieldnames or []}
            artist = fields.get("artist") or fields.get("artist name")
            title = fields.get("title") or fields.get("track") or fields.get("track name")
            album = fields.get("album") or fields.get("album name")
            timestamp = fields.get("timestamp") or fields.get("uts") or fields.get("played_at")
            if not all((artist, title, timestamp)):
                raise DownloadError("Report CSV requires artist, title/track and timestamp/uts/played_at headers.")
            for row in reader:
                stamp = csv_timestamp(row[timestamp] or "")
                if since <= stamp < until:
                    name, credit = (row[title] or "").strip(), (row[artist] or "").strip()
                    if not name or not credit:
                        raise ValueError
                    yield stamp, name, [credit], (row.get(album) or "").strip(), None
    except (OSError, UnicodeError, csv.Error, ValueError, TypeError, KeyError, OverflowError):
        raise DownloadError("Invalid timestamped Last.fm CSV; use Unix seconds or offset-aware ISO 8601 timestamps.") from None


def limusic_artist_credits(raw, fallback):
    """Use linked artist identities or Limusic's lead-artist convention."""
    song = json.loads(raw)
    linked = [(run["text"].strip(), run["id"]) for run in (song.get("artist_runs") or [])
              if isinstance(run, dict) and isinstance(run.get("id"), str) and run["id"]
              and isinstance(run.get("text"), str) and run["text"].strip()]
    if linked:
        return [(name, ident if not ident.startswith("LOCALARTIST:") else "") for name, ident in linked]
    name = re.split(r";| feat\.| feat | ft\.| ft | featuring ", fallback[0], maxsplit=1, flags=re.I)[0].strip()
    if not name or norm(name) == "unknown artist":
        return []
    ident = song.get("artist_id")
    if not isinstance(ident, str) or ident.startswith("LOCALARTIST:") or str(song.get("video_id", "")).startswith("LOCAL:"):
        ident = ""
    return [(name, ident)]


def limusic_events(path, since, until, *, artist_identity=False):
    path = Path(path).expanduser() if path is not None else limusic_database_path()
    try:
        with inspect_connection(path.parent, path.name) as db:
            if db is None:
                raise DownloadError("Limusic database not found; use --limusic-db PATH.")
            db.execute("BEGIN")
            validate_limusic_schema(db)
            rows = db.execute(
                "SELECT l.played_at, l.secs, s.song_json FROM listens l "
                "LEFT JOIN listen_songs s ON s.video_id=l.video_id "
                "WHERE l.played_at>=? AND l.played_at<?", (since, until))
            for row in rows:
                stamp, seconds = row["played_at"], row["secs"]
                if not isinstance(stamp, int) or not isinstance(seconds, int) or seconds < 0:
                    raise DownloadError("Invalid Limusic listening event.")
                try:
                    song = limusic_music_metadata(row["song_json"])
                except (ValueError, KeyError, TypeError, AttributeError):
                    song = None
                if song is None:
                    yield stamp, "", [], "", seconds
                else:
                    if artist_identity:
                        yield stamp, *song, seconds, limusic_artist_credits(row["song_json"], song[1])
                    else:
                        yield stamp, *song, seconds
    except (OSError, sqlite3.Error):
        raise DownloadError("Cannot read Limusic listening statistics.") from None


class PeriodStats:
    def __init__(self):
        self.plays = self.events = self.seconds = self.known = 0
        self.days, self.hours, self.weekdays = Counter(), Counter(), Counter()
        self.artists, self.albums, self.tracks, self.genres = Counter(), Counter(), Counter(), Counter()
        self.names = {}
        self.artist_credit_groups = Counter()
        self.artist_credit_names = {}

    def add(self, event, zone, lookup):
        stamp, title, credits, album, seconds = event[:5]
        self.events += 1
        self.seconds += seconds or 0
        if not norm(title) or not credits:
            return
        names = {norm(credit): credit for credit in credits if norm(credit)}
        if not names:
            return
        self.plays += 1
        local = datetime.fromtimestamp(stamp, zone)
        self.days[local.date()] += 1
        self.hours[local.hour] += 1
        self.weekdays[local.weekday()] += 1
        keys = tuple(sorted(names))
        if len(event) == 6:
            # Aggregate credit combinations, not events. Resolve identities
            # after both periods have been read, then deduplicate per play.
            pairs = {(norm(name), ident): name for name, ident in event[5] if norm(name)}
            self.artist_credit_groups[tuple(sorted(pairs))] += 1
            for pair, name in pairs.items():
                self.artist_credit_names.setdefault(pair, name)
        else:
            for key in keys:
                self.artists[key] += 1
                self.names.setdefault(("artist", key), names[key])
        credit = " / ".join(names[key] for key in keys)
        for category, counter, name in (("track", self.tracks, title), ("album", self.albums, album)):
            if norm(name):
                key = (keys, norm(name))
                counter[key] += 1
                self.names.setdefault((category, key), f"{credit} — {name}")
        tags = lookup(credits, album)
        if tags:
            self.known += 1
            self.genres.update(set(tags))

    def top(self, category, counter, limit=10):
        return [(self.names.get((category, key), key), count)
                for key, count in sorted(counter.items(), key=lambda item: (-item[1], item[0]))[:limit]]


def reconcile_artists(previous, current):
    """Use observed IDs across periods and unambiguous name fallback."""
    by_name = {}
    for stats in (previous, current):
        for name, ident in stats.artist_credit_names:
            if ident:
                by_name.setdefault(name, set()).add(ident)
    for stats in (previous, current):
        for group, count in stats.artist_credit_groups.items():
            resolved_group = {}
            for name, ident in group:
                candidates = by_name.get(name, set())
                resolved = ident or (next(iter(candidates)) if len(candidates) == 1 else "")
                key = "id:" + resolved if resolved else "name:" + name
                resolved_group.setdefault(key, stats.artist_credit_names[name, ident])
            for key, name in resolved_group.items():
                stats.artists[key] += count
                stats.names.setdefault(("artist", key), name)


def summarize_periods(events, zone, start, lookup):
    previous, current = PeriodStats(), PeriodStats()
    with Progress("Aggregating listening statistics") as progress:
        for event in events:
            progress.note(" — ".join([", ".join(event[2]), event[1]]))
            (current if event[0] >= start else previous).add(event, zone, lookup)
            progress.advance()
    reconcile_artists(previous, current)
    return previous, current


def period_overlap(current, previous):
    """Jaccard overlap of observed normalized identities, not a taste rating."""
    if not previous:
        return "n/a", "No comparable previous-period entries"
    if not current:
        return "n/a", "No comparable current-period entries"
    shared = len(current.keys() & previous.keys())
    combined = len(current.keys() | previous.keys())
    rate = 100 * shared / combined
    percent = "<0.1%" if 0 < rate < 0.1 else f"{rate:.1f}%"
    return percent, f"{shared:,} shared / {combined:,} combined; {len(current):,} current, {len(previous):,} previous"


def prose_names(rows, limit=3):
    """Format positive ranked leaders as a short, bounded English list."""
    names = [progress_text(name, 100) for name, count in rows if count > 0][:limit]
    names = [name for name in names if name]
    if len(names) <= 1:
        return "".join(names)
    if len(names) == 2:
        return " and ".join(names)
    return ", ".join(names[:-1]) + ", and " + names[-1]


def period_taste_prose(current, previous, *, comparison_limited=False):
    """Describe only observed music in this source and calendar period."""
    if not current.plays:
        return "There are no usable music plays in this period, so a musical taste summary is unavailable."
    parts = [f"This period contains {current.plays:,} recorded music plays across "
             f"{len(current.artists):,} observed artists and {len(current.tracks):,} distinct name-based tracks."]
    for category, counter, phrase in (
            ("genre", current.genres, "The leading known genres are"),
            ("artist", current.artists, "The most frequently heard artists include"),
            ("track", current.tracks, "The most frequently heard tracks include"),
            ("album", current.albums, "The most frequently heard albums include")):
        names = prose_names(current.top(category, counter))
        if names:
            parts.append(f"{phrase} {names}.")
    if current.known:
        parts.append(f"Cached genre evidence covers {current.known / current.plays:.1%} of recorded music plays.")
    else:
        parts.append("No cached genre evidence is available; genres cannot be characterized.")
    if previous.artists and current.artists and not comparison_limited:
        shared = len(current.artists.keys() & previous.artists.keys())
        different = len(current.artists.keys() - previous.artists.keys())
        parts.append(f"{shared:,} observed artist identities also appear in the preceding period; "
                     f"{different:,} do not. This does not establish first-ever discoveries.")
    elif comparison_limited:
        parts.append("Previous-period coverage is limited, so changes in taste cannot be reliably characterized.")
    else:
        parts.append("No comparable previous-period artist data is available.")
    return " ".join(parts)


# Fixed, local-only script; the CSP permits exactly this code, not arbitrary scripts.
RANKING_SCRIPT = """(() => {
    "use strict";
    const rankings = JSON.parse(document.getElementById("ranking-data").textContent);
    const svgNS = "http://www.w3.org/2000/svg";
    const number = new Intl.NumberFormat("en-US");
    function element(tag, className, value) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (value !== undefined) node.textContent = value;
        return node;
    }
    function bar(value, maximum) {
        const svg = document.createElementNS(svgNS, "svg");
        for (const [name, val] of Object.entries({
            class: "bar-svg", width: "100%", height: "8", viewBox: "0 0 100 100",
            preserveAspectRatio: "none", "aria-hidden": "true", focusable: "false"
        })) svg.setAttribute(name, val);
        for (const [width, fill] of [[100, "#344448"],
            [value > 0 ? Math.max(0.5, 100 * value / maximum) : 0, "#74e0bd"]]) {
            const rect = document.createElementNS(svgNS, "rect");
            rect.setAttribute("width", width.toFixed(4));
            rect.setAttribute("height", "100");
            rect.setAttribute("fill", fill);
            svg.append(rect);
        }
        return svg;
    }
    for (const section of document.querySelectorAll("[data-ranking]")) {
        const rows = rankings[section.dataset.ranking];
        if (!Array.isArray(rows) || !rows.length) continue;
        const input = section.querySelector("input");
        const list = section.querySelector(".barlist");
        const status = section.querySelector(".ranking-status");
        let shown = Math.min(10, rows.length);
        function update(count) {
            if (!Number.isSafeInteger(count) || count < 1) {
                input.value = shown;
                return;
            }
            const limit = Math.min(count, rows.length);
            const fragment = document.createDocumentFragment();
            for (let index = 0; index < limit; index++) {
                const [name, value] = rows[index];
                const row = element("div", "barrow");
                const rail = element("div", "rail");
                rail.append(bar(value, rows[0][1] || 1));
                row.append(element("span", "", name), rail,
                           element("b", "", number.format(value)));
                fragment.append(row);
            }
            list.replaceChildren(fragment);
            shown = limit;
            input.value = limit;
            status.textContent = "Showing " + number.format(limit) + " of " +
                                 number.format(rows.length);
        }
        input.addEventListener("change", () => update(input.valueAsNumber));
        input.addEventListener("keydown", event => {
            if (event.key === "Enter") update(input.valueAsNumber);
        });
        section.querySelector(".ranking-all").addEventListener("click", () => update(rows.length));
        section.querySelector(".ranking-controls").hidden = false;
    }
})();"""
RANKING_DATA_MARKER = "<!-- ytmusic-assistant: ranking-data v1 -->"


def render_report(kind, label, source, zone_name, previous_day, start, end, partial, previous, current,
                  *, coverage_note="", comparison_limited=False):
    def safe(value):
        return escape(progress_text(value, 220), quote=True)

    def number(value):
        return f"{value:,}"

    def delta(value, old):
        if not previous.plays:
            return "No previous-period music data"
        if comparison_limited:
            return "Previous observed: " + number(old) + " (coverage limited)"
        if partial:
            return "Previous: " + number(old) + " (full period)"
        change = value - old
        rate = f" · {change / old:+.0%}" if old else ""
        return f"{change:+,} vs previous{rate}"

    def card(title, value, old=None, detail=None):
        subtitle = detail if detail is not None else delta(value, old)
        return f'<div class="tile"><span>{safe(title)}</span><strong>{safe(number(value) if isinstance(value, int) else value)}</strong><small>{safe(subtitle)}</small></div>'

    def bar_svg(value, maximum, *, vertical=False):
        # Explicit SVG geometry avoids percentage-sized empty CSS boxes.
        # Zero is empty; positive values remain visible even at very small ratios.
        extent = max(0.5, 100 * value / maximum) if value > 0 else 0
        if vertical:
            geometry = f'x="0" y="{100 - extent:.4f}" width="100" height="{extent:.4f}"'
            rail = ""
            width, height = "100%", "132"
        else:
            geometry = f'x="0" y="0" width="{extent:.4f}" height="100"'
            rail = '<rect width="100" height="100" fill="#344448"/>'
            width, height = "100%", "8"
        return (f'<svg class="bar-svg" xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                'viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" focusable="false">'
                f'{rail}<rect {geometry} fill="#74e0bd"/></svg>')

    def bars(title, rows, *, ranking=None):
        maximum = max((value for _, value in rows), default=0) or 1
        if not rows:
            return f'<section><h2>{safe(title)}</h2><p>No data in this period.</p></section>'
        controls = ""
        attributes = ""
        if ranking is not None:
            attributes = f' data-ranking="{ranking}"'
            initial = min(10, len(rows))
            controls = (
                f'<div class="ranking-controls" hidden><label for="rank-{ranking}">Ranking items</label>'
                f'<input id="rank-{ranking}" type="number" min="1" max="{len(rows)}" step="1" value="{initial}">'
                '<button type="button" class="ranking-all">All</button>'
                f'<small class="ranking-status" aria-live="polite">Showing {number(initial)} of {number(len(rows))}</small></div>')
            rows = rows[:initial]
        content = "".join(f'<div class="barrow"><span>{safe(name)}</span><div class="rail">{bar_svg(value, maximum)}</div><b>{number(value)}</b></div>'
                          for name, value in rows)
        return f'<section{attributes}><h2>{safe(title)}</h2>{controls}<div class="barlist">{content}</div></section>'

    def columns(title, rows):
        maximum = max((value for _, value in rows), default=0) or 1
        # Labels live in an accessible table as well as native browser tooltips.
        cells = "".join(f'<div title="{safe(name)}: {number(value)}">{bar_svg(value, maximum, vertical=True)}</div>' for name, value in rows)
        step = max(1, (len(rows) + 7) // 8)
        ticks = "".join(f'<span>{safe(name) if index % step == 0 else ""}</span>' for index, (name, _) in enumerate(rows))
        table = "".join(f"<tr><td>{safe(name)}</td><td>{number(value)}</td></tr>" for name, value in rows)
        return f'<section><h2>{safe(title)}</h2><div class="columns" role="img" aria-label="{safe(title)}">{cells}</div><div class="ticks" aria-hidden="true">{ticks}</div><details><summary>View values</summary><table>{table}</table></details></section>'

    days = (end - start).days
    active = len(current.days)
    peak_day = max(current.days, key=lambda day: (current.days[day], -day.toordinal()), default=None)
    peak_hour = max(current.hours, key=lambda hour: (current.hours[hour], -hour), default=None)
    streak = longest = 0
    for offset in range(days):
        streak = streak + 1 if current.days[start + timedelta(days=offset)] else 0
        longest = max(longest, streak)
    tiles = "".join([
        card("Artists", len(current.artists), len(previous.artists)),
        card("Albums", len(current.albums), len(previous.albums)),
        card("Tracks", len(current.tracks), len(previous.tracks)),
        card("Active days", active, len(previous.days)),
        card("Plays per active day", f"{current.plays / active:.1f}" if active else "n/a", detail="Music plays / active days"),
        card("Longest listening streak", f"{longest} days", detail="Consecutive active days"),
        card("Busiest day", peak_day.isoformat() if peak_day else "n/a", detail=f"{current.days[peak_day]} music plays" if peak_day else "No plays"),
        card("Peak listening hour", f"{peak_hour:02d}:00" if peak_hour is not None else "n/a", detail=f"{current.hours[peak_hour]} music plays" if peak_hour is not None else "No plays"),
        card("Listening time", f"{current.seconds / 3600:,.1f} h" if source == "Limusic" else "n/a",
             detail=("Recorded time, all playback" if source == "Limusic" else
                     "Actual listening time unavailable" if source.startswith("ListenBrainz") else "Not provided by scrobbles")),
    ])
    if kind == "yearly":
        activity = [(calendar.month_abbr[month], sum(value for day, value in current.days.items() if day.month == month)) for month in range(1, 13)]
    else:
        activity = [((start + timedelta(days=offset)).strftime("%d %b"), current.days[start + timedelta(days=offset)]) for offset in range(days)]
    rankings = {
        category: current.top(category, counter, limit=None)
        for category, counter in (("artist", current.artists), ("album", current.albums),
                                  ("track", current.tracks), ("genre", current.genres))
    }
    cards = "".join(bars(title, rankings[category], ranking=category) for category, title in (
        ("artist", "Top artists"), ("album", "Top albums"),
        ("track", "Top tracks"), ("genre", "Top known genres")))
    # Only aggregate display labels and counts are embedded; escape '<' so a
    # malicious music label cannot close the inert JSON script element.
    ranking_data = json.dumps({category: [(progress_text(name, 220), count) for name, count in rows]
                               for category, rows in rankings.items()}, ensure_ascii=True,
                              separators=(",", ":")).replace("<", "\\u003c")
    ranking_hash = b64encode(sha256(RANKING_SCRIPT.encode("utf-8")).digest()).decode("ascii")
    artist_overlap, artist_detail = period_overlap(current.artists, previous.artists)
    track_overlap, track_detail = period_overlap(current.tracks, previous.tracks)
    taste = "".join([
        card("Artists not heard last period",
             len(current.artists.keys() - previous.artists.keys()) if previous.artists and current.artists else "n/a",
             detail="Not necessarily new discoveries" if previous.artists and current.artists else artist_detail),
        card("Artist overlap", artist_overlap, detail=artist_detail),
        card("Track overlap", track_overlap, detail=track_detail),
        card("Known genre coverage", f"{current.known / current.plays:.1%}" if current.plays else "n/a", detail="Cached metadata only"),
    ])
    headline = ("Music playback events" if source == "Limusic" else
                "Listens" if source.startswith("ListenBrainz") else "Scrobbles")
    note = (" · Partial current period; previous-period counts are not duration-matched." if partial else "")
    listenbrainz_note = ("ListenBrainz: counts are submitted listens, not verified listening duration. "
                        "The observed dates and counts do not establish complete history coverage." if source.startswith("ListenBrainz") else "")
    css = """*{box-sizing:border-box}body{margin:0;background:#111719;color:#edf4f1;font:16px/1.5 system-ui,sans-serif}
main{max-width:1120px;margin:auto;padding:32px 24px 60px}header{border-top:5px solid #63d8b8;padding:26px 0 18px}
h1{font-size:clamp(34px,6vw,72px);line-height:1.04;margin:12px 0}h2{font-size:19px;margin:0 0 20px}
h3{font-size:14px;letter-spacing:.13em;text-transform:uppercase;color:#92c6b8;margin:34px 0 12px}
a{color:#74e0bd}p,small{color:#a5b7b2}small{display:block;font-size:13px}.eyebrow{letter-spacing:.16em;color:#74e0bd;font-size:13px;font-weight:700}
.hero{font-size:clamp(46px,8vw,96px);font-weight:750;color:#74e0bd;line-height:1.1;font-variant-numeric:tabular-nums}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}
.tile,section{background:#1c2528;border:1px solid #334346;border-radius:12px;padding:20px;min-width:0}
.tile span{display:block;color:#a5b7b2;font-size:13px;text-transform:uppercase;letter-spacing:.04em}
.tile strong{display:block;font-size:30px;font-weight:700;margin:7px 0;overflow-wrap:anywhere}
.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,440px),1fr));gap:12px}
.barlist{display:grid;grid-template-columns:minmax(0,2fr) minmax(36px,1fr) max-content;gap:10px 12px;align-items:center;font-size:13px}
.barrow{display:contents}.barrow b{text-align:right;font-variant-numeric:tabular-nums}
.barrow span{overflow-wrap:anywhere}.rail{height:8px;min-width:0;border-radius:6px;overflow:hidden}
.ranking-controls:not([hidden]){display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:0 0 16px;font-size:13px}
.ranking-controls input,.ranking-controls button{font:inherit;color:inherit;background:#263437;border:1px solid #607b76;border-radius:5px;padding:5px 8px}
.ranking-controls input{width:7em}.ranking-controls button{cursor:pointer}.ranking-status{margin-left:auto}
.ranking-controls :focus-visible{outline:2px solid #74e0bd;outline-offset:2px}
.bar-svg{display:block;width:100%}.rail .bar-svg{height:8px}
.columns{height:136px;display:flex;align-items:stretch;gap:3px;border-bottom:1px solid #49635e;padding-bottom:3px}
.columns div{flex:1 1 0;min-width:0}.columns .bar-svg{height:132px}
.ticks{display:flex;gap:3px;height:20px;margin-top:6px;color:#a5b7b2;font-size:10px}.ticks span{flex:1;min-width:0;white-space:nowrap}
details{margin-top:12px;color:#a5b7b2}table{width:100%;font-size:13px}td:last-child{text-align:right}footer{margin-top:24px;color:#a5b7b2;font-size:13px}
@media print{body{background:#fff;color:#111}.tile,section{background:#f4f4f4;border-color:#ccc;break-inside:avoid}p,small,footer,.tile span{color:#444}.hero,.eyebrow,h3{color:#17634f}}
"""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{ranking_hash}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{safe(label)} · Listening report</title><style>{css}</style></head><body><main>
<header><nav><a href="index.html">All listening reports</a></nav><div class="eyebrow">YTMusic Assistant · {safe(source)}</div><h1>Your {safe(kind)} in music</h1>
<p>{start.isoformat()} — {(end-timedelta(days=1)).isoformat()} · {safe(zone_name)}{safe(note)}</p>
{f"<p>{safe(coverage_note)}</p>" if coverage_note else ""}
<div class="hero">{number(current.plays)}</div><div>{headline} · {safe(delta(current.plays, previous.plays))}</div>
<p>Previous period: {previous_day.isoformat()} — {(start-timedelta(days=1)).isoformat()} · {number(previous.plays)} recorded music plays</p>
<p>{safe(f"Previous-period observed music dates: {min(previous.days).isoformat()} — {max(previous.days).isoformat()}" if previous.days else "No usable music records in the previous period. Comparisons are unavailable; missing data does not establish that you did not listen.")}</p><p>{number(previous.events)} previous-period source events · {number(previous.events - previous.plays)} excluded from music counts</p></header>
<div class="grid">{tiles}</div><h3>Listening activity</h3><div class="charts">
{columns("Daily activity" if kind != "yearly" else "Monthly activity", activity)}
{columns("Listening clock · local hours", [(f"{hour:02d}:00", current.hours[hour]) for hour in range(24)])}
{bars("Weekday activity", [(calendar.day_name[day], current.weekdays[day]) for day in range(7)])}</div>
<h3>Musical taste this period</h3><section><p>{escape(period_taste_prose(current, previous, comparison_limited=comparison_limited))}</p></section>
<h3>Your favourites this period</h3><div class="charts">{cards}</div>
<h3>Taste across your own periods</h3><div class="grid">{taste}</div>
<footer>Private local report. Track and album counts use normalized names and credits, not verified recording IDs. Limusic artist counts use linked IDs when available and unambiguous name matching, with the lead artist for plain credits. Genre counts may overlap. Missing albums and genre evidence are not inferred. No comparisons with other accounts. {safe(f"Limusic: {current.events:,} recorded events, {current.events-current.plays:,} excluded from music rankings.") if source == "Limusic" else safe(listenbrainz_note) if listenbrainz_note else "Only completed scrobbles in the supplied history are counted; actual listening time is unavailable."} Source coverage may be incomplete.</footer>
{RANKING_DATA_MARKER}
<script type="application/json" id="ranking-data">{ranking_data}</script>
<script>{RANKING_SCRIPT}</script>
</main></body></html>"""



TASTE_CLOUD_MARKER = "<!-- ytmusic-assistant: taste-cloud v1 -->"
TASTE_CLOUD_FILENAME = "taste-cloud.html"

TASTE_CLOUD_SOURCES = {
    "lastfm-live": "Last.fm (live)",
    "lastfm-csv": "Last.fm (CSV)",
    "listenbrainz": "ListenBrainz",
    "limusic": "Limusic",
}
TASTE_CLOUD_SCOPES = {
    "recent": "Recent listening",
    "all-time": "All-time listening",
    "loved": "Loved tracks",
    "hated": "Hated tracks",
    "export-history": "Imported listening history",
    "last-30-days": "Last 30 days",
}


def taste_cloud_entries(summary, key, *, observed=False):
    """Use only the cached ranking, without extrapolating beyond its coverage."""
    rows = summary.get(key, [])
    if not isinstance(rows, list):
        raise DownloadError("Invalid cached taste ranking.")
    result = []
    for row in rows[:10]:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            raise DownloadError("Invalid cached taste tag.")
        name = row["name"].strip()
        identity = (norm(name),)
        if key in ("top_songs", "top_albums"):
            artist = row.get("artist")
            if not isinstance(artist, str):
                raise DownloadError("Invalid cached taste artist credit.")
            identity += (norm(artist),)
            if artist.strip():
                name += " — " + artist.strip()
        count = row.get("scrobbles" if observed else "count")
        if type(count) is not int or count < 0:
            raise DownloadError("Invalid cached taste tag count.")
        if identity[0]:
            result.append((identity, name, count))
    return sorted(result, key=lambda row: (-row[2], row[1].casefold(), row[1]))


def taste_cloud_rows(summary, key, *, observed=False):
    return [(name, count) for _, name, count in taste_cloud_entries(summary, key, observed=observed)]


TASTE_CLOUD_CATEGORIES = (("top_genres", "Genres"), ("top_artists", "Artists"),
                          ("top_songs", "Songs"), ("top_albums", "Albums"))
TASTE_CLOUD_SERVICES = {"lastfm-live": "Last.fm", "lastfm-csv": "Last.fm",
                       "listenbrainz": "ListenBrainz", "limusic": "Limusic"}
TASTE_HISTORY_PRIORITY = {"all-time": 3, "export-history": 3, "recent": 2, "last-30-days": 1}


def select_taste_profiles(profiles):
    """Pick one broad listening snapshot and one loved snapshot per service."""
    from math import isfinite

    selected = {}
    for profile in profiles:
        source, scope, summary = profile["source"], profile["scope"], profile["summary"]
        service = TASTE_CLOUD_SERVICES[source]
        if scope == "hated" or not summary["music_entries"]:
            continue
        if scope == "loved":
            slot, priority = "loved", 1
        elif scope in TASTE_HISTORY_PRIORITY:
            slot, priority = "listening", TASTE_HISTORY_PRIORITY[scope]
        else:
            continue
        checked = profile.get("checked")
        # Invalid timestamps do not outrank a valid refresh date.
        checked = checked if type(checked) in (float, int) and isfinite(checked) else float("-inf")
        rank = (priority, checked, source)
        key = (service, slot)
        if key not in selected or rank > selected[key][0]:
            selected[key] = (rank, profile)

    return selected


def overall_taste_clouds(profiles):
    """Compare bounded positive rankings with a soft artist-only dislike adjustment."""
    from fractions import Fraction

    selected = select_taste_profiles(profiles)
    sources = []
    for (service, slot), (_, profile) in sorted(selected.items()):
        sources.append(f"{TASTE_CLOUD_SOURCES[profile['source']]}: {TASTE_CLOUD_SCOPES[profile['scope']]}")

    # Negative feedback from overlapping services must not stack. Only the
    # strongest bounded penalty for each artist applies to their positive score.
    penalties = {}
    for profile in profiles:
        if profile["scope"] != "hated":
            continue
        for item in artist_dislike_penalties(profile["summary"]):
            identity = (norm(item["name"]),)
            penalties[identity] = max(penalties.get(identity, 0), item["penalty_percent"])

    result = {}
    for key, _ in TASTE_CLOUD_CATEGORIES:
        by_service = {}
        labels = {}
        for (service, slot), (_, profile) in sorted(selected.items()):
            # For loved rankings use explicit membership counts, not play counts.
            entries = taste_cloud_entries(profile["summary"], key)
            # Uncredited song/album names cannot identify the same recording across sources.
            if key in ("top_songs", "top_albums"):
                entries = [entry for entry in entries if entry[0][1]]
            maximum = max((count for _, _, count in entries), default=0)
            if not maximum:
                continue
            scores = by_service.setdefault(service, {})
            for identity, name, count in entries:
                if not count:
                    continue
                value = Fraction(count, maximum)
                scores[identity] = max(scores.get(identity, 0), value)
                labels[identity] = min(labels.get(identity, name), name, key=lambda label: (label.casefold(), label))
        combined = {}
        for scores in by_service.values():
            for identity, score in scores.items():
                combined[identity] = combined.get(identity, 0) + score
        if key == "top_artists":
            combined = {identity: score * Fraction(100 - penalties.get(identity, 0), 100)
                        for identity, score in combined.items()}
        # The denominator counts each contributing service once, not its events or scopes.
        ranked = sorted(combined.items(), key=lambda row: (-row[1], row[0]))[:10]
        rows = [(labels[identity], float(score * 100 / len(by_service))) for identity, score in ranked]
        result[key] = (rows, tuple(sorted(by_service)))
    return result, sources


def cached_consumption_rows(profiles):
    """One labelled listening snapshot per service; never combine counts."""
    from math import isfinite

    rows = []
    for (service, slot), (_, profile) in sorted(select_taste_profiles(profiles).items()):
        if slot != "listening":
            continue
        data = profile["summary"]
        total = data.get("music_entries")
        if type(total) is not int or total < 0:
            continue
        scope = profile["scope"]
        if data.get("bounded_live_sample"):
            scope = "bounded sample"
        elif scope == "export-history":
            scope = "imported history"
        elif scope == "recent":
            scope = "recent sample"
        unit = {"Last.fm": "scrobbles", "ListenBrainz": "listens", "Limusic": "music plays"}[service]
        row = {"label": f"{service} ({scope})", "count": total, "unit": unit}
        for key in ("distinct_songs", "distinct_artists", "distinct_albums"):
            count = data.get(key)
            if type(count) is int and count >= 0:
                row[key] = count
        seconds = data.get("listening_seconds")
        if (service == "Limusic" and type(seconds) in (int, float)
                and seconds >= 0 and isfinite(seconds)):
            row["listening_hours"] = seconds / 3600
        rows.append(row)
    return rows


def cached_daily_rows(profiles):
    """Use one newest dated snapshot per service, never sum overlapping histories."""
    from datetime import date, timedelta
    from math import isfinite
    selected = {}
    for profile in profiles:
        if profile["scope"] not in TASTE_HISTORY_PRIORITY:
            continue
        data = profile["summary"]
        counts = data.get("daily_music_entries_utc")
        end = data.get("daily_utc_end")
        if not isinstance(counts, dict) or not counts or not isinstance(end, str):
            continue
        try:
            last = date.fromisoformat(end)
            if last.toordinal() < 7:
                continue
            valid = {date.fromisoformat(day): count for day, count in counts.items()
                     if type(count) is int and count > 0}
            valid = {day: count for day, count in valid.items()
                     if 0 <= (last - day).days < 7}
        except (TypeError, ValueError, OverflowError):
            continue
        if not valid:
            continue
        service = TASTE_CLOUD_SERVICES[profile["source"]]
        checked = profile.get("checked")
        checked = checked if type(checked) in (int, float) and isfinite(checked) else float("-inf")
        rank = (last, checked, TASTE_HISTORY_PRIORITY[profile["scope"]], profile["source"])
        if service not in selected or rank > selected[service][0]:
            selected[service] = (rank, valid)
    if not selected:
        return []
    last = max(rank[0] for rank, _ in selected.values())
    rows = []
    for offset in range(7):
        day = last - timedelta(days=offset)
        rows.append((day.isoformat(), {service: counts[day] for service, (_, counts) in selected.items()
                                      if day in counts}))
    return rows


def overall_taste_prose(combined, *, compact=False):
    """Describe the same normalized positive rankings as the overall clouds."""
    if compact:
        genres = prose_names(combined["top_genres"][0], limit=2)
        artists = prose_names(combined["top_artists"][0], limit=2)
        parts = []
        if genres:
            parts.append(f"Leading genres include {genres}.")
        if artists:
            parts.append(f"Prominent artists include {artists}.")
        if not parts:
            songs = prose_names(combined["top_songs"][0], limit=2)
            albums = prose_names(combined["top_albums"][0], limit=2)
            if songs:
                parts.append(f"Standout tracks include {songs}.")
            elif albums:
                parts.append(f"Prominent albums include {albums}.")
        return " ".join(parts)
    parts = []
    for key, phrase in (
            ("top_genres", "Your saved taste profile is led by"),
            ("top_artists", "Prominent artists include"),
            ("top_songs", "Standout tracks include"),
            ("top_albums", "Prominent albums include")):
        names = prose_names(combined[key][0])
        if names:
            parts.append(f"{phrase} {names}.")
    if not parts:
        return "No positive ranked taste evidence is available in the saved profiles."
    if not combined["top_genres"][0]:
        parts.append("There is not enough cached genre evidence to characterize your genre preferences.")
    services = sorted({service for _, contributors in combined.values() for service in contributors})
    parts.append("This portrait reflects bounded, normalized positive rankings from "
                 + ", ".join(services) + ", not summed plays or a complete listening history.")
    return " ".join(parts)


def render_taste_cloud(profiles):
    """Accessible offline tag clouds, scaled independently within each ranking."""
    from math import sqrt

    def cloud(heading, rows, unit, *, scores=False):
        if not rows:
            return f'<section class="cloud"><h3>{escape(heading)}</h3><p class="muted">No cached tags.</p></section>'
        maximum = max(count for _, count in rows)
        tags = []
        for name, count in rows:
            size = 0.94 + 1.86 * sqrt(count / maximum) if maximum else 0.94
            tier = min(3, int(4 * count / maximum)) if maximum else 0
            display = ("<0.1" if 0 < count < 0.05 else f"{count:.1f}") if scores else f"{count:,}"
            tags.append(f'<li class="tag tier-{tier}" style="font-size:{size:.2f}rem">'
                        f'<span>{escape(name)}</span><small>{escape(display)}</small></li>')
        return (f'<section class="cloud"><h3>{escape(heading)}</h3><p class="muted">{escape(unit)}</p>'
                f'<ul aria-label="{escape(heading + " — " + unit, quote=True)}">{"".join(tags)}</ul></section>')

    cards = []
    links = []
    for index, profile in enumerate(profiles, 1):
        source, scope, summary = profile["source"], profile["scope"], profile["summary"]
        if not isinstance(summary, dict) or source not in TASTE_CLOUD_SOURCES or scope not in TASTE_CLOUD_SCOPES:
            raise DownloadError("Invalid or unsupported cached taste profile.")
        total = summary.get("music_entries")
        if type(total) is not int or total < 0:
            raise DownloadError("Invalid cached taste entry count.")
        title = TASTE_CLOUD_SOURCES[source] + " · " + TASTE_CLOUD_SCOPES[scope]
        try:
            checked = datetime.fromtimestamp(profile["checked"], timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        except (ValueError, TypeError, OverflowError, OSError):
            checked = "Unknown"
        negative = scope == "hated"
        cached_dislikes = negative and source == "limusic"
        if cached_dislikes:
            title = "Limusic · Cached disliked songs"
        feedback = scope in ("loved", "hated")
        ranked_loved = scope == "loved" and isinstance(summary.get("loved_history_entries"), int)
        unit = ("Cached disliked songs, not plays" if cached_dislikes else "Hated-track entries, not plays" if negative else "Loved-track entries, not plays" if feedback
                else "Scrobbles" if source.startswith("lastfm-") else "Listens" if source == "listenbrainz"
                else "Recorded music playback events")
        details = [f"Cache updated: {checked}", f"{total:,} music entries"]
        coverage = summary.get("genre_coverage")
        if isinstance(coverage, dict) and type(coverage.get("present")) is int and type(coverage.get("total")) is int:
            details.append(f"Known genre evidence: {coverage['present']:,}/{coverage['total']:,}")
        requested = profile.get("requested_count")
        if type(requested) is int and scope == "recent":
            details.append(f"Requested sample: {requested:,}")
        if scope == "export-history":
            details.append("Export coverage may be incomplete.")
        if summary.get("bounded_live_sample"):
            details.append("Bounded live sample; not full history.")
        if negative:
            details.append("Disliked songs are strong negative hints; artists receive only soft penalties.")
            if summary.get("distinct_disliked_artist_songs") is not True:
                details.append("Refresh taste to enable artist penalties for this older snapshot.")
        if cached_dislikes:
            details.append("Playback-time ratings may be stale or incomplete; not a current dislike list.")
        if ranked_loved:
            details.append("Loved songs ranked by observed history scrobbles; zero does not establish never played.")
        sections = []
        for key, heading in TASTE_CLOUD_CATEGORIES:
            if negative and key != "top_songs" and not (
                    key == "top_artists" and summary.get("distinct_disliked_artist_songs") is True):
                continue
            observed = ranked_loved and key == "top_songs"
            if negative and key == "top_artists":
                sections.append(cloud("Soft artist penalties",
                                      [(item["name"], item["penalty_percent"])
                                       for item in artist_dislike_penalties(summary)],
                                      "Percent reduction (5% per distinct disliked song, maximum 25%)"))
            else:
                sections.append(cloud(heading, taste_cloud_rows(summary, key, observed=observed),
                                      "Observed scrobbles of loved songs" if observed else unit))
        links.append(f'<a href="#profile-{index}">{escape(title)}</a>')
        cards.append(f'<article class="profile{" negative" if negative else ""}" id="profile-{index}">'
                     f'<header><h2>{escape(title)}</h2><p>{escape(" · ".join(details))}</p></header>'
                     f'<div class="grid">{"".join(sections)}</div></article>')

    combined, sources = overall_taste_clouds(profiles)
    overall_sections = []
    for key, heading in TASTE_CLOUD_CATEGORIES:
        rows, services = combined[key]
        unit = "Relative taste score (0–100), not plays"
        if services:
            unit += " · " + ", ".join(services)
        overall_sections.append(cloud(heading, rows, unit, scores=True))
    evidence = "; ".join(sources) if sources else "No positive cached profiles available."
    overall = (
        '<article class="profile overall" id="overall"><header><h2>Overall music taste</h2>'
        '<p>Equal weight per contributing service, based on the broadest saved listening window '
        'and saved loved-track membership. Within each ranking the highest count is 100; '
        'each service contributes its highest normalized value for a tag, then service scores are averaged. '
        'Hated feedback contributes no positive score. Artist scores are reduced by 5% per distinct disliked song, '
        'up to 25%; only the strongest penalty across services applies. Song, album and genre scores are unchanged. '
        'A tag missing from a service ranking contributes zero to this score, not proof of no listening. '
        'Only cached leaders are compared.</p>'
        f'<p>Selected evidence: {escape(evidence)}</p></header>'
        f'<section class="cloud"><h3>Musical taste in words</h3>'
        f'<p id="taste-prose-v1">{escape(overall_taste_prose(combined))}</p></section>'
        f'<div class="grid">{"".join(overall_sections)}</div></article>')

    return f"""<!doctype html>
{TASTE_CLOUD_MARKER}
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Your music taste · Tag cloud</title>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#111719;color:#edf4f1;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:1120px;margin:auto;padding:32px 24px 60px}}main>header{{border-top:5px solid #63d8b8;padding:26px 0 18px}}
h1{{font-size:clamp(34px,6vw,72px);line-height:1.04;margin:12px 0}}h2{{font-size:20px;margin:0 0 16px}}h3{{font-size:14px;letter-spacing:.13em;text-transform:uppercase;color:#92c6b8;margin:0 0 12px}}
a{{color:#74e0bd}}p,small,footer{{color:#a5b7b2}}.eyebrow{{letter-spacing:.16em;color:#74e0bd;font-size:13px;font-weight:700}}
nav{{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 24px}}nav a{{border:1px solid #334346;border-radius:8px;padding:7px 12px;text-decoration:none}}nav a:hover,nav a:focus-visible{{text-decoration:underline}}
.profile{{background:#1c2528;border:1px solid #334346;border-radius:12px;padding:20px;margin:16px 0;scroll-margin-top:16px}}.profile header p{{font-size:13px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:12px}}
.cloud{{background:#202b2e;border:1px solid #405052;border-radius:12px;padding:20px;min-width:0}}.cloud p{{font-size:13px;margin:0 0 16px}}
ul{{list-style:none;padding:0;margin:0;display:flex;flex-wrap:wrap;justify-content:center;align-items:baseline;gap:10px 16px}}
.tag{{display:inline-flex;flex-wrap:wrap;align-items:baseline;justify-content:center;gap:.3em;max-width:100%;overflow-wrap:anywhere;line-height:1.12;font-weight:650;text-align:center}}.tag span{{min-width:0;overflow-wrap:anywhere}}
.tag small{{font-size:12px;font-weight:500;white-space:nowrap;font-variant-numeric:tabular-nums}}
.tier-0{{color:#a5b7b2}}.tier-1{{color:#edf4f1}}.tier-2{{color:#92c6b8}}.tier-3{{color:#74e0bd}}.negative .tag{{color:#f0a9a9}}
footer{{margin-top:24px;font-size:13px}}
@media(max-width:600px){{main{{padding:20px 10px 36px}}.profile,.cloud{{padding:12px}}}}
@media print{{body{{background:#fff;color:#111}}nav{{display:none}}.profile,.cloud{{background:#f4f4f4;border-color:#ccc}}.cloud{{break-inside:avoid}}p,small,footer,.tag small,.tier-0,.tier-1{{color:#444}}.eyebrow,h3,a,.tier-2,.tier-3{{color:#17634f}}.negative .tag{{color:#923d3d}}}}
</style></head><body><main>
<header><div class="eyebrow">YTMusic Assistant · Private local taste report</div><h1>Your music taste</h1>
<p>Explore the genres, artists, songs and albums in your saved taste profiles. Larger type means a higher count or relative score within that cloud; the corresponding value appears beside every tag.</p>
<p class="muted">Only the up to ten cached leaders per category are available. Overall scores compare normalized rankings; source-specific clouds retain their own counts and scales. Overlapping listening histories are never added together.</p></header>
<nav aria-label="Taste profiles"><a href="./index.html">All reports</a><a href="#overall">Overall taste</a>{"".join(links)}</nav>
{overall}
{"".join(cards)}
<footer>Generated offline from saved aggregate taste snapshots, not a live account lookup. Counts represent the units shown in each cloud; name-based identities are not verified recording IDs. Missing tags are not inferred. No third-party assets, scripts or raw listening history.</footer>
</main></body></html>"""


def export_taste_cloud(config, args):
    if any(getattr(args, name, None) is not None for name in
           ("lastfm_file", "limusic_db", "listenbrainz_file", "stats_timezone")):
        raise DownloadError("The taste tag cloud reads saved profiles only; source and timezone options are not supported.")
    requested = getattr(args, "stats_output", None)
    output = Path(requested).expanduser() if requested else Path(config) / "stats" / TASTE_CLOUD_FILENAME
    if output.name == "index.html":
        raise DownloadError("index.html is reserved for the stats overview; choose another HTML filename.")
    if output.suffix.lower() not in (".html", ".htm"):
        raise DownloadError("--stats-output must be an HTML filename.")
    if output.exists() or output.is_symlink():
        if owned_taste_cloud(output, allow_legacy=True) is None:
            raise DownloadError("Cannot replace unrelated taste cloud output; choose another HTML filename.")
    with Progress("Reading cached music taste"):
        try:
            with inspect_connection(config, "taste.sqlite3") as db:
                if db is None or not db.execute("SELECT 1 FROM sqlite_schema WHERE name='taste_profiles' AND type='table'").fetchone():
                    raise DownloadError("No saved taste profiles; run Refresh taste first.")
                profiles = database_status_stats(db, "taste_profiles", False)["profiles"]
        except (OSError, sqlite3.Error):
            raise DownloadError("Cannot read saved taste profiles.") from None
        if not profiles:
            raise DownloadError("No saved taste profiles; run Refresh taste first.")
        html = render_taste_cloud(profiles)
    result = {"path": str(output), "preview": args.dry_run, "profiles": len(profiles)}
    if args.dry_run:
        status_print("info", f"Preview: {len(profiles)} taste profiles; would export {progress_text(output)}.")
    else:
        result["retired_clouds"] = publish_taste_cloud(output, html)
        command_summary(f"Saved taste tag cloud: {progress_text(output)}")
        result["overview"] = refresh_overview(output.parent)
    record_json_result("taste_tag_cloud", result)


@Progress.operation()
def export_report(config, plan, args, live_events):
    kind, period, source = plan
    if kind == "taste-cloud":
        return export_taste_cloud(config, args)
    if kind == "overview":
        if any(getattr(args, name, None) is not None for name in
               ("lastfm_file", "limusic_db", "listenbrainz_file", "stats_timezone")):
            raise DownloadError("The stats overview reads existing HTML reports; no source or timezone options are needed.")
        requested = getattr(args, "stats_output", None)
        directory = Path(requested).expanduser() if requested else Path(config) / "stats"
        if directory.suffix.lower() in (".html", ".htm"):
            raise DownloadError("--stats-output must be a directory for the stats overview.")
        return export_overview(directory, preview=args.dry_run)
    zone, zone_name = report_zone(getattr(args, "stats_timezone", None))
    if period == "all":
        return export_all_months(config, args, zone, zone_name, source, live_events)
    previous, start, end, label, since, split, until, partial = calendar_period(kind, period, zone)
    csv_path = getattr(args, "lastfm_file", None)
    limusic_path = getattr(args, "limusic_db", None)
    listenbrainz_path = getattr(args, "listenbrainz_file", None)
    if any(path is not None and source != name for name, path in (
            ("lastfm", csv_path), ("limusic", limusic_path), ("listenbrainz", listenbrainz_path))):
        raise DownloadError("Select the source matching the report command.")
    if source == "listenbrainz" and kind == "yearly" and listenbrainz_path is None:
        raise DownloadError("Yearly ListenBrainz reports require --listenbrainz-file PATH with a history ZIP export covering both years.")
    source_name = ("Limusic" if source == "limusic" else
                   ("ListenBrainz ZIP" if listenbrainz_path is not None else "ListenBrainz")
                   if source == "listenbrainz" else "Last.fm CSV" if csv_path is not None else "Last.fm")
    requested = getattr(args, "stats_output", None)
    output = Path(requested).expanduser() if requested else Path(config) / "stats" / f"{source_name.lower().replace('.', '').replace(' ', '-')}-{kind}-{label}.html"
    if output.suffix.lower() not in (".html", ".htm"):
        raise DownloadError("--stats-output must be an HTML filename.")
    if output.exists() or output.is_symlink():
        raise DownloadError("Report already exists; choose a different --stats-output (no overwrite).")
    lookup = taste_genre_lookup(config)
    def listenbrainz_events():
        source_events = (listenbrainz_export_events(listenbrainz_path) if listenbrainz_path is not None
                         else listenbrainz_window(config, since, until))
        with closing(source_events):
            for event in source_events:
                if since <= event[0] < until:
                    yield event

    events = (limusic_events(limusic_path, since, until, artist_identity=True) if source == "limusic" else
              listenbrainz_events() if source == "listenbrainz" else
              dated_csv(csv_path, since, until) if csv_path is not None else live_events(since, until))
    Progress.plan_phases(("Read history", "Render report") + (() if args.dry_run else ("Publish report", "Update index")))
    Progress.start_phase("Read history")
    with closing(events):
        before, current = summarize_periods(events, zone, split, lookup)
    Progress.start_phase("Render report")
    with Progress("Rendering listening report"):
        html = render_report(kind, label, source_name, zone_name, previous, start, end, partial, before, current)
    result = {"source": source_name, "period": label, "period_type": kind,
              "timezone": zone_name, "partial": partial, "music_plays": current.plays,
              "path": str(output), "preview": args.dry_run}
    if args.dry_run:
        status_print("info", f"Preview: {current.plays:,} music plays in {label}; would export {progress_text(output)}.")
        record_json_result("listening_report", result)
        return
    Progress.start_phase("Publish report")
    with Progress("Publishing listening report"):
        publish_report(output, html)
    command_summary(f"Saved listening report: {progress_text(output)}")
    Progress.start_phase("Update index")
    result["overview"] = refresh_overview(output.parent)
    record_json_result("listening_report", result)


def publish_report(output, html):
    """Atomically publish a private HTML file without overwriting existing data."""
    temporary = None
    try:
        output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(html)
        # Atomic no-overwrite publication, including a concurrently created target.
        os.link(temporary, output)
    except OSError:
        raise DownloadError("Cannot publish private HTML report; check output directory or choose a new filename.") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

def export_all_months(config, args, zone, zone_name, source, live_events):
    """Aggregate one authorized history stream once; never persist raw events."""
    csv_path = getattr(args, "lastfm_file", None)
    limusic_path = getattr(args, "limusic_db", None)
    path = getattr(args, "listenbrainz_file", None)
    if any(value is not None and source != name for name, value in (
            ("lastfm", csv_path), ("limusic", limusic_path), ("listenbrainz", path))):
        raise DownloadError("Select the source matching the report command.")
    live = source == "listenbrainz" and path is None
    if source == "listenbrainz":
        source_name = "ListenBrainz live sample" if live else "ListenBrainz ZIP"
        prefix = "listenbrainz-live" if live else "listenbrainz-zip"
        coverage = "bounded_recent_sample" if live else "supplied_export"
    elif source == "lastfm":
        source_name = "Last.fm CSV" if csv_path is not None else "Last.fm"
        prefix = "lastfm-csv" if csv_path is not None else "lastfm"
        coverage = "supplied_export" if csv_path is not None else "available_history"
    else:
        source_name, prefix, coverage = "Limusic", "limusic", "local_database"
    requested = getattr(args, "stats_output", None)
    directory = Path(requested).expanduser() if requested else Path(config) / "stats"
    if directory.suffix.lower() in (".html", ".htm") or (directory.exists() and not directory.is_dir()):
        raise DownloadError("--stats-output must be a directory for all-month reports.")
    now = datetime.now(zone)
    cutoff = int(now.timestamp()) + 1
    months = {}
    lookup = taste_genre_lookup(config)
    if source == "listenbrainz":
        source_events = (listenbrainz_window(config, 1, cutoff, recent_sample=True) if live else
                         listenbrainz_export_events(path))
    elif source == "lastfm":
        source_events = dated_csv(csv_path, 1, cutoff) if csv_path is not None else live_events(1, cutoff)
    else:
        source_events = limusic_events(limusic_path, 1, cutoff, artist_identity=True)
    Progress.plan_phases(("Read history", "Export months") + (() if args.dry_run else ("Update index",)))
    Progress.start_phase("Read history")
    with closing(source_events) as events, Progress(f"Aggregating monthly {source_name} statistics") as progress:
        for event in events:
            if 1 <= event[0] < cutoff:
                day = datetime.fromtimestamp(event[0], zone).date().replace(day=1)
                if day not in months:
                    months[day] = PeriodStats()
                months[day].add(event, zone, lookup)
            progress.note(" — ".join([", ".join(event[2]), event[1]]))
            progress.advance()
    if not months:
        raise DownloadError(f"No timestamped {source_name} listening events available before the current cutoff.")
    oldest = min(months)
    if live:
        status_print("warning", "Using a bounded recent ListenBrainz sample (up to 10,000 listens); older months may be missing.")
    results = []
    Progress.plan_overall(len(months))
    Progress.start_phase("Export months")
    with Progress(f"Exporting monthly {source_name} reports", len(months), track_overall=True) as progress:
        for month in sorted(months):
            previous, start, end, label, _, _, _, partial = calendar_period(
                "monthly", month.strftime("%Y-%m"), zone, now)
            current = months[month]
            before = months.get(previous) or PeriodStats()
            if source == "limusic":
                # Resolve each adjacent pair independently; reconciliation mutates
                # counters and a month participates in two distinct comparisons.
                from copy import deepcopy
                before, current = deepcopy(before), deepcopy(current)
                reconcile_artists(before, current)
            output = directory / f"{prefix}-monthly-{label}.html"
            comparison_limited = live and (month == oldest or previous == oldest)
            coverage_note = ""
            if live:
                coverage_note = ("Recent live sample (at most ten API pages); older history may be missing. "
                                 "The earliest observed month may be incomplete. "
                                 "Overlap uses observed entries only.")
            progress.note(label)
            exists = output.exists() or output.is_symlink()
            status = "skipped-existing" if exists else "preview" if args.dry_run else "saved"
            if not exists and not args.dry_run:
                html = render_report("monthly", label, source_name, zone_name,
                                     previous, start, end, partial, before, current,
                                     coverage_note=coverage_note, comparison_limited=comparison_limited)
                publish_report(output, html)
            results.append({"period": label, "music_plays": current.plays, "partial": partial,
                            "path": str(output), "status": status,
                            "coverage_limited": comparison_limited})
            progress.advance()
    counts = Counter(item["status"] for item in results)
    command_summary(f"{source_name} monthly reports: {counts['saved']} saved, {counts['preview']} planned, "
                    f"{counts['skipped-existing']} existing skipped")
    print("Report directory: " + progress_text(directory))
    Progress.start_phase("Update index")
    overview = None if args.dry_run else refresh_overview(directory)
    record_json_result("listening_reports", {"source": source_name, "period_type": "monthly",
                       "overview": overview,
                       "coverage": coverage,
                       "timezone": zone_name, "preview": args.dry_run, "reports": results,
                       "saved": counts["saved"], "planned": counts["preview"],
                       "skipped_existing": counts["skipped-existing"]})


OVERVIEW_MARKER = "<!-- ytmusic-assistant: listening-report-index v1 -->"
REPORT_SOURCES = {"Last.fm", "Last.fm CSV", "Limusic", "ListenBrainz",
                  "ListenBrainz ZIP", "ListenBrainz live sample"}


def read_report_html(path, *, calendar_prefix=False):
    """Bounded, non-following reads of regular HTML files only."""
    limit = 2 * 1024 * 1024
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or (info.st_size > limit and not calendar_prefix):
            raise ValueError("Not a bounded regular HTML file")
        data = stream.read(limit + 1)
        if calendar_prefix:
            # Calendar reports put their aggregate summary before the potentially
            # large ranking payload. The index never needs to parse that payload.
            boundary = data.find(RANKING_DATA_MARKER.encode("ascii"))
            if boundary >= 0 and data[:boundary].rstrip().endswith(b"</footer>"):
                data = data[:boundary]
        if len(data) > limit:
            raise ValueError("Oversized HTML file")
        return data.decode("utf-8")


def taste_cloud_info(html):
    """Recognize the original generated format and its new explicit marker."""
    if ('<title>Your music taste · Tag cloud</title>' not in html
            or '<div class="eyebrow">YTMusic Assistant · Private local taste report</div><h1>Your music taste</h1>' not in html
            or not html.rstrip().endswith("</main></body></html>")):
        return None
    profiles = len(re.findall(r'<article class="profile(?: negative)?" id="profile-[1-9][0-9]*">', html))
    return profiles or None


def file_identity(info):
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns


def owned_taste_cloud(path, *, allow_legacy=False):
    """Return a revalidated owned regular generated file, never a link."""
    try:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1):
            return None
        html = read_report_html(path)
        if not taste_cloud_info(html):
            return None
        marked = html.startswith("<!doctype html>\n" + TASTE_CLOUD_MARKER + "\n")
        if not marked and not (allow_legacy and html.startswith("<!doctype html>\n<html lang=\"en\">")):
            return None
        if file_identity(info) != file_identity(path.lstat()):
            return None
        return info
    except (OSError, ValueError):
        return None


def publish_taste_cloud(output, html):
    """Keep one current managed cloud per output directory; retire only verified exports."""
    retired = 0
    directory = output.parent
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            if output.exists() or output.is_symlink():
                original = owned_taste_cloud(output, allow_legacy=True)
                if original is None:
                    raise DownloadError("Cannot replace unrelated taste cloud output; choose another HTML filename.")
                temporary = None
                try:
                    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as stream:
                        temporary = Path(stream.name)
                        stream.write(html)
                    if file_identity(original) != file_identity(output.lstat()):
                        raise DownloadError("Taste cloud changed while publishing; rerun the command.")
                    os.replace(temporary, output)
                finally:
                    if temporary is not None:
                        temporary.unlink(missing_ok=True)
            else:
                publish_report(output, html)
            # Publish first. A failed cleanup cannot destroy the last current cloud.
            for path in sorted(directory.iterdir()):
                if path == output or path.suffix.lower() not in (".html", ".htm") or path.name == "index.html":
                    continue
                legacy = bool(re.fullmatch(r"taste-cloud-[0-9]{8}T[0-9]{6}Z\.html", path.name))
                original = owned_taste_cloud(path, allow_legacy=legacy)
                if original is None:
                    continue
                try:
                    if file_identity(original) == file_identity(path.lstat()):
                        path.unlink()
                        retired += 1
                except OSError:
                    status_print("warning", f"Warning: could not retire old taste cloud: {progress_text(path)}")
        finally:
            os.close(fd)
    except (OSError, ValueError):
        raise DownloadError("Cannot publish managed taste cloud; check output directory.") from None
    return retired


def overview_report(path):
    """Read only known aggregate fields, including legacy generated reports."""
    try:
        html = read_report_html(path, calendar_prefix=True)
    except (OSError, ValueError):
        return None
    profiles = taste_cloud_info(html)
    if profiles is not None:
        try:
            info = path.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_nlink != 1):
                return None
        except OSError:
            return None
        managed = html.startswith("<!doctype html>\n" + TASTE_CLOUD_MARKER + "\n")
        # Only read the explicitly marked plain-text aggregate paragraph from
        # managed exports, never copy arbitrary markup or the tag lists.
        prose = re.search(r'<p id="taste-prose-v1">([^<]{1,12000})</p>', html) if managed else None
        return {"filename": path.name, "kind": "taste-cloud", "profiles": profiles,
                "managed": managed, "prose": progress_text(unescape(prose.group(1)), 2400) if prose else "",
                "modified": info.st_mtime_ns}
    title = re.search(r"<title>([0-9]{4}(?:-(?:W[0-9]{2}|[0-9]{2}))?) · Listening report</title>", html)
    header = re.search(
        r'<div class="eyebrow">YTMusic Assistant · ([^<]+)</div><h1>Your (weekly|monthly|yearly) in music</h1>\s*'
        r'<p>([0-9]{4}-[0-9]{2}-[0-9]{2}) — ([0-9]{4}-[0-9]{2}-[0-9]{2}) · ([^<]+)</p>', html)
    hero = re.search(r'<div class="hero">([0-9,]+)</div>', html)
    if not (title and header and hero):
        return None
    source, kind, start, end, zone = header.groups()
    source, zone = unescape(source), unescape(zone)
    if source not in REPORT_SOURCES:
        return None
    try:
        start_date, end_date = date.fromisoformat(start), date.fromisoformat(end)
        if end_date < start_date:
            return None
        label = title.group(1)
        if kind == "weekly":
            year, week, _ = start_date.isocalendar()
            expected = f"{year:04d}-W{week:02d}"
        elif kind == "monthly":
            expected = start_date.strftime("%Y-%m")
        else:
            expected = str(start_date.year)
        if label != expected:
            return None
        plays = int(hero.group(1).replace(",", ""))
    except ValueError:
        return None
    partial = " · Partial current period;" in zone
    zone = zone.split(" · Partial current period;", 1)[0]
    tiles = dict(re.findall(r'<div class="tile"><span>([^<]+)</span><strong>([^<]+)</strong>', html))
    def metric(name):
        value = tiles.get(name, "")
        return int(value.replace(",", "")) if re.fullmatch(r"[0-9,]+", value) and value.strip(",") else None
    try:
        metrics = {name: metric(name) for name in ("Artists", "Albums", "Tracks", "Active days")}
    except ValueError:
        return None
    duration = tiles.get("Listening time", "")
    overlap = tiles.get("Artist overlap", "")
    return {"filename": path.name, "source": source, "kind": kind, "label": label,
            "start": start, "end": end, "zone": zone, "plays": plays,
            "partial": partial, "sample": source == "ListenBrainz live sample",
            "duration": duration if source == "Limusic" and re.fullmatch(r"[0-9,]+\.[0-9] h", duration) else "n/a",
            "overlap": unescape(overlap) if re.fullmatch(r"(?:[0-9.]+|&lt;0\.1)%", overlap) else "n/a",
            **metrics}


def render_overview(rows):
    def safe(value):
        return escape(progress_text(value, 220), quote=True)

    def number(value):
        return f"{value:,}" if isinstance(value, int) else "n/a"

    sections = []
    for kind in ("yearly", "monthly", "weekly"):
        items = [row for row in rows if row["kind"] == kind]
        if not items:
            continue
        items.sort(key=lambda row: (row["label"], row["source"], row["filename"]), reverse=True)
        body = []
        last = None
        for row in items:
            label = row["label"]
            if label != last:
                body.append(f'<tr class="period"><th colspan="10" scope="rowgroup">{safe(label)}</th></tr>')
                last = label
            # Quote a single local filename, never reuse links from the source HTML.
            href = "./" + quote(row["filename"], safe="")
            flags = ", ".join(filter(None, ("Partial period" if row["partial"] else "",
                                           "Bounded sample" if row["sample"] else ""))) or "Coverage unverified"
            body.append(f'<tr class="report-row"><th scope="row"><a href="{escape(href, quote=True)}">{safe(row["source"])}</a>'
                        f'<small>{safe(row["filename"])}</small></th>'
                        f'<td>{safe(row["zone"])}<small>{safe(flags)}</small></td>'
                        f'<td class="num">{number(row["plays"])}</td>'
                        + "".join(f'<td class="num">{number(row[name])}</td>'
                                  for name in ("Artists", "Albums", "Tracks", "Active days"))
                        + f'<td class="num">{safe(row["duration"])}</td>'
                        f'<td class="num">{safe(row["overlap"])}</td>'
                        f'<td><a href="{escape(href, quote=True)}" target="_blank" rel="noopener">Open ↗</a></td></tr>')
        sections.append(f'<section><h2 id="{kind}-heading">{kind.title()} reports · {len(items)}</h2>'
                        f'<div class="scroll" role="region" aria-labelledby="{kind}-heading" tabindex="0"><table>'
                        '<thead><tr><th scope="col">Report / source</th><th scope="col">Timezone / coverage</th>'
                        '<th scope="col" class="num">Plays</th><th scope="col" class="num">Artists</th>'
                        '<th scope="col" class="num">Albums</th><th scope="col" class="num">Tracks</th>'
                        '<th scope="col" class="num">Active days</th><th scope="col" class="num">Recorded time</th>'
                        '<th scope="col" class="num">Artist overlap*</th><th scope="col">Open</th></tr></thead><tbody>'
                        + "".join(body) + "</tbody></table></div></section>")
    clouds = sorted((row for row in rows if row["kind"] == "taste-cloud"),
                    key=lambda row: row["filename"], reverse=True)
    cloud_section = ""
    if clouds:
        links = []
        for row in clouds:
            href = "./" + quote(row["filename"], safe="")
            links.append(f'<li><a href="{escape(href, quote=True)}">Open taste tag cloud</a> '
                         f'<span>· {number(row["profiles"])} cached profiles</span>'
                         f'<small>{safe(row["filename"])}</small></li>')
        prose = next((row.get("prose") for row in clouds if row.get("prose")), "")
        narrative = (f'<h3>Musical taste in words</h3><p>{escape(prose)}</p>' if prose else
                     '<p>Regenerate the taste tag cloud to include a written taste summary.</p>')
        cloud_section = (f'<section><h2 id="taste-cloud-heading">Music taste tag cloud</h2>'
                         + narrative +
                         '<p>Saved genre, artist, song and album clouds, separate from calendar statistics.</p>'
                         '<ul class="cloud-links" aria-labelledby="taste-cloud-heading">' + "".join(links) + "</ul></section>")
    calendar_count = len(rows) - len(clouds)
    content = cloud_section + ("".join(sections) or "<p>No exported listening reports found in this directory.</p>")
    return f"""<!doctype html>
{OVERVIEW_MARKER}
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Listening reports overview</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#111719;color:#edf4f1;font:15px/1.5 system-ui,sans-serif}}
main{{max-width:1450px;margin:auto;padding:32px 24px 60px}}header{{border-top:5px solid #63d8b8;padding:22px 0}}
h1{{font-size:clamp(28px,5vw,54px);line-height:1.1;margin:8px 0}}h2{{font-size:20px;margin:0 0 16px}}
small,p{{color:#a5b7b2}}small{{display:block;font-size:12px;overflow-wrap:anywhere}}a{{color:#74e0bd}}
section{{background:#1c2528;border:1px solid #334346;border-radius:12px;padding:20px;margin:16px 0}}
.cloud-links{{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px}}.cloud-links li{{border:1px solid #405052;border-radius:8px;padding:12px 14px;overflow-wrap:anywhere}}.cloud-links a{{font-weight:700}}
.scroll{{overflow:auto;max-height:70vh;max-height:70dvh;border:1px solid #485b5d;border-radius:8px;scrollbar-color:#607b76 #182124}}
.scroll:focus-visible{{outline:2px solid #74e0bd;outline-offset:3px}}
table{{border-collapse:separate;border-spacing:0;width:100%;min-width:1020px}}
th,td{{padding:12px 14px;border-bottom:1px solid #405052;border-right:1px solid #405052;text-align:left;vertical-align:top}}
th:last-child,td:last-child{{border-right:0}}
thead th{{position:sticky;top:0;z-index:2;background:#34494a;color:#edf4f1;font-size:13px;font-weight:700;vertical-align:middle;border-bottom:2px solid #74e0bd}}
.num{{text-align:right;font-variant-numeric:tabular-nums}}
td.num{{white-space:nowrap;vertical-align:middle}}
.report-row>*{{background:#202b2e}}.report-row>*:nth-child(even){{background:#263437}}
.report-row>:nth-child(3){{font-weight:700;color:#edf4f1}}
.report-row:hover>*{{background:#314548}}
.report-row>th{{min-width:190px;max-width:270px}}.report-row>td:nth-child(2){{min-width:145px}}
.period th{{background:#29393b;color:#92e0c8;font-size:16px;border-top:2px solid #607b76}}
tbody th{{font-weight:600}}footer{{color:#a5b7b2;font-size:13px}}
@media(max-width:600px){{main{{padding:20px 10px 36px}}section{{padding:12px}}th,td{{padding:10px 12px}}}}
@media print{{.scroll{{overflow:visible;max-height:none;border:0}}table{{min-width:0}}thead{{display:table-header-group}}thead th{{position:static}}th,td{{padding:5px;font-size:9pt}}}}
</style></head><body><main><header><small>YTMusic Assistant · Private local index</small>
<h1>Listening reports</h1><p>{calendar_count:,} exported reports · newest periods first{f" · Music taste tag cloud" if clouds else ""}</p>
<p>Compare reports within the same calendar period and timezone, or open them in separate tabs.
Sources count different events and may overlap; never add their totals. Missing or partial history is not proof of no listening.</p></header>
{content}<footer>* Artist overlap is the report's comparison with its own preceding period, not cross-service overlap.
Listening time is recorded playback duration from Limusic only. Values are snapshots from existing HTML files, not refreshed history.
This index contains no external resources.</footer></main></body></html>"""


def scan_report_directory(directory, output):
    rows = []
    paths = sorted(directory.iterdir()) if directory.is_dir() else []
    with Progress("Indexing listening reports and taste clouds") as progress:
        for path in paths:
            if path == output or path.suffix.lower() not in (".html", ".htm"):
                continue
            progress.note(path.name)
            row = overview_report(path)
            if row is not None:
                rows.append(row)
            progress.advance()
    # Show the current managed cloud, or the newest legacy export before migration.
    clouds = [row for row in rows if row["kind"] == "taste-cloud"]
    calendar_rows = [row for row in rows if row["kind"] != "taste-cloud"]
    if clouds:
        calendar_rows.append(max(clouds, key=lambda row: (
            row["managed"], row["modified"], row["filename"] == TASTE_CLOUD_FILENAME, row["filename"])))
    return calendar_rows


def export_overview(directory, *, preview=False, record=True):
    """Regenerate only our managed index; never modify individual reports."""
    directory = Path(directory)
    output = directory / "index.html"
    if directory.exists() and not directory.is_dir():
        raise DownloadError("Stats overview requires a report directory.")
    try:
        if preview:
            rows = scan_report_directory(directory, output)
        else:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            # Serialize index publication within the directory without a persistent lock file.
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                # Scan under the lock so concurrent report exports cannot publish a stale index.
                rows = scan_report_directory(directory, output)
                html = render_overview(rows)
                if output.exists() or output.is_symlink():
                    if output.is_symlink() or not output.is_file():
                        raise DownloadError("Cannot replace unrelated index.html; choose another report directory.")
                    original = output.stat()
                    if (original.st_uid != os.getuid() or original.st_nlink != 1
                            or not read_report_html(output).startswith("<!doctype html>\n" + OVERVIEW_MARKER + "\n")):
                        raise DownloadError("Cannot replace unrelated index.html; choose another report directory.")
                    temporary = None
                    try:
                        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as stream:
                            temporary = Path(stream.name)
                            stream.write(html)
                        latest = output.lstat()
                        if (latest.st_dev, latest.st_ino, latest.st_mtime_ns, latest.st_ctime_ns) != (
                                original.st_dev, original.st_ino, original.st_mtime_ns, original.st_ctime_ns):
                            raise DownloadError("Stats overview changed while rebuilding; rerun the command.")
                        os.replace(temporary, output)
                    finally:
                        if temporary is not None:
                            temporary.unlink(missing_ok=True)
                else:
                    publish_report(output, html)
            finally:
                os.close(fd)
    except (OSError, ValueError):
        raise DownloadError("Cannot read or publish the stats overview in this directory.") from None
    cloud_count = sum(row["kind"] == "taste-cloud" for row in rows)
    report_count = len(rows) - cloud_count
    result = {"path": str(output), "reports": report_count, "taste_clouds": cloud_count, "preview": preview}
    status_print("info" if preview else "success", f"{'Preview: would index' if preview else 'Saved overview of'} {report_count:,} reports "
          f"and {cloud_count:,} taste tag clouds: {progress_text(output)}")
    if record:
        record_json_result("stats_overview", result)
    return result


def refresh_overview(directory):
    try:
        return export_overview(directory, record=False)["path"]
    except DownloadError as error:
        status_print("warning", f"Warning: report saved, but overview not updated: {error}")
        return None
