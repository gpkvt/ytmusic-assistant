"""Matroska/WebM remux verification must ignore known muxer identifiers only."""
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


def test_youtube_muxer_is_bookkeeping_but_other_encoder_tags_are_protected():
    before = fixture()
    before["format"]["tags"]["ENCODER"] = "google/video-file"
    after = fixture()
    assert dl.genre_preservation_difference(before, after) == ""
    before["streams"][0]["tags"]["ENCODER"] = "google/video-file"
    assert dl.genre_preservation_difference(before, after) == "stream 0 tag encoder"
    before["streams"] = copy.deepcopy(after["streams"])
    before["format"]["format_name"] = after["format"]["format_name"] = "mp3"
    assert dl.genre_preservation_difference(before, after) == "format tag encoder"
    before["format"]["format_name"] = after["format"]["format_name"] = "matroska,webm"
    before["format"]["tags"]["ENCODER"] = "google/video-file custom credit"
    assert dl.genre_preservation_difference(before, after) == "format tag encoder"


def youtube_muxer_header(data, version):
    """Replace synthetic Info elements without shifting offsets or audio."""
    def element(identifier, payload):
        assert len(payload) < 127
        return identifier + bytes([0x80 + len(payload)]) + payload

    muxing, writing = b"\x4d\x80", b"\x57\x41"
    google = b"google/video-file"
    old = element(muxing, version) + element(writing, version)
    writer_size = 2 * len(version) - len(google)
    if writer_size < 1 or data.count(old) != 1:
        pytest.skip("Synthetic muxer header uses an unexpected layout")
    new = element(muxing, google) + element(writing, b"x" * writer_size)
    assert len(old) == len(new)
    data = data.replace(old, new)
    # Some FFmpeg versions also write a global ENCODER SimpleTag.
    # Replace it with equal-sized EBML Void so ffprobe reads MuxingApp.
    tag = element(b"\x67\xc8", element(b"\x45\xa3", b"ENCODER") +
                  element(b"\x44\x87", version))
    if tag in data:
        assert data.count(tag) == 1
        data = data.replace(tag, element(b"\xec", bytes(len(tag) - 2)))
    return data


@pytest.mark.parametrize("source_muxer", ["older-lavf", "youtube"])
@pytest.mark.parametrize("repair", ["missing", "genre"])
def test_real_webm_remux_with_older_or_youtube_muxer_header(tmp_path, source_muxer, repair):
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
    if source_muxer == "youtube":
        path.write_bytes(youtube_muxer_header(original_bytes, version))
        expected_encoder = "google/video-file"
    else:
        old = version[:4] + (b"0" if version[4:5] != b"0" else b"1") + version[5:]
        path.write_bytes(original_bytes.replace(version, old))
        expected_encoder = old.decode()
    original = dl.genre_probe(path, ffprobe)
    assert {k.casefold(): v for k, v in original["format"]["tags"].items()}["encoder"] == expected_encoder
    original_hash = dl.genre_stream_hash(path, ffmpeg)
    if repair == "genre":
        dl.replace_genre_only(path, "Rock", original, ffmpeg, ffprobe)
    else:
        with dl.AudioTagCache(root=tmp_path, preview=True) as cache:
            dl.replace_missing_metadata(path, {"genre": "Rock"}, original, ffmpeg, ffprobe,
                                        cache=cache, stamp=cache.stamp(path))
    verified = dl.genre_probe(path, ffprobe)
    assert dl.genre_probe_tags(verified)["genre"] == "Rock"
    assert dl.genre_preservation_difference(original, verified) == ""
    assert dl.genre_stream_hash(path, ffmpeg) == original_hash
    assert not list(tmp_path.glob(".ytmusic-metadata-*"))
    assert not list(tmp_path.glob(".ytmusic-genre-*"))
