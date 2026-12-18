"""Offline playlist cover generation and publication regression tests."""
import json
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from test_playlist_verification import assistant


def test_playlist_cover_commands(assistant):
    assert assistant.playlist_cover_request("Generate playlist covers") == ("all", None)
    assert assistant.playlist_cover_request('Generate playlist cover "My Mix"') == ("single", "My Mix")
    assert assistant.playlist_cover_request("Create playlist Mix") is None


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg unavailable")
@pytest.mark.parametrize("number", [1, 2, 3, 4])
def test_cover_collage(assistant, tmp_path, monkeypatch, number):
    root = tmp_path / "Music"
    playlists = root / "Playlists"
    playlists.mkdir(parents=True)
    path = playlists / "Mix.m3u8"
    path.write_text("#EXTM3U\n#YTMUSIC-ASSISTANT-COLLECTION:playlist\n")
    from ytmusic_download import operation_resume_stamp
    import hashlib
    sources = []
    for index, color in enumerate(("red", "green", "blue", "yellow")[:number]):
        folder = root / "Artist" / f"Album {index}"
        folder.mkdir(parents=True)
        audio = folder / "Song.webm"
        audio.write_bytes(b"synthetic audio")
        image = folder / "cover.png"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color={color}:s=32x32",
                        "-frames:v", "1", "-threads", "1", str(image)], check=True)
        sources.append((audio, operation_resume_stamp(audio), image, operation_resume_stamp(image),
                        hashlib.sha256(image.read_bytes()).hexdigest()))
    plan = (operation_resume_stamp(path), sources)
    original = path.read_bytes()
    monkeypatch.setattr(assistant, "playlist_cover_plan", lambda *a: ("ready", plan))
    assert assistant.generate_playlist_covers(("all", None), SimpleNamespace(dry_run=True, yes=True), root=root) == 0
    assert not path.with_suffix(".jpg").exists()
    raw = assistant.render_playlist_cover(path, root, plan, shutil.which("ffmpeg"))
    assert assistant.publish_playlist_cover(path, root, plan, raw)
    assert not assistant.publish_playlist_cover(path, root, plan, raw)
    assert path.read_bytes() == original
    target = path.with_suffix(".jpg")
    info = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                    "-show_entries", "stream=width,height", "-of", "json", str(target)])
    assert json.loads(info)["streams"] == [{"width": 600, "height": 600}]
    assert len(json.loads(path.with_suffix(".source.json").read_text())["sources"]) == number


def test_album_manifest_is_not_playlist(assistant, tmp_path):
    root = tmp_path / "Music"
    folder = root / "Artist" / "Album"
    folder.mkdir(parents=True)
    path = folder / "Album.m3u"
    path.write_text("#YTMUSIC-ASSISTANT-COLLECTION:album\nSong.webm\n")
    assert assistant.playlist_cover_plan(path, root, None) == ("album", None)


def test_select_distinct_album_art_from_playlist_order(assistant, tmp_path, monkeypatch):
    root = tmp_path / "Music"
    playlists = root / "Playlists"
    playlists.mkdir(parents=True)
    path = playlists / "Mix.m3u8"
    audio = []
    for index in range(5):
        folder = root / "Artist" / f"Album {index}"
        folder.mkdir(parents=True)
        track = folder / "Song.webm"
        track.write_bytes(b"synthetic audio")
        audio.append(track)
        (folder / "cover.jpg").write_bytes(b"\xff\xd8\xff" + bytes([index]))
    order = [2, 2, 1, 4, 3, 0]
    path.write_text("#EXTM3U\n" + "".join(f"../{audio[i].relative_to(root)}\n" for i in order))
    monkeypatch.setattr(assistant, "genre_probe", lambda p, _: p)
    monkeypatch.setattr(assistant, "genre_probe_tags", lambda p: {
        "title": "Song", "artist": "Artist", "album": p.parent.name})
    state, plan = assistant.playlist_cover_plan(path, root, "ffprobe")
    assert state == "ready"
    assert [row[0] for row in plan[1]] == [audio[i] for i in (2, 1, 4, 3)]
    path.with_suffix(".png").write_bytes(b"existing artwork")
    assert assistant.playlist_cover_plan(path, root, "ffprobe") == ("existing", None)


def test_playlist_cover_resume_recipe(assistant):
    from ytmusic_download import operation_resume_recipe, operation_resume_command
    recipe = operation_resume_recipe("playlist-cover-single", SimpleNamespace(), playlist="My Mix")
    assert operation_resume_command(recipe) == "Generate playlist cover My Mix"
    recipe = operation_resume_recipe("playlist-covers", SimpleNamespace())
    assert operation_resume_command(recipe) == "Generate playlist covers"
