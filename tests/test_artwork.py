"""Artwork maintenance tests; all remote services are mocked."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant

MBID = "12345678-1234-1234-1234-123456789abc"
OTHER = "22345678-1234-1234-1234-123456789abc"
JPEG = b"\xff\xd8\xffsynthetic"
PAYLOAD = (JPEG, "image/jpeg", {"provider": "Cover Art Archive", "mbid": MBID,
                                "source": "https://coverartarchive.org/release/" + MBID + "/front-500"})


def test_lastfm_identity_ignores_images():
    resolver = Mock(lastfm_key="synthetic")
    resolver.lastfm_request.return_value = {"album": {"name": "Album", "artist": "Artist",
        "mbid": MBID, "image": [{"#text": "https://last.fm/image.jpg"}]}}
    assert dl.lastfm_artwork_identity(resolver, "album", "Album", "Artist") == MBID
    resolver.lastfm_request.assert_called_once_with("album", "Album", "Artist", info=True)
    assert not dl.lastfm_artwork_identity(resolver, "album", "Wrong", "Artist")


def test_archive_uses_exact_id_and_fallback(monkeypatch):
    png = b"\x89PNG\r\n\x1a\nsynthetic"
    fetch = Mock(side_effect=[(None, ""), (png, "image/png")])
    monkeypatch.setattr(dl, "artwork_fetch", fetch)
    result = dl.archive_cover(MBID)
    assert result[:2] == (png, "image/png")
    assert result[2]["scope"] == "release-group"
    assert fetch.call_args_list[0].args[0] == f"https://coverartarchive.org/release/{MBID}/front-500"
    assert not dl.archive_cover("../invalid")


def test_commons_identity_and_attribution(monkeypatch):
    meta = {"LicenseShortName": {"value": "CC BY-SA 4.0"}, "Artist": {"value": "Example photographer"}}
    responses = [{"results": {"bindings": [{"item": {"value": "http://www.wikidata.org/entity/Q123"},
                   "image": {"value": "http://commons.wikimedia.org/wiki/Special:FilePath/Photo.jpg"}}]}},
                 {"query": {"pages": [{"imageinfo": [{"mime": "image/jpeg", "size": 20,
                    "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Photo.jpg", "extmetadata": meta}]}]}}]
    monkeypatch.setattr(dl, "artwork_json", Mock(side_effect=responses))
    monkeypatch.setattr(dl, "artwork_fetch", Mock(return_value=(JPEG, "image/jpeg")))
    data = dl.commons_artist_photo(MBID)
    assert data[2]["license"] == "CC BY-SA 4.0"
    assert data[2]["creator"] == "Example photographer"


def test_ambiguous_commons_identity_skips(monkeypatch):
    monkeypatch.setattr(dl, "artwork_json", Mock(return_value={"results": {"bindings": [
        {"item": {"value": "one"}}, {"item": {"value": "two"}}]}}))
    fetch = Mock()
    monkeypatch.setattr(dl, "artwork_fetch", fetch)
    assert dl.commons_artist_photo(MBID) is None
    fetch.assert_not_called()


def test_cache_persistent_bytes_and_entity_separation(tmp_path):
    directory = tmp_path / "artwork-cache"
    dl.cache_artwork(directory, "album", MBID, PAYLOAD)
    assert dl.read_cached_artwork(directory, "album", MBID) == PAYLOAD
    assert dl.read_cached_artwork(directory, "album", OTHER) is None
    assert dl.read_cached_artwork(directory, "artist", MBID) is None
    assert not dl.artwork_cache_path(directory, "album", MBID).stat().st_mode & 0o077
    record = dl.artwork_cache_path(directory, "album", MBID)
    data = json.loads(record.read_text())
    data["sha256"] = "0" * 64
    record.write_text(json.dumps(data))
    assert dl.read_cached_artwork(directory, "album", MBID) is None


def test_preserve_existing_cover(tmp_path, monkeypatch):
    folder = tmp_path / "Artist" / "Album"
    folder.mkdir(parents=True)
    existing = folder / "folder.png"
    existing.write_bytes(b"existing")
    decode = Mock()
    monkeypatch.setattr(dl.subprocess, "run", decode)
    assert not dl.publish_artwork(tmp_path, folder, "album", PAYLOAD, "ffmpeg")
    assert existing.read_bytes() == b"existing"
    decode.assert_not_called()


def test_invalid_image_never_published(tmp_path, monkeypatch):
    folder = tmp_path / "Artist" / "Album"
    folder.mkdir(parents=True)
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=1)))
    with pytest.raises(dl.DownloadError, match="decoded"):
        dl.publish_artwork(tmp_path, folder, "album", PAYLOAD, "ffmpeg")
    assert list(folder.iterdir()) == []


def test_group_targets_once_per_album_and_artist(tmp_path):
    folder = tmp_path / "Artist" / "Album"
    folder.mkdir(parents=True)
    for name in ("One.webm", "Two.webm", "Three.webm"):
        (folder / name).write_bytes(b"audio")
    cache = Mock()
    cache.tags.return_value = {"artist": "Artist", "album": "Album", "musicbrainz_albumid": MBID}
    targets = dl.artwork_targets(tmp_path, cache, "ffprobe")
    assert targets == [(folder, "album", "Album", "Artist", MBID),
                       (folder.parent, "artist", "Artist", "Artist", "")]


def test_repeated_runs_reuse_artwork_bytes(tmp_path, monkeypatch):
    root, config = tmp_path / "Music", tmp_path / "config"
    folder = root / "Artist" / "Album"
    folder.mkdir(parents=True)
    track = folder / "Song.webm"
    track.write_bytes(b"audio")
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "artwork_targets", lambda *args: [(folder, "album", "Album", "Artist", MBID)])
    fetch = Mock(return_value=PAYLOAD)
    monkeypatch.setattr(dl, "archive_cover", fetch)
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0)))
    resolver = Mock(lastfm_key=None)
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=resolver))
    args = SimpleNamespace(dry_run=False, yes=True)
    dl.download_library_artwork(args, root=root, config=config)
    assert (folder / "cover.jpg").read_bytes() == JPEG
    assert json.loads((folder / "cover.source.json").read_text()) == PAYLOAD[2]
    dl.download_library_artwork(args, root=root, config=config)
    fetch.assert_called_once_with(MBID)
    (folder / "cover.jpg").unlink()
    (folder / "cover.source.json").unlink()
    dl.download_library_artwork(args, root=root, config=config)
    fetch.assert_called_once_with(MBID)
    assert (folder / "cover.jpg").read_bytes() == JPEG
    assert track.read_bytes() == b"audio"


@pytest.mark.parametrize("preview", [True, False])
def test_preview_and_cancel_no_cache_or_provider(tmp_path, monkeypatch, preview):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "artwork_targets", lambda *args: [(root, "album", "Album", "Artist", MBID)])
    resolver = Mock(side_effect=AssertionError("no provider"))
    monkeypatch.setattr(dl, "MusicGenreResolver", resolver)
    dl.download_library_artwork(SimpleNamespace(dry_run=preview, yes=False), lambda _: "n", root=root, config=config)
    resolver.assert_not_called()
    assert not (config / "artwork-cache").exists()


def test_artwork_cli_without_auth(assistant, tmp_path, monkeypatch):
    handler = Mock()
    monkeypatch.setattr(assistant, "_download_library_artwork", handler)
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--download-artwork", "--dry-run",
                                    "--auth", str(tmp_path / "missing.json")])
    assert assistant.main() == 0
    handler.assert_called_once()


def test_timeout_retries_without_blocking_next_target(monkeypatch):
    from urllib.error import URLError
    opener = Mock()
    response = Mock()
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    response.geturl.return_value = "https://upload.wikimedia.org/image.jpg"
    response.headers.get_content_type.return_value = "image/jpeg"
    response.read.return_value = JPEG
    opener.open.side_effect = [TimeoutError(), URLError("temporary"), response]
    monkeypatch.setattr("urllib.request.build_opener", Mock(return_value=opener))
    monkeypatch.setattr(dl.time, "sleep", Mock())
    monkeypatch.setattr(dl, "_artwork_retry_after", {})
    with pytest.raises(dl.ArtworkTransient):
        dl.artwork_fetch("https://upload.wikimedia.org/image.jpg", {"upload.wikimedia.org"}, 100, accept="image/jpeg")
    assert dl.artwork_fetch("https://upload.wikimedia.org/image.jpg", {"upload.wikimedia.org"}, 100, accept="image/jpeg") == (JPEG, "image/jpeg")
    assert opener.open.call_count == 3


def test_rate_limit_defers_only_affected_host(monkeypatch):
    from urllib.error import HTTPError
    from email.message import Message
    headers = Message()
    headers["Retry-After"] = "120"
    opener = Mock()
    opener.open.side_effect = HTTPError("https://query.wikidata.org/sparql", 429, "limited", headers, None)
    monkeypatch.setattr("urllib.request.build_opener", Mock(return_value=opener))
    monkeypatch.setattr(dl, "_artwork_retry_after", {})
    with pytest.raises(dl.ArtworkDeferred):
        dl.artwork_fetch("https://query.wikidata.org/sparql", {"query.wikidata.org"}, 100, accept="application/json")
    with pytest.raises(dl.ArtworkDeferred):
        dl.artwork_fetch("https://query.wikidata.org/sparql", {"query.wikidata.org"}, 100, accept="application/json")
    assert opener.open.call_count == 1
    assert "coverartarchive.org" not in dl._artwork_retry_after


def test_archive_smaller_image_fallback(monkeypatch):
    fetch = Mock(side_effect=[dl.ArtworkTransient("timeout"), (None, ""), (JPEG, "image/jpeg")])
    monkeypatch.setattr(dl, "artwork_fetch", fetch)
    result = dl.archive_cover(MBID)
    assert result[0] == JPEG
    assert result[2]["source"].endswith("front-250")


def test_wikidata_action_api_fallback_validates_claim(monkeypatch):
    claim = lambda value: {"rank": "normal", "mainsnak": {"datavalue": {"value": value}}}
    responses = [dl.ArtworkTransient("timeout"), {"query": {"search": [{"title": "Q123"}]}},
                 {"entities": {"Q123": {"claims": {"P434": [claim(MBID)], "P18": [claim("Photo.jpg")]}}}}]
    monkeypatch.setattr(dl, "artwork_json", Mock(side_effect=responses))
    assert dl.wikidata_artist_files(MBID) == ("https://www.wikidata.org/entity/Q123", ["Photo.jpg"])


def test_multiple_photos_try_next_licensed_candidate(monkeypatch):
    monkeypatch.setattr(dl, "wikidata_artist_files", Mock(return_value=("item", ["One.jpg", "Two.jpg"])))
    fetch = Mock(side_effect=[None, (JPEG, "image/jpeg", {"provider": "Wikimedia Commons"})])
    monkeypatch.setattr(dl, "commons_file_photo", fetch)
    assert dl.commons_artist_photo(MBID)[0] == JPEG
    assert fetch.call_count == 2


def test_large_original_uses_smaller_commons_thumbnail(monkeypatch):
    meta = {"LicenseShortName": {"value": "CC BY-SA 4.0"}, "Artist": {"value": "Example"}}
    monkeypatch.setattr(dl, "artwork_json", Mock(return_value={"query": {"pages": [{"imageinfo": [{
        "mime": "image/jpeg", "size": dl.ARTWORK_LIMIT + 1, "url": "https://upload.wikimedia.org/large.jpg",
        "thumbmime": "image/jpeg", "thumburl": "https://upload.wikimedia.org/small.jpg", "extmetadata": meta}]}]}}))
    fetch = Mock(return_value=(JPEG, "image/jpeg"))
    monkeypatch.setattr(dl, "artwork_fetch", fetch)
    payload = dl.commons_file_photo(MBID, "item", "Photo.jpg")
    assert payload[2]["modifications"] == "Provider-generated thumbnail."
    assert fetch.call_args.args[0].endswith("small.jpg")


def test_one_failed_album_does_not_skip_next(tmp_path, monkeypatch, capsys):
    root, config = tmp_path / "Music", tmp_path / "config"
    first, second = root / "Artist" / "One", root / "Artist" / "Two"
    first.mkdir(parents=True)
    second.mkdir()
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "artwork_targets", lambda *args: [
        (first, "album", "One", "Artist", OTHER), (second, "album", "Two", "Artist", MBID)])
    def response(ident):
        if ident == OTHER:
            raise dl.ArtworkTransient("timeout")
        return PAYLOAD
    fetch = Mock(side_effect=response)
    monkeypatch.setattr(dl, "archive_cover", fetch)
    monkeypatch.setattr(dl, "audiodb_artwork", Mock(return_value=None))
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0)))
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=Mock(lastfm_key=None)))
    with pytest.raises(dl.DownloadError, match="incomplete"):
        dl.download_library_artwork(SimpleNamespace(dry_run=False, yes=True), root=root, config=config)
    assert fetch.call_count == 2
    assert (second / "cover.jpg").read_bytes() == JPEG
    assert "1 saved" in capsys.readouterr().out


def test_repeated_outages_open_only_short_host_circuit(monkeypatch):
    opener = Mock()
    opener.open.side_effect = TimeoutError()
    monkeypatch.setattr("urllib.request.build_opener", Mock(return_value=opener))
    monkeypatch.setattr(dl.time, "sleep", Mock())
    monkeypatch.setattr(dl, "_artwork_retry_after", {})
    monkeypatch.setattr(dl, "_artwork_recovery_after", {})
    monkeypatch.setattr(dl, "_artwork_error_streak", {})
    for _ in range(3):
        with pytest.raises(dl.ArtworkTransient):
            dl.artwork_fetch("https://upload.wikimedia.org/image.jpg", {"upload.wikimedia.org"}, 100, accept="image/jpeg")
    with pytest.raises(dl.ArtworkDeferred):
        dl.artwork_fetch("https://upload.wikimedia.org/image.jpg", {"upload.wikimedia.org"}, 100, accept="image/jpeg")
    assert opener.open.call_count == 6
    assert "coverartarchive.org" not in dl._artwork_recovery_after


def test_deferred_targets_retried_after_other_targets(tmp_path, monkeypatch, capsys):
    root, config = tmp_path / "Music", tmp_path / "config"
    first, second = root / "Artist" / "One", root / "Artist" / "Two"
    first.mkdir(parents=True)
    second.mkdir()
    second_payload = (JPEG, "image/jpeg", {"provider": "Cover Art Archive", "mbid": OTHER})
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "artwork_targets", lambda *args: [
        (first, "album", "One", "Artist", MBID), (second, "album", "Two", "Artist", OTHER)])
    seen = set()
    def response(ident):
        if ident == MBID and ident not in seen:
            seen.add(ident)
            raise dl.ArtworkDeferred("cooldown")
        return PAYLOAD if ident == MBID else second_payload
    fetch = Mock(side_effect=response)
    monkeypatch.setattr(dl, "archive_cover", fetch)
    monkeypatch.setattr(dl, "audiodb_artwork", Mock(return_value=None))
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0)))
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=Mock(lastfm_key=None)))
    dl.download_library_artwork(SimpleNamespace(dry_run=False, yes=True), root=root, config=config)
    called = [call.args[0] for call in fetch.call_args_list]
    assert set(called[:2]) == {MBID, OTHER} and called[2:] == [MBID]
    assert (first / "cover.jpg").exists()
    assert (second / "cover.jpg").exists()
    assert "2 saved" in capsys.readouterr().out


@pytest.mark.parametrize("host", ["archive.org", "ia600502.us.archive.org", "dn710208.ca.archive.org",
                                 "dn123456.archive.org", "s3.us.archive.org"])
def test_archive_storage_hosts(host):
    assert dl.artwork_url_allowed("https://" + host + "/items/cover.jpg",
                                  {"coverartarchive.org", "archive.org"})


@pytest.mark.parametrize("url", ["http://archive.org/cover.jpg", "https://archive.org.example/cover.jpg",
                                "https://notarchive.org/cover.jpg", "https://127.0.0.1/cover.jpg",
                                "https://user@archive.org/cover.jpg", "https://archive.org:444/cover.jpg",
                                "https://archive.org/cover.jpg#fragment"])
def test_archive_rejects_unrelated_or_unsafe_urls(url):
    assert not dl.artwork_url_allowed(url, {"coverartarchive.org", "archive.org"})


def test_archive_hosts_are_not_allowed_for_other_providers():
    assert not dl.artwork_url_allowed("https://dn710208.ca.archive.org/cover.jpg",
                                      {"upload.wikimedia.org"})


def test_archive_accepts_canadian_redirect(monkeypatch):
    from email.message import Message
    from urllib.request import Request
    target = "https://dn710208.ca.archive.org/0/items/mbid-example/cover.jpg"
    response = Mock()
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    response.geturl.return_value = target
    response.headers.get_content_type.return_value = "image/jpeg"
    response.read.return_value = JPEG

    def build(handler):
        redirected = handler.redirect_request(Request("https://coverartarchive.org/release/example/front-500"),
                                              None, 307, "Redirect", Message(), target)
        assert redirected.full_url == target
        return Mock(open=Mock(return_value=response))

    monkeypatch.setattr("urllib.request.build_opener", build)
    monkeypatch.setattr(dl, "_artwork_retry_after", {})
    monkeypatch.setattr(dl, "_artwork_recovery_after", {})
    assert dl.artwork_fetch("https://coverartarchive.org/release/example/front-500",
                            {"coverartarchive.org", "archive.org"}, 100,
                            accept="image/jpeg", redirects=True) == (JPEG, "image/jpeg")


def test_artwork_fetches_in_parallel_and_coalesces_same_id(tmp_path, monkeypatch):
    import threading
    root, config = tmp_path / "Music", tmp_path / "config"
    folders = [root / "Artist" / name for name in ("One", "Two", "Three")]
    for folder in folders:
        folder.mkdir(parents=True)
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "artwork_targets", lambda *args: [
        (folders[0], "album", "One", "Artist", MBID),
        (folders[1], "album", "Two", "Artist", OTHER),
        (folders[2], "album", "Three", "Artist", MBID),
    ])
    barrier = threading.Barrier(2)
    def response(ident):
        barrier.wait(timeout=5)
        return (JPEG, "image/jpeg", {"provider": "Cover Art Archive", "mbid": ident})
    fetch = Mock(side_effect=response)
    monkeypatch.setattr(dl, "archive_cover", fetch)
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0)))
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=Mock(lastfm_key=None)))
    dl.download_library_artwork(SimpleNamespace(dry_run=False, yes=True), root=root, config=config)
    assert fetch.call_count == 2
    assert all((folder / "cover.jpg").read_bytes() == JPEG for folder in folders)


def test_artwork_host_cooldown_blocks_new_attempts(monkeypatch):
    monkeypatch.setattr(dl, "_artwork_retry_after", {"coverartarchive.org": dl.time.monotonic() + 60})
    monkeypatch.setattr(dl, "_artwork_recovery_after", {})
    opener = Mock()
    monkeypatch.setattr("urllib.request.build_opener", opener)
    with pytest.raises(dl.ArtworkDeferred):
        dl.artwork_fetch("https://coverartarchive.org/release/example/front-500",
                         {"coverartarchive.org"}, 100, accept="image/jpeg", redirects=True)
    opener.assert_not_called()


def audiodb_album():
    return {"idAlbum": "123", "strAlbum": "Album", "strArtist": "Artist",
            "strMusicBrainzID": MBID,
            "strAlbumThumb": "https://www.theaudiodb.com/images/cover.jpg"}


def test_audiodb_identity_and_image_validation(monkeypatch, tmp_path):
    row = audiodb_album()
    lookup = Mock(return_value={"album": [row]})
    monkeypatch.setattr(dl, "artwork_json", lookup)
    fetch = Mock(return_value=(JPEG, "image/jpeg"))
    monkeypatch.setattr(dl, "artwork_fetch", fetch)
    assert dl.audiodb_entity("album", title="ALBUM", artist="artist") == row
    assert dl.audiodb_entity("album", title="Different edition", artist="artist") is None
    assert dl.audiodb_entity("album", mbid=OTHER) is None
    result = dl.audiodb_artwork("album", MBID)
    assert result[2]["provider"] == "TheAudioDB"
    assert result[2]["identity_type"] == "release-group"
    assert "album-mb.php?i=" + MBID in lookup.call_args.args[0]
    dl.cache_artwork(tmp_path / "cache", "album", MBID, result)
    assert dl.read_cached_artwork(tmp_path / "cache", "album", MBID) == result
    row["strAlbumThumb"] = "https://last.fm/image.jpg"
    fetch.reset_mock()
    assert dl.audiodb_artwork("album", MBID, row) is None
    fetch.assert_not_called()


def test_audiodb_rejects_ambiguous_names(monkeypatch):
    row = audiodb_album()
    monkeypatch.setattr(dl, "artwork_json", Mock(return_value={"album": [
        row, dict(row, strMusicBrainzID=OTHER, idAlbum="124")]}))
    assert dl.audiodb_entity("album", title="Album", artist="Artist") is None


@pytest.mark.parametrize("scope,primary", [("album", "archive_cover"), ("artist", "commons_artist_photo")])
def test_alternative_before_deferring(scope, primary, monkeypatch):
    unavailable = Mock(side_effect=dl.ArtworkDeferred("cooldown"))
    monkeypatch.setattr(dl, primary, unavailable)
    alternative = Mock(return_value=PAYLOAD)
    monkeypatch.setattr(dl, "audiodb_artwork", alternative)
    assert dl.fetch_artwork_with_fallback(scope, MBID) == PAYLOAD
    unavailable.assert_called_once_with(MBID)
    alternative.assert_called_once_with(scope, MBID, None)
    unavailable.reset_mock()
    assert dl.fetch_artwork_with_fallback(scope, MBID, alternate_first=True) == PAYLOAD
    unavailable.assert_not_called()
    alternative.return_value = None
    with pytest.raises(dl.ArtworkDeferred, match="cooldown"):
        dl.fetch_artwork_with_fallback(scope, MBID)


def test_missing_identity_uses_independent_album_search(tmp_path, monkeypatch):
    root, config = tmp_path / "Music", tmp_path / "config"
    folder = root / "Artist" / "Album"
    folder.mkdir(parents=True)
    config.mkdir()
    (config / "musicbrainz-contact").touch()
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "artwork_targets", lambda *args: [(folder, "album", "Album", "Artist", "")])
    resolver = Mock(lastfm_key=None, offline=True)
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=resolver))
    row = audiodb_album()
    search = Mock(return_value=row)
    monkeypatch.setattr(dl, "audiodb_entity", search)
    alternative = Mock(return_value=PAYLOAD)
    monkeypatch.setattr(dl, "audiodb_artwork", alternative)
    primary = Mock(side_effect=AssertionError("unnecessary archive request"))
    monkeypatch.setattr(dl, "archive_cover", primary)
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0)))
    dl.download_library_artwork(SimpleNamespace(dry_run=False, yes=True), root=root, config=config)
    search.assert_called_once_with("album", title="Album", artist="Artist")
    alternative.assert_called_once_with("album", MBID, row)
    resolver.search_entity.assert_not_called()
    primary.assert_not_called()
    assert (folder / "cover.jpg").exists()


def test_audiodb_native_album_cache_and_identity(monkeypatch, tmp_path):
    row = audiodb_album()
    row.pop("strMusicBrainzID")
    monkeypatch.setattr(dl, "artwork_json", Mock(return_value={"album": [row]}))
    fetch = Mock(return_value=(JPEG, "image/jpeg"))
    monkeypatch.setattr(dl, "artwork_fetch", fetch)
    assert dl.audiodb_entity("album", title="Album", artist="Artist") == row
    assert dl.audiodb_entity("album", mbid=MBID) is None
    ident = dl.audiodb_album_identity(row["idAlbum"])
    assert ident == "audiodb-123"
    result = dl.audiodb_artwork("album", ident, row)
    assert result[2]["mbid"] == ""
    assert result[2]["identity_type"] == "audiodb-album"
    dl.cache_artwork(tmp_path / "cache", "album", ident, result)
    assert dl.read_cached_artwork(tmp_path / "cache", "album", ident) == result
    assert dl.read_cached_artwork(tmp_path / "cache", "album", MBID) is None
    with pytest.raises(dl.DownloadError):
        dl.artwork_cache_path(tmp_path, "artist", ident)
    with pytest.raises(dl.DownloadError):
        dl.artwork_cache_path(tmp_path, "album", "audiodb-../unsafe")
    assert dl.audiodb_artwork("album", "audiodb-124", row) is None


def test_audiodb_missing_id_does_not_hide_ambiguity(monkeypatch):
    row = audiodb_album()
    competing = dict(row, strMusicBrainzID="", idAlbum="")
    monkeypatch.setattr(dl, "artwork_json", Mock(return_value={"album": [row, competing]}))
    assert dl.audiodb_entity("album", title="Album", artist="Artist") is None


def test_native_album_never_queries_mbid_image_provider(tmp_path, monkeypatch, capsys):
    root, config = tmp_path / "Music", tmp_path / "config"
    folder = root / "Artist" / "Album"
    folder.mkdir(parents=True)
    config.mkdir()
    (config / "musicbrainz-contact").touch()
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "artwork_targets", lambda *args: [(folder, "album", "Album", "Artist", "")])
    resolver = Mock(lastfm_key="synthetic", lastfm_outcome="response received")
    resolver.lastfm_request.return_value = {"album": {"name": "Album", "artist": "Artist", "mbid": ""}}
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=resolver))
    row = audiodb_album()
    row.pop("strMusicBrainzID")
    monkeypatch.setattr(dl, "artwork_json", Mock(return_value={"album": [row]}))
    monkeypatch.setattr(dl, "artwork_fetch", Mock(return_value=(JPEG, "image/jpeg")))
    primary = Mock(side_effect=AssertionError("not a MusicBrainz ID"))
    monkeypatch.setattr(dl, "archive_cover", primary)
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0)))
    structured = Mock()
    monkeypatch.setattr(dl, "record_json_result", structured)
    dl.download_library_artwork(SimpleNamespace(dry_run=False, yes=True), root=root, config=config)
    resolver.search_entity.assert_not_called()
    primary.assert_not_called()
    assert (folder / "cover.jpg").read_bytes() == JPEG
    assert json.loads((folder / "cover.source.json").read_text())["provider_id"] == "123"
    kind, result = structured.call_args.args
    assert kind == "artwork_summary"
    assert result["saved"] == 1
    assert result["provider_outcomes"]["Last.fm"]["identity"] == {"no match or ID": 1}
    assert result["provider_outcomes"]["TheAudioDB"]["identity"] == {"native ID": 1}
    assert result["provider_outcomes"]["TheAudioDB"]["image"] == {"received": 1}
    assert result["saved_by_provider"] == {"TheAudioDB": 1}
    assert "Last.fm identity: 1 no match or ID" in capsys.readouterr().out


def test_native_without_image_continues_identity_lookup(tmp_path, monkeypatch):
    root, config = tmp_path / "Music", tmp_path / "config"
    folder = root / "Artist" / "Album"
    folder.mkdir(parents=True)
    config.mkdir()
    (config / "musicbrainz-contact").touch()
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "artwork_targets", lambda *args: [(folder, "album", "Album", "Artist", "")])
    resolver = Mock(lastfm_key=None, offline=False)
    resolver.search_entity.return_value = MBID
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=resolver))
    row = dict(audiodb_album(), strMusicBrainzID="", strAlbumThumb="")
    monkeypatch.setattr(dl, "artwork_json", Mock(return_value={"album": [row]}))
    primary = Mock(return_value=PAYLOAD)
    monkeypatch.setattr(dl, "archive_cover", primary)
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0)))
    dl.download_library_artwork(SimpleNamespace(dry_run=False, yes=True), root=root, config=config)
    resolver.search_entity.assert_called_once_with("release-group", "Album", ["Artist"])
    primary.assert_called_once_with(MBID)


def test_provider_outcome_counts_include_alternative(monkeypatch):
    stats = dl.ArtworkProviderStats()
    monkeypatch.setattr(dl, "archive_cover", Mock(side_effect=dl.ArtworkDeferred("cooldown")))
    monkeypatch.setattr(dl, "audiodb_artwork", Mock(return_value=PAYLOAD))
    assert dl.fetch_artwork_with_fallback("album", MBID, stats=stats) == PAYLOAD
    assert stats.snapshot() == {"Cover Art Archive": {"image": {"deferred": 1}},
                                "TheAudioDB": {"image": {"received": 1}}}


def test_artist_display_fallback_does_not_block_real_cover(tmp_path, monkeypatch):
    folder = tmp_path / "Artist" / "Album"
    folder.mkdir(parents=True)
    (folder.parent / "artist.jpg").write_bytes(JPEG)
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0)))
    payload = dl.local_artist_payload(tmp_path, folder.parent)
    assert payload[:2] == (JPEG, "image/jpeg")
    assert dl.publish_artist_fallback(tmp_path, folder, payload, "ffmpeg")
    assert (folder / "folder.jpg").read_bytes() == JPEG
    assert dl.managed_artist_fallback(folder) == folder / "folder.jpg"
    assert not dl.artwork_present(folder, "album")
    assert dl.artwork_present(folder, "fallback")
    assert not dl.publish_artist_fallback(tmp_path, folder, payload, "ffmpeg")
    assert dl.status_artwork({folder}, "album", tmp_path)["present"] == 0
    assert dl.status_artwork({folder}, "fallback", tmp_path)["present"] == 1
    assert dl.status_artwork({folder}, "visual", tmp_path)["present"] == 1
    assert dl.publish_artwork(tmp_path, folder, "album", PAYLOAD, "ffmpeg")
    assert (folder / "cover.jpg").read_bytes() == JPEG
    assert dl.status_artwork({folder}, "album", tmp_path)["present"] == 1
    assert dl.status_artwork({folder}, "fallback", tmp_path)["present"] == 0
    assert dl.status_artwork({folder}, "visual", tmp_path)["present"] == 1


def test_modified_fallback_is_preserved_as_user_artwork(tmp_path, monkeypatch):
    folder = tmp_path / "Artist" / "Album"
    folder.mkdir(parents=True)
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0)))
    assert dl.publish_artist_fallback(tmp_path, folder, PAYLOAD, "ffmpeg")
    (folder / "folder.jpg").write_bytes(b"edited")
    assert dl.managed_artist_fallback(folder) is None
    assert dl.artwork_present(folder, "album")
    assert not dl.publish_artwork(tmp_path, folder, "album", PAYLOAD, "ffmpeg")
    assert (folder / "folder.jpg").read_bytes() == b"edited"


def test_local_artist_photo_preserves_provenance_and_rejects_symlink(tmp_path):
    folder = tmp_path / "Artist"
    folder.mkdir()
    external = tmp_path / "external.jpg"
    external.write_bytes(JPEG)
    (folder / "artist.jpg").symlink_to(external)
    assert dl.local_artist_payload(tmp_path, folder) is None
    (folder / "artist.jpg").unlink()
    (folder / "artist.jpg").write_bytes(JPEG)
    (folder / "artist.source.json").write_text(json.dumps({"provider": "Wikimedia Commons", "license": "CC BY 4.0", "creator": "Example"}))
    assert dl.local_artist_payload(tmp_path, folder)[2]["creator"] == "Example"


def test_album_fallback_after_provider_search(tmp_path, monkeypatch, capsys):
    root, config = tmp_path / "Music", tmp_path / "config"
    folder = root / "Artist" / "Album"
    folder.mkdir(parents=True)
    (folder.parent / "artist.jpg").write_bytes(JPEG)
    def targets(root, cache, ffprobe, evidence):
        evidence[folder.parent] = ["Album"]
        return [(folder, "album", "Album", "Artist", MBID)]
    monkeypatch.setattr(dl, "artwork_targets", targets)
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "archive_cover", Mock(return_value=None))
    monkeypatch.setattr(dl, "audiodb_artwork", Mock(return_value=None))
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock(return_value=Mock(lastfm_key=None)))
    monkeypatch.setattr(dl.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0)))
    args = SimpleNamespace(dry_run=False, yes=True)
    dl.download_library_artwork(args, root=root, config=config)
    assert (folder / "folder.jpg").read_bytes() == JPEG
    assert "Album display fallbacks: 1 saved" in capsys.readouterr().out
    dl.download_library_artwork(args, root=root, config=config)
    assert "Album display fallbacks: 0 saved; 1 existing" in capsys.readouterr().out


def wikidata_test_claim(value):
    return {"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"value": value}}}


def test_wikidata_artist_requires_linked_album_and_matching_name(monkeypatch, tmp_path):
    album = {"id": "Q100", "labels": {"en": {"value": "Album"}},
             "claims": {"P175": [wikidata_test_claim({"id": "Q200"})]}}
    artist = {"id": "Q200", "labels": {"en": {"value": "Artist"}},
              "claims": {"P18": [wikidata_test_claim("Photo.jpg")]}}
    responses = [{"search": [{"id": "Q100"}]}, {"entities": {"Q100": album}}, {"entities": {"Q200": artist}}]
    monkeypatch.setattr(dl, "artwork_json", Mock(side_effect=responses))
    assert dl.wikidata_artist_from_albums("Artist", ["Album"]) == ("Q200", ["Photo.jpg"])
    monkeypatch.setattr(dl, "artwork_json", Mock(side_effect=responses))
    assert dl.wikidata_artist_from_albums("Other Artist", ["Album"]) == ("", [])
    payload = (JPEG, "image/jpeg", {"provider": "Wikimedia Commons", "scope": "artist",
               "mbid": "", "wikidata": "https://www.wikidata.org/entity/Q200", "license": "CC BY 4.0"})
    monkeypatch.setattr(dl, "commons_file_photo", Mock(return_value=payload))
    assert dl.commons_artist_photo("wikidata-Q200", ["Photo.jpg"]) == payload
    dl.cache_artwork(tmp_path / "cache", "artist", "wikidata-Q200", payload)
    assert dl.read_cached_artwork(tmp_path / "cache", "artist", "wikidata-Q200") == payload
    assert dl.read_cached_artwork(tmp_path / "cache", "artist", MBID) is None


def test_wikidata_rejects_multiple_corroborated_artists(monkeypatch):
    album = {"id": "Q100", "labels": {"en": {"value": "Album"}},
             "claims": {"P175": [wikidata_test_claim({"id": "Q200"}), wikidata_test_claim({"id": "Q300"})]}}
    artist = {"id": "Q200", "labels": {"en": {"value": "Artist"}},
              "claims": {"P18": [wikidata_test_claim("Photo.jpg")]}}
    other = {"id": "Q300", "labels": {"en": {"value": "Artist"}}, "claims": {}}
    monkeypatch.setattr(dl, "artwork_json", Mock(side_effect=[
        {"search": [{"id": "Q100"}]}, {"entities": {"Q100": album}},
        {"entities": {"Q200": artist, "Q300": other}}]))
    assert dl.wikidata_artist_from_albums("Artist", ["Album"]) == ("", [])
