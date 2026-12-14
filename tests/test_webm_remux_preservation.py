"""Matroska/WebM remux verification must prove muxer bookkeeping provenance."""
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


def youtube_muxer_header(data, version, muxer=b"google/video-file"):
    """Replace synthetic Info elements without shifting offsets or audio."""
    def element(identifier, payload):
        assert len(payload) < 127
        return identifier + bytes([0x80 + len(payload)]) + payload

    muxing, writing = b"\x4d\x80", b"\x57\x41"
    old = element(muxing, version) + element(writing, version)
    writer_size = 2 * len(version) - len(muxer)
    if writer_size < 1 or data.count(old) != 1:
        pytest.skip("Synthetic muxer header uses an unexpected layout")
    new = element(muxing, muxer) + element(writing, b"x" * writer_size)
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


@pytest.mark.parametrize("source_muxer", ["older-lavf", "youtube", "unlisted"])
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
    if source_muxer in ("youtube", "unlisted"):
        muxer = b"google/video-file" if source_muxer == "youtube" else b"DifferentMuxer"
        path.write_bytes(youtube_muxer_header(original_bytes, version, muxer))
        expected_encoder = muxer.decode()
    else:
        old = version[:4] + (b"0" if version[4:5] != b"0" else b"1") + version[5:]
        path.write_bytes(original_bytes.replace(version, old))
        expected_encoder = old.decode()
    before_path = tmp_path / 'source-before.webm'
    shutil.copyfile(path, before_path)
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
    assert dl.matroska_muxing_app(path) == {
        key.casefold(): value for key, value in verified["format"]["tags"].items()}["encoder"]
    assert dl.genre_preservation_difference(
        original, verified, original_path=before_path, verified_path=path) == ""
    assert dl.genre_stream_hash(path, ffmpeg) == original_hash
    assert not list(tmp_path.glob(".ytmusic-metadata-*"))
    assert not list(tmp_path.glob(".ytmusic-genre-*"))


def ebml(ident, payload):
    width = max(1, (ident.bit_length() + 7) // 8)
    size_width = next(i for i in range(1, 9) if len(payload) < (1 << (7 * i)) - 1)
    return (ident.to_bytes(width, "big") +
            ((1 << (7 * size_width)) | len(payload)).to_bytes(size_width, "big") +
            payload)


def test_muxer_provenance_distinguishes_explicit_encoder_credit(tmp_path):
    header = ebml(0x1A45DFA3, ebml(0x4282, b"webm"))
    muxer = b"DifferentMuxer"
    info = ebml(0x1549A966, ebml(0x4D80, muxer))
    simple = ebml(0x67C8, ebml(0x45A3, b"ENCODER") + ebml(0x4487, muxer))
    global_tag = ebml(0x1254C367, ebml(0x7373, ebml(0x63C0, b"") + simple))
    stream_tag = ebml(0x1254C367, ebml(0x7373,
        ebml(0x63C0, ebml(0x63C5, b"\x01")) + simple))
    path = tmp_path / "source.webm"
    path.write_bytes(header + ebml(0x18538067, info + stream_tag))
    assert dl.matroska_muxing_app(path) == muxer.decode()
    before = fixture()
    before["format"]["tags"]["ENCODER"] = muxer.decode()
    staged = tmp_path / "staged.webm"
    staged.write_bytes(header + ebml(0x18538067,
        ebml(0x1549A966, ebml(0x4D80, b"Lavf60.7.103"))))
    assert dl.genre_preservation_difference(
        before, fixture(), original_path=path, verified_path=staged) == ""
    path.write_bytes(header + ebml(0x18538067, info + global_tag))
    assert dl.matroska_muxing_app(path) is None
    assert dl.genre_preservation_difference(
        before, fixture(), original_path=path, verified_path=staged) == "format tag encoder"
    path.write_bytes(header + ebml(0x18538067, info)[:-1])
    assert dl.matroska_muxing_app(path) is None


def test_muxer_provenance_keeps_unknown_segment_size_and_ignores_media_bytes(tmp_path):
    header = ebml(0x1A45DFA3, ebml(0x4282, b"webm"))
    info = ebml(0x1549A966, ebml(0x4D80, b"DifferentMuxer"))
    cluster = ebml(0x1F43B675, b"\x4d\x80\x85bogus")
    path = tmp_path / "source.webm"
    path.write_bytes(header + b"\x18\x53\x80\x67\xff" + info + cluster)
    assert dl.matroska_muxing_app(path) == "DifferentMuxer"


def test_unknown_cluster_boundary_does_not_hide_global_encoder(tmp_path):
    header = ebml(0x1A45DFA3, ebml(0x4282, b"webm"))
    info = ebml(0x1549A966, ebml(0x4D80, b"DifferentMuxer"))
    cluster = b"\x1f\x43\xb6\x75\xff" + ebml(0xE7, b"\x00") + ebml(0xA3, b"data")
    simple = ebml(0x67C8, ebml(0x45A3, b"ENCODER") + ebml(0x4487, b"Credit"))
    tags = ebml(0x1254C367, ebml(0x7373, simple))
    path = tmp_path / "source.webm"
    prefix = header + b"\x18\x53\x80\x67\xff" + info + cluster
    path.write_bytes(prefix)
    assert dl.matroska_muxing_app(path) == "DifferentMuxer"
    path.write_bytes(prefix + tags)
    assert dl.matroska_muxing_app(path) is None
