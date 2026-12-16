"""Regression checks for explicit, provider-scoped disliked-song cleanup."""
from collections import Counter
from types import SimpleNamespace

import pytest

from ytmusic_download import (
    disliked_cleanup_source, orphan_local_identity, orphan_reasons, norm,
    operation_resume_command, operation_resume_recipe, cleanup_youtube_evidence, DownloadError,
)


@pytest.mark.parametrize(("command", "source"), [
    ("Remove disliked songs", "both"),
    ("remove disliked songs from Limusic or ListenBrainz", "both"),
    ("Delete disliked tracks from LIMUSIC", "limusic"),
    ("Quarantine disliked songs from ListenBrainz", "listenbrainz"),
    ("Remove disliked songs from YouTube Music", "youtube"),
    ("Remove disliked songs without YouTube Music", "both-no-youtube"),
    ("Remove disliked songs from Limusic without YouTube Music", "limusic-no-youtube"),
    ("Remove disliked songs from ListenBrainz without YouTube Music", "listenbrainz-no-youtube"),
    ("Remove orphan files", None),
    ("Remove liked songs", None),
    ("Remove disliked songs from Last.fm", None),
])
def test_disliked_request(command, source):
    assert disliked_cleanup_source(command) == source


@pytest.mark.parametrize("source", ["both", "limusic", "listenbrainz", "youtube",
                                    "both-no-youtube", "limusic-no-youtube", "listenbrainz-no-youtube"])
def test_disliked_recipe_preserves_scope(source, tmp_path):
    db = tmp_path / "limusic.db"
    auth = tmp_path / "browser.json"
    recipe = operation_resume_recipe(
        f"disliked-{source}", SimpleNamespace(limusic_db=db), orphan_auth=str(auth))
    assert recipe["options"] == {"limusic_db": str(db), "orphan_auth": str(auth)}
    assert disliked_cleanup_source(operation_resume_command(recipe)) == source


def test_disliked_only_requires_explicit_feedback(tmp_path):
    tags = {"title": "Track", "artist": "Artist", "album": ""}
    path = tmp_path / "Track.webm"
    key = orphan_local_identity(tags)
    counts = Counter({key: 1})
    args = (tmp_path, path, tags, counts, set(), set(), {}, {}, set())
    assert orphan_reasons(*args) == ("no-album-or-playlist",)
    assert orphan_reasons(*args, dislike_source="both") == ()


def test_disliked_provider_scope_and_positives(tmp_path):
    tags = {"title": "Track", "artist": "Artist", "album": "Release"}
    path = tmp_path / "Artist" / "Release" / "Track.webm"
    key = orphan_local_identity(tags)
    counts = Counter({key: 1})
    feedback = {key: {norm("Release")}}

    def reasons(source, lb=None, lm=None, yt=None, *, protected_paths=(),
                protected_keys=(), liked=(), local_counts=None):
        return orphan_reasons(tmp_path, path, tags,
                              counts if local_counts is None else local_counts,
                              set(protected_paths), set(protected_keys),
                              lb or {}, lm or {}, set(liked), yt,
                              dislike_source=source)

    assert reasons("both", feedback, feedback, feedback) == (
        "listenbrainz-dislike", "limusic-cached-dislike")
    assert reasons("limusic", feedback) == ()
    assert reasons("limusic", lm=feedback) == ("limusic-cached-dislike",)
    assert reasons("listenbrainz", lm=feedback) == ()
    assert reasons("listenbrainz", feedback) == ("listenbrainz-dislike",)
    assert reasons("youtube", feedback, feedback, feedback) == ("youtube-music-dislike",)
    assert reasons("both", feedback, feedback, liked=[key]) == ()
    assert reasons("both", feedback, feedback, protected_paths=[path]) == ()
    assert reasons("both", feedback, feedback, protected_keys=[key]) == ()
    assert reasons("both", feedback, feedback, local_counts=Counter({key: 2})) == ()
    assert reasons("both", {key: {norm("Different release")}}) == ()
    assert reasons("both", {key: {norm("Release"), norm("Different release")}}) == ()


def test_disliked_missing_album_tag_does_not_ignore_directory(tmp_path):
    tags = {"title": "Track", "artist": "Artist", "album": ""}
    key = orphan_local_identity(tags)
    path = tmp_path / "Artist" / "Different edition" / "Track.webm"
    assert orphan_reasons(
        tmp_path, path, tags, Counter({key: 1}), set(), set(),
        {key: {norm("Release")}}, {}, set(), dislike_source="both") == ()


def test_youtube_feedback_failure_requires_explicit_opt_out(monkeypatch, tmp_path):
    import ytmusic_download as download

    calls = []

    def fail(config, auth):
        calls.append((config, auth))
        raise DownloadError("YouTube Music history: Catalogue request failed (YTMusicServerError).")

    monkeypatch.setattr(download, "orphan_youtube_feedback", fail)
    with pytest.raises(DownloadError, match="without YouTube Music"):
        cleanup_youtube_evidence(tmp_path, None, "both")
    assert len(calls) == 1
    assert cleanup_youtube_evidence(tmp_path, None, "both", skip_youtube=True) == (
        {}, set(), set(), False)
    assert len(calls) == 1
    with pytest.raises(DownloadError, match="YouTube Music history"):
        cleanup_youtube_evidence(tmp_path, None, "youtube")
    assert len(calls) == 2


def test_conflicting_youtube_scope_is_rejected():
    with pytest.raises(DownloadError, match="require YouTube Music"):
        disliked_cleanup_source("Remove disliked songs from YouTube Music without YouTube Music")
