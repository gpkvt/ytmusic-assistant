"""Genre vocabulary, cache and genre-only refresh regression tests."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant


@pytest.fixture
def resolver(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    model = Mock()
    model.genre_model_identity = "synthetic-model"
    result = dl.MusicGenreResolver(model)
    result.entity_genre = Mock(return_value="")
    yield result
    result.close()


def test_vocabulary_rejects_invented_genres():
    assert dl.normalized_genres(["Trip Hop", "Imaginary Moon Rock", "Trip-Hop", "Shoegaze"]) == "Trip-Hop; Shoegaze"
    assert dl.normalized_genres(["New Style"], ["New Style"]) == "New Style"


def test_album_classification_uses_artist_evidence_and_context(resolver):
    resolver.entity_genre.side_effect = lambda entity, *args: "Rock; Alternative Rock" if entity == "artist" else ""
    resolver.model.ask.return_value = {"genres": ["Electronic", "Ambient", "invented"]}
    tags = {"album": "Synthetic Album", "album_artist": "Artist", "date": "2000"}
    result = resolver.resolve({}, tags, {"tracks": ["One", "Two"]})
    assert result == ("Electronic; Ambient", "local-ai-assisted")
    data = resolver.model.ask.call_args.args[1]
    assert data["tracks"] == ["One", "Two"]
    assert data["release_year"] == "2000"
    assert "Rock" in data["artist_genre_evidence"]
    assert resolver.resolve({}, tags) == result
    resolver.model.ask.assert_called_once()


def test_catalogue_album_genre_takes_priority(resolver):
    resolver.entity_genre.return_value = "Jazz"
    assert resolver.resolve({}, {"album": "Album", "artist": "Artist"}) == ("Jazz", "musicbrainz-album")
    resolver.model.ask.assert_not_called()


def test_manual_correction_precedes_catalogue(resolver):
    resolver.corrections = [{"artist": "Artist", "album": "Album", "genres": ["Shoegaze"]}]
    assert resolver.resolve({}, {"album": "Album", "artist": "Artist", "genre": "Pop"}) == ("Shoegaze", "manual")
    resolver.entity_genre.assert_not_called()


def test_abstention_uses_artist_fallback(resolver):
    resolver.entity_genre.side_effect = lambda entity, *args: "Rock" if entity == "artist" else ""
    resolver.model.ask.return_value = {"genres": ["made up"]}
    assert resolver.resolve({}, {"album": "Album", "artist": "Artist"}) == ("Rock", "musicbrainz-artist-fallback")


def test_cache_respects_classifier_and_model_identity(resolver):
    resolver.remember("key", "Rock", "local-ai", {})
    assert resolver.cached("key") == ("Rock", "local-ai")
    resolver.model.genre_model_identity = "another-model"
    assert resolver.cached("key") is None


def test_preview_does_not_create_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    result = dl.MusicGenreResolver(Mock(), preview=True)
    result.remember("key", "Rock", "local-ai", {})
    result.close()
    assert not (tmp_path / "ytmusic-assistant").exists()


def fake_probe():
    return {"format": {"tags": {"artist": "Artist", "album": "Album", "title": "Track", "genre": "Old", "comment": "Keep me"}},
            "streams": [{"codec_type": "audio", "codec_name": "opus"}]}


def test_genre_signature_detects_non_genre_changes():
    original = fake_probe()
    updated = fake_probe()
    updated["format"]["tags"]["genre"] = "Rock"
    assert dl.genre_preservation_signature(original) == dl.genre_preservation_signature(updated)
    updated["format"]["tags"]["comment"] = "Different"
    assert dl.genre_preservation_signature(original) != dl.genre_preservation_signature(updated)


def test_refresh_dry_run_and_unknown_preserve_files(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    root.mkdir()
    track = root / "Track.webm"
    track.write_bytes(b"synthetic audio")
    m3u = root / "Keep.m3u"
    m3u.write_text("./Track.webm\n")
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "genre_probe", Mock(return_value=fake_probe()))
    resolver = Mock()
    resolver.resolve.return_value = ("Rock", "manual")
    resolver.resolve_many.side_effect = lambda entries, **kwargs: (
        (token, resolver.resolve(row, tags, context)) for token, row, tags, context in entries)
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=resolver))
    writer = Mock()
    monkeypatch.setattr(dl, "replace_genre_only", writer)
    dl.refresh_library_genres(Mock(), SimpleNamespace(dry_run=True, yes=True), root=root)
    writer.assert_not_called()
    resolver.resolve.return_value = ("", "unknown")
    dl.refresh_library_genres(Mock(), SimpleNamespace(dry_run=False, yes=True), root=root)
    writer.assert_not_called()
    assert track.read_bytes() == b"synthetic audio"
    assert m3u.read_text() == "./Track.webm\n"


def test_failed_verification_preserves_original(tmp_path, monkeypatch):
    track = tmp_path / "Track.webm"
    track.write_bytes(b"original")
    changed = fake_probe()
    changed["format"]["tags"]["genre"] = "Rock"
    changed["format"]["tags"]["comment"] = "lost"
    monkeypatch.setattr(dl, "genre_probe", Mock(return_value=changed))
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0)))
    with pytest.raises(dl.DownloadError, match="Non-genre metadata"):
        dl.replace_genre_only(track, "Rock", fake_probe(), "ffmpeg", "ffprobe")
    assert track.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [track]


def test_refresh_cli_without_auth(assistant, monkeypatch, tmp_path):
    handler = Mock()
    monkeypatch.setattr(assistant, "_refresh_library_genres", handler)
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--refresh-genres", "--dry-run",
                                    "--auth", str(tmp_path / "missing.json")])
    assert assistant.main() == 0
    handler.assert_called_once()


def genre_entries(albums):
    return [(index, {}, {"artist": "Artist", "album": album, "date": "2000"},
             {"tracks": [f"Track {index}"]}) for index, album in enumerate(albums)]


def test_four_distinct_releases_one_query_with_pending_duplicates(resolver):
    resolver.model.ask.return_value = {"results": [
        {"id": 4, "genres": ["Jazz"]}, {"id": 2, "genres": ["Ambient"]},
        {"id": 1, "genres": ["Rock"]}, {"id": 3, "genres": ["Shoegaze"]},
    ]}
    result = dict(resolver.resolve_many(genre_entries(["One", "One", "Two", "Three", "Four", "Two"])))
    assert result == {0: ("Rock", "local-ai"), 1: ("Rock", "local-ai"),
                      2: ("Ambient", "local-ai"), 3: ("Shoegaze", "local-ai"),
                      4: ("Jazz", "local-ai"), 5: ("Ambient", "local-ai")}
    resolver.model.ask.assert_called_once()
    data = resolver.model.ask.call_args.args[1]
    assert [row["title"] for row in data["releases"]] == ["One", "Two", "Three", "Four"]
    assert data["releases"][0]["tracks"] == ["Track 0"]


def test_partial_batch_retries_only_missing_or_duplicate_ids(resolver):
    resolver.model.ask.side_effect = [
        {"results": [{"id": 1, "genres": ["Rock"]}, {"id": 2, "genres": []},
                     {"id": 3, "genres": ["Pop"]}, {"id": 3, "genres": ["Jazz"]}]},
        {"genres": ["Ambient"]}, {"genres": ["Folk"]},
    ]
    result = dict(resolver.resolve_many(genre_entries(["One", "Two", "Three", "Four"])))
    assert result == {0: ("Rock", "local-ai"), 1: ("", "unknown"),
                      2: ("Ambient", "local-ai"), 3: ("Folk", "local-ai")}
    assert resolver.model.ask.call_count == 3


def test_batch_catalogue_hits_and_final_partial_batch(resolver):
    resolver.entity_genre.side_effect = lambda entity, title, artists: "Jazz" if title == "Catalogue" else ""
    resolver.model.ask.return_value = {"results": [{"id": 1, "genres": ["Rock"]}, {"id": 2, "genres": ["Pop"]}]}
    result = dict(resolver.resolve_many(genre_entries(["One", "Catalogue", "Two"])))
    assert result == {0: ("Rock", "local-ai"), 1: ("Jazz", "musicbrainz-album"), 2: ("Pop", "local-ai")}
    resolver.model.ask.assert_called_once()


def test_batch_evidence_is_isolated(resolver):
    resolver.model.ask.return_value = {"results": [{"id": 1, "genres": ["Synthetic Genre"]},
                                                  {"id": 2, "genres": ["Synthetic Genre"]}]}
    assert resolver.classify_batch([({"artist": "A", "title": "One"}, ["Synthetic Genre"]),
                                    ({"artist": "B", "title": "Two"}, [])]) == ["Synthetic Genre", ""]


def test_refresh_batches_four_albums_without_writes_in_preview(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    root.mkdir()
    for index in range(5):
        (root / f"{index}.webm").write_bytes(b"synthetic audio")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    def probe(path, _):
        result = fake_probe()
        result["format"]["tags"]["album"] = f"Album {min(int(path.stem), 3)}"
        return result
    monkeypatch.setattr(dl, "genre_probe", probe)
    monkeypatch.setattr(dl.MusicGenreResolver, "entity_genre", lambda *args: "")
    writer = Mock()
    monkeypatch.setattr(dl, "replace_genre_only", writer)
    model = Mock()
    model.ask.return_value = {"results": [{"id": index, "genres": ["Rock"]} for index in range(1, 5)]}
    dl.refresh_library_genres(model, SimpleNamespace(dry_run=True, yes=True), root=root)
    model.ask.assert_called_once()
    assert len(model.ask.call_args.args[1]["releases"]) == 4
    writer.assert_not_called()
    assert not (tmp_path / "config" / "ytmusic-assistant" / "genres.sqlite3").exists()


@pytest.mark.parametrize("size", [1, 6, 8, 12, 16, 24, 32, 64, 128])
def test_configurable_batch_size(resolver, size):
    def ask(_instruction, data, *, temperature=0.1):
        assert temperature == 0.0
        if "releases" not in data:
            return {"genres": ["Rock"]}
        return {"results": [{"id": row["id"], "genres": ["Rock"]} for row in data["releases"]]}
    resolver.model.ask.side_effect = ask
    entries = genre_entries([str(i) for i in range(size + 1)])
    assert len(dict(resolver.resolve_many(entries, batch_size=size))) == size + 1
    calls = [call.args[1] for call in resolver.model.ask.call_args_list]
    assert sum(len(data.get("releases", [data])) for data in calls) == size + 1
    assert len(calls[-1].get("releases", [calls[-1]])) == 1
    assert all(len(data.get("releases", [data])) <= size for data in calls)
    if size <= 12:
        assert len(calls) == 2
        if size > 1:
            assert len(calls[0]["releases"]) == size


def test_genre_benchmark_cli_without_auth(assistant, monkeypatch, tmp_path):
    handler = Mock()
    monkeypatch.setattr(assistant, "_benchmark_genres", handler)
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--benchmark-genres",
                                    "--auth", str(tmp_path / "missing.json")])
    assert assistant.main() == 0
    handler.assert_called_once()


def test_benchmark_compares_equal_samples_without_writes(tmp_path, monkeypatch, capsys):
    root = tmp_path / "Music"
    root.mkdir()
    for i in range(128):
        (root / f"{i:03}.webm").write_bytes(b"synthetic audio")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    def probe(path, _):
        result = fake_probe()
        result["format"]["tags"]["album"] = path.stem
        return result
    monkeypatch.setattr(dl, "genre_probe", probe)
    monkeypatch.setattr(dl.MusicGenreResolver, "entity_genre", Mock(side_effect=AssertionError("no network")))
    model = Mock()
    def ask(_instruction, data, *, temperature=0.1):
        assert temperature == 0.0
        return ({"results": [{"id": row["id"], "genres": ["Rock"]} for row in data["releases"]]}
                if "releases" in data else {"genres": ["Rock"]})
    model.ask.side_effect = ask
    # Record the outer requested chunks without bypassing real classification
    # or the prompt guard's recursive splitting.
    sizes = []
    depth = 0
    original = dl.MusicGenreResolver.classify_batch
    def classify(self, jobs, *, stats=None):
        nonlocal depth
        if depth == 0:
            sizes.append(len(jobs))
        depth += 1
        try:
            return original(self, jobs, stats=stats)
        finally:
            depth -= 1
    monkeypatch.setattr(dl.MusicGenreResolver, "classify_batch", classify)
    dl.benchmark_genres(model, SimpleNamespace(), root=root)
    assert sizes == [4] * 32 + [8] * 16 + [16] * 8 + [32] * 4 + [64] * 2 + [128] + [4] * 32
    # One warmup plus the full sample for six candidate sizes and a repeated baseline.
    calls = [len(call.args[1].get("releases", [call.args[1]])) for call in model.ask.call_args_list]
    assert sum(calls) == 1 + 128 * 7
    output = capsys.readouterr().out
    assert "Recommended batch size" in output
    assert "Exact vs 4: identical normalized genre strings" in output
    assert "Max/request" in output
    assert "Set vs 4" in output and "Primary vs 4" in output and "Catalogue" in output
    rows = [line.split() for line in output.splitlines()
            if line.strip() and (line.split()[0].isdigit() or line.split()[0] == "4-repeat")]
    assert [row[0] for row in rows] == ["4", "8", "16", "32", "64", "128", "4-repeat"]
    assert rows[-1][4:7] == ["128/128"] * 3
    offset = 1  # Exclude warmup.
    for row in rows:
        number_of_calls = int(row[-2])
        assert int(row[-1]) == max(calls[offset:offset + number_of_calls])
        offset += number_of_calls
    assert offset == len(calls)
    assert not (tmp_path / "config" / "ytmusic-assistant" / "genres.sqlite3").exists()

def test_benchmark_speed_not_exact_agreement():
    # Synthetic timing regression: faster batches may classify more albums
    # without agreeing exactly with a slower, unverified baseline.
    results = [(4, 48.0, 21, 24, 0, 0, 6),
               (6, 28.0, 24, 5, 0, 0, 4),
               (8, 27.0, 24, 7, 0, 0, 3),
               (12, 23.0, 24, 12, 0, 0, 2)]
    assert dl.select_genre_batch(results)[0] == 12


def test_benchmark_rejects_reduced_coverage_and_extra_retries():
    results = [(4, 48.0, 21, 24, 0, 0, 6),
               (8, 10.0, 20, 20, 0, 0, 3),
               (16, 9.0, 24, 10, 1, 0, 3),
               (32, 20.0, 24, 1, 0, 1, 2)]
    assert dl.select_genre_batch(results)[0] == 32


def test_benchmark_no_nonempty_results():
    assert dl.select_genre_batch([(4, 1.0, 0, 24, 0, 0, 6),
                                  (32, 0.5, 0, 24, 0, 0, 1)]) is None


def test_large_batch_guard_splits_and_preserves_order(resolver):
    jobs = [({"title": str(i), "artist": "Artist", "tracks": ["x" * 1000] * 4}, []) for i in range(128)]
    def ask(_instruction, data, *, temperature=0.1):
        assert temperature == 0.0
        if "releases" not in data:
            return {"genres": ["Rock" if int(data["title"]) % 2 == 0 else "Jazz"]}
        return {"results": [{"id": row["id"], "genres": ["Rock" if int(row["title"]) % 2 == 0 else "Jazz"]}
                            for row in data["releases"]]}
    resolver.model.ask.side_effect = ask
    stats = {"fallbacks": 0, "splits": 0}
    assert resolver.classify_batch(jobs, stats=stats) == ["Rock", "Jazz"] * 64
    assert stats["splits"] > 0
    assert stats["fallbacks"] == 0


def test_benchmark_diagnostics_do_not_affect_selection():
    rows = [(4, 60.0, 40, 48, 0, 0, 12, 4),
            (32, 25.0, 48, 11, 0, 1, 3, 16),
            (128, 24.0, 48, 8, 0, 3, 4, 32)]
    assert dl.select_genre_batch(rows)[0] == 128


@pytest.mark.parametrize("size", [0, 129])
def test_genre_batch_size_bounds(resolver, size):
    with pytest.raises(dl.DownloadError, match="between 1 and 128"):
        list(resolver.resolve_many(genre_entries(["One"]), batch_size=size))
    resolver.model.ask.assert_not_called()


def test_genre_agreement_distinguishes_order_primary_and_catalogue():
    current = ["Rock; Alternative Rock", "Jazz; Blues", "", "Pop", "Rock"]
    baseline = ["Alternative Rock; Rock", "Jazz", "", "Electronic", ""]
    refs = ["Alternative Rock", "Blues", "Folk", "Electronic", ""]
    assert dl.genre_benchmark_agreement(current, baseline, refs) == (1, 2, 2, 2)


def test_benchmark_catalogue_references_only_album_sources(resolver):
    facts = {"artist": "Artist", "album": "Album", "release_year": "2000"}
    local_key = json.dumps(["album-genre-v3", "album", ["artist"], "2000"], ensure_ascii=False)
    lastfm_key = json.dumps(["lastfm-tags", "album", "album", "artist"], ensure_ascii=False)
    resolver.remember(local_key, "Rock", "local-ai", {})
    assert dl.benchmark_catalogue_genre(resolver, facts) == ""
    resolver.remember(local_key, "Jazz", "musicbrainz-album")
    assert dl.benchmark_catalogue_genre(resolver, facts) == "Jazz"
    resolver.remember(lastfm_key, "Blues", "lastfm-album")
    assert dl.benchmark_catalogue_genre(resolver, facts) == "Blues"
    with resolver.db:
        resolver.db.execute("UPDATE genres SET checked=0 WHERE key=?", (lastfm_key,))
    assert dl.benchmark_catalogue_genre(resolver, facts) == "Jazz"
    assert dl.benchmark_catalogue_genre(resolver, dict(facts, artist="Various Artists")) == ""
    assert dl.benchmark_catalogue_genre(resolver, dict(facts, artist="Artist; Other")) == ""
    resolver.model.ask.assert_not_called()


def test_genre_temperature_zero_for_single_and_batch(resolver):
    resolver.model.ask.return_value = {"genres": ["Rock"]}
    assert resolver.classify({"title": "One"}) == "Rock"
    assert resolver.model.ask.call_args.kwargs == {"temperature": 0.0}
    resolver.model.ask.return_value = {"results": [{"id": 1, "genres": ["Rock"]},
                                                  {"id": 2, "genres": ["Jazz"]}]}
    assert resolver.classify_batch([({"title": "One"}, []), ({"title": "Two"}, [])]) == ["Rock", "Jazz"]
    assert resolver.model.ask.call_args.kwargs == {"temperature": 0.0}


def test_model_temperature_default_and_genre_override(assistant, monkeypatch):
    model = assistant.Model(SimpleNamespace(backend="cli", model="synthetic.gguf", timeout=1))
    monkeypatch.setattr(model, "prepare", lambda: None)
    run = Mock(return_value=SimpleNamespace(returncode=0, stdout='{"genres":["Rock"]}'))
    monkeypatch.setattr(assistant.subprocess, "run", run)
    assert model.ask("ordinary request", {}) == {"genres": ["Rock"]}
    command = run.call_args.args[0]
    assert command[command.index("--temp") + 1] == "0.1"
    assert model.ask("genre request", {}, temperature=0.0) == {"genres": ["Rock"]}
    command = run.call_args.args[0]
    assert command[command.index("--temp") + 1] == "0.0"


@pytest.mark.parametrize("preview", [False, True])
def test_refresh_hardlinks_are_nonfatal_skips(tmp_path, monkeypatch, capsys, preview):
    root = tmp_path / "Music"
    root.mkdir()
    original = root / "One.webm"
    linked = root / "Two.webm"
    original.write_bytes(b"synthetic audio")
    linked.hardlink_to(original)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "genre_probe", Mock(return_value=fake_probe()))
    resolver = Mock()
    resolver.resolve_many.side_effect = lambda entries, **kwargs: (
        (token, resolver.resolve(row, tags, context)) for token, row, tags, context in entries)
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=resolver))
    writer = Mock()
    monkeypatch.setattr(dl, "replace_genre_only", writer)
    before = original.stat()
    dl.refresh_library_genres(Mock(), SimpleNamespace(dry_run=preview, yes=True), root=root)
    output = capsys.readouterr().out
    assert "2 skipped_hardlinks" in output
    assert "0 failed" in output
    resolver.resolve.assert_not_called()
    writer.assert_not_called()
    assert original.read_bytes() == linked.read_bytes() == b"synthetic audio"
    assert original.stat().st_ino == linked.stat().st_ino == before.st_ino
    assert original.stat().st_nlink == 2


def test_genre_writer_refuses_new_hardlink(tmp_path, monkeypatch):
    original = tmp_path / "One.webm"
    linked = tmp_path / "Two.webm"
    original.write_bytes(b"synthetic audio")
    linked.hardlink_to(original)
    remux = Mock()
    monkeypatch.setattr(dl.subprocess, "run", remux)
    with pytest.raises(dl.GenreHardlinkSkipped):
        dl.replace_genre_only(original, "Rock", fake_probe(), "ffmpeg", "ffprobe")
    remux.assert_not_called()


def test_refresh_link_appearing_after_classification_is_nonfatal(tmp_path, monkeypatch, capsys):
    root = tmp_path / "Music"
    root.mkdir()
    track = root / "One.webm"
    track.write_bytes(b"synthetic audio")
    outside = tmp_path / "Two.webm"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "genre_probe", Mock(return_value=fake_probe()))
    resolver = Mock()
    def results(entries, **kwargs):
        for token, row, tags, context in entries:
            outside.hardlink_to(track)
            yield token, ("Rock", "manual")
    resolver.resolve_many.side_effect = results
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=resolver))
    writer = Mock()
    monkeypatch.setattr(dl, "replace_genre_only", writer)
    dl.refresh_library_genres(Mock(), SimpleNamespace(dry_run=False, yes=True), root=root)
    assert "1 skipped_hardlinks | 0 failed" in capsys.readouterr().out
    writer.assert_not_called()
    assert track.stat().st_ino == outside.stat().st_ino


def test_refresh_real_failure_is_still_fatal(tmp_path, monkeypatch, capsys):
    root = tmp_path / "Music"
    root.mkdir()
    track = root / "One.webm"
    track.write_bytes(b"synthetic audio")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "genre_probe", Mock(return_value=fake_probe()))
    resolver = Mock()
    resolver.resolve_many.side_effect = lambda entries, **kwargs: (
        (token, ("Rock", "manual")) for token, row, tags, context in entries)
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=resolver))
    monkeypatch.setattr(dl, "replace_genre_only", Mock(side_effect=dl.DownloadError("Media stream hashes differ.")))
    with pytest.raises(dl.DownloadError, match="Genre refresh incomplete"):
        dl.refresh_library_genres(Mock(), SimpleNamespace(dry_run=False, yes=True), root=root)
    output = capsys.readouterr().out
    assert "0 skipped_hardlinks | 1 failed" in output
    assert "Media stream hashes differ." in output
