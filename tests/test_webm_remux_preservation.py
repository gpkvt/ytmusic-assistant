"""Matroska/WebM remux verification must ignore generated muxer versions only."""
import copy
import re
import shutil
import subprocess

import pytest
import ytmusic_download as dl


def fixture():
    return {"format": {"format_name": "matroska,webm", "tags": {
                "ENCODER": "Lavf60.7.103", "ARTIST": "Artist", "TITLE": "Song"}},
            "streams": [{"codec_type": "audio", "codec_name": "opus", "channels": 2,
                         "extradata_hash": "SHA256:abc", "tags": {
                             "ENCODER": "Lavc60.19.101 libopus", "DURATION": "00:00:01.0"}}],
            "chapters": []}


def test_only_generated_format_encoder_and_stream_duration_may_change():
    before = fixture()
    after = copy.deepcopy(before)
    after["format"]["tags"]["ENCODER"] = "Lavf61.7.103"
    after["format"]["tags"]["GENRE"] = "Rock"
    after["streams"][0]["tags"]["DURATION"] = "00:00:01.02"
    assert dl.genre_preservation_difference(before, after) == ""
    assert dl.genre_preservation_signature(before) == dl.genre_preservation_signature(after)
    after["format"]["tags"]["ARTIST"] = "Other"
    assert dl.genre_preservation_difference(before, after) == "format tag artist"
    after["streams"][0]["tags"]["ENCODER"] = "another encoder"
    after["streams"][0]["channels"] = 1
    after["chapters"] = [{"id": 0}]
    difference = dl.genre_preservation_difference(before, after)
    assert "stream 0 tag encoder" in difference
    assert "stream 0 property channels" in difference
    assert "chapters" in difference


def test_arbitrary_encoder_and_other_container_metadata_remain_protected():
    before = fixture()
    after = copy.deepcopy(before)
    before["format"]["tags"]["ENCODER"] = "Custom encoder credit"
    after["format"]["tags"]["ENCODER"] = "Lavf61.7.103"
    assert dl.genre_preservation_difference(before, after) == "format tag encoder"
    before["format"]["format_name"] = after["format"]["format_name"] = "mp3"
    before["format"]["tags"]["ENCODER"] = "Lavf60.7.103"
    assert dl.genre_preservation_difference(before, after) == "format tag encoder"


def test_real_webm_remux_with_older_muxer_header(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg/ffprobe unavailable")
    path = tmp_path / "song.webm"
    create = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi",
                             "-i", "sine=frequency=440:duration=1", "-c:a", "libopus",
                             "-metadata", "title=Song", "-metadata", "artist=Artist",
                             "-metadata", "album=Album", str(path)],
                            capture_output=True, timeout=30)
    if create.returncode:
        pytest.skip("FFmpeg lacks synthetic Opus/WebM support")
    original_bytes = path.read_bytes()
    match = re.search(rb"Lavf[0-9]+\.[0-9]+\.[0-9]+", original_bytes)
    if match is None:
        pytest.skip("Muxer header does not expose a version")
    version = match.group()
    old = version[:4] + (b"0" if version[4:5] != b"0" else b"1") + version[5:]
    path.write_bytes(original_bytes.replace(version, old))
    original = dl.genre_probe(path, ffprobe)
    assert original["format"]["tags"]["ENCODER"] == old.decode()
    original_hash = dl.genre_stream_hash(path, ffmpeg)
    with dl.AudioTagCache(root=tmp_path, preview=True) as cache:
        dl.replace_missing_metadata(path, {"genre": "Rock"}, original, ffmpeg, ffprobe,
                                    cache=cache, stamp=cache.stamp(path))
    verified = dl.genre_probe(path, ffprobe)
    assert dl.genre_probe_tags(verified)["genre"] == "Rock"
    assert dl.genre_preservation_difference(original, verified) == ""
    assert dl.genre_stream_hash(path, ffmpeg) == original_hash
    assert not list(tmp_path.glob(".ytmusic-metadata-*"))
