import pytest
from PTT import parse_title, transformers
from RTN import ParsedData, SettingsModel, parse
from RTN.fetch import fetch_hdr
from RTN.models import BaseRankingModel
from RTN.ranker import calculate_hdr_rank


@pytest.mark.parametrize(
    ("raw", "title"),
    [
        ("The.Dual.2024.1080p.WEBRip.x264.mkv", "The Dual"),
        ("The.HDR.Experiment.2024.1080p.BluRay.x264.mkv", "The HDR Experiment"),
        ("The Net (1995)", "The Net"),
        ("The.Net.1995.1080p.BluRay.x264-GRP", "The Net"),
        ("The HDR Experiment", "The HDR Experiment"),
        ("1917", "1917"),
        ("2001", "2001"),
        ("1917.mkv", "1917"),
        ("2001.mp4", "2001"),
    ],
)
def test_ambiguous_title_words_are_not_metadata(raw, title):
    for data in (parse_title(raw), parse(raw, json=True)):
        assert data.get("title", data.get("parsed_title")) == title
        assert data.get("hdr", []) == []
        assert data.get("dubbed", False) is False
        assert data.get("site") is None
        assert data.get("episodes", []) == []


@pytest.mark.parametrize(
    ("notation", "episodes"),
    [
        ("S01E02E04", [2, 4]),
        ("S01E02E04E06", [2, 4, 6]),
        ("S01E02-E04", [2, 3, 4]),
        ("S01E02+E04", [2, 4]),
        ("S01E00E02", [0, 2]),
        ("1x02x04", [2, 4]),
    ],
)
def test_episode_lists_and_ranges_are_distinct(notation, episodes):
    raw = f"Show.{notation}.720p.HDTV.x264.mkv"
    assert parse_title(raw)["episodes"] == episodes
    assert parse(raw).episodes == episodes


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2e4", [2, 4]),
        ("2,4,6", [2, 4, 6]),
        ("2-4", [2, 3, 4]),
        ("2-E4E6", [2, 3, 4, 6]),
        ("1-10001", None),
        ("4-2", None),
        ("1 to 6", [1, 2, 3, 4, 5, 6]),
        ("1:3", [1, 2, 3]),
        ("1 and 3", [1, 3]),
        ("1 2 3", [1, 2, 3]),
        ("11 01", None),
    ],
)
def test_public_range_transform_preserves_explicit_lists(text, expected):
    assert transformers.range_func(text) == expected


def test_convert_is_adapted_to_the_strict_rtn_model():
    raw = "Better.Call.Saul.S03E04.CONVERT.720p.WEB.h264-TBS"
    assert parse_title(raw)["convert"] is True
    parsed = parse(raw)
    assert parsed.converted is True
    assert parsed.parsed_title == "Better Call Saul"
    assert "convert" not in parse(raw, json=True)


@pytest.mark.parametrize(
    ("tags", "hdr"),
    [
        ("HDR", ["HDR"]),
        ("HDR10", ["HDR10"]),
        ("HLG", ["HLG"]),
        ("DV.HDR10", ["DV", "HDR10"]),
        ("HDR10Plus", ["HDR10+"]),
    ],
)
def test_hdr_formats_are_preserved(tags, hdr):
    raw = f"Aurora.2024.2160p.BluRay.x265.{tags}.mkv"
    assert parse_title(raw)["hdr"] == hdr
    assert parse(raw).hdr == hdr


def test_hdr_detail_uses_existing_hdr_policy_without_double_counting():
    data = ParsedData(raw_title="Aurora", hdr=["HDR", "HDR10", "HLG"])
    settings = SettingsModel()
    ranking = BaseRankingModel(hdr=123)
    assert calculate_hdr_rank(data, settings, ranking) == 123
    settings.custom_ranks.hdr.hdr.fetch = False
    assert fetch_hdr(data, settings, set()) is True


@pytest.mark.parametrize(
    "raw",
    [
        "Aurora.2024.DUAL.1080p.WEB-DL.x264.mkv",
        "[Group] Aurora.2024.1080p.WEB-DL.x264.[Dual Audio].mkv",
    ],
)
def test_real_dual_audio_tags_are_still_recognized(raw):
    assert parse_title(raw)["dubbed"] is True


@pytest.mark.parametrize("marker", ["VF2", "vf2", "FR2", "fr2"])
def test_vf2_identifies_both_french_dubs(marker):
    raw = f"Aurora.2024.{marker}.1080p.WEB-DL.x264.mkv"
    assert parse_title(raw)["audio_languages"] == ["fr-FR", "fr-CA"]
    assert parse(raw).audio_languages == ["fr-FR", "fr-CA"]


@pytest.mark.parametrize("marker", ["Hi10P", "hi10p", "Hi10", "10bit"])
def test_explicit_ten_bit_markers_share_bit_depth(marker):
    raw = f"Aurora.2024.1080p.WEB-DL.{marker}.x264.mkv"
    assert parse_title(raw)["bit_depth"] == "10bit"
    assert parse(raw).bit_depth == "10bit"


def test_hi10p_in_the_title_is_not_bit_depth():
    raw = "Hi10P.Adventures.2024.1080p.WEB-DL.x264.mkv"
    assert parse_title(raw).get("bit_depth") is None
    assert parse(raw).bit_depth is None


@pytest.mark.parametrize(
    ("marker", "codec"),
    [
        ("MPEG-4.AVC", "avc"),
        ("AVC.MPEG-4", "avc"),
        ("MPEG4.x264", "avc"),
        ("H.264.MPEG-4", "avc"),
        ("MPEG-4.AVC.MPEG4", "avc"),
        ("XviD.MPEG-4", "xvid"),
        ("MPEG4.DivX", "xvid"),
        ("x265.MPEG-4", "hevc"),
        ("AV1.MPEG4", "av1"),
        ("MPEG-4", None),
        ("mpeg4", None),
        ("MPEG.4", None),
        ("MPG4", None),
        ("MPEG-4.720", None),
    ],
)
def test_mpeg4_leaves_the_codec_to_the_markers_naming_it(marker, codec):
    raw = f"Aurora.2024.1080p.WEB-DL.{marker}.AAC-GRP"
    assert parse_title(raw).get("codec") == codec
    assert parse(raw).codec == codec


@pytest.mark.parametrize("marker", ["MPEG", "MPEG2", "MPEG-2", "MPEG 2", "MPG", "MPEG-1"])
def test_older_mpeg_markers_stay_mpeg(marker):
    raw = f"Aurora.2024.1080i.HDTV.{marker}.AC3-GRP"
    assert parse_title(raw)["codec"] == "mpeg"
    assert parse(raw).codec == "mpeg"


@pytest.mark.parametrize(
    ("raw", "seasons", "group"),
    [
        ("Aurora.S01.MPEG-4.AAC-GRP", [1], "GRP"),
        ("Aurora.S01.MPEG.4.AAC-GRP", [1], "GRP"),
        ("[MPEG-4] Aurora.S01.1080p.AAC", [1], None),
        ("[AVC MPEG-4] Aurora.S01.1080p.AAC", [1], None),
        ("Aurora Saison 1 Intégrale WEBRIP H264-MPEG-4 AVC AC3 48 KHZ", [1], None),
        ("Aurora.MPEG-4.AVC.AAC-GRP", [], "GRP"),
        ("Aurora MPEG4 1080p", [], None),
    ],
)
def test_mpeg4_leaves_nothing_behind_in_the_title(raw, seasons, group):
    parsed = parse_title(raw)
    assert parsed["title"] == "Aurora"
    assert parsed["seasons"] == seasons
    assert parsed["episodes"] == []
    assert parsed.get("group") == group


@pytest.mark.parametrize("marker", ["MPEG-4.mp4", "MPEG4.mp4", "x264.mp4", "MPEG-2"])
def test_hyphenated_title_keeps_its_last_word_before_a_codec_marker(marker):
    parsed = parse_title(f"Aurora-Borealis-{marker}")
    assert parsed["title"] == "Aurora-Borealis"
    assert parsed.get("group") is None


def test_mpeg4_leaves_the_channels_that_follow_it():
    parsed = parse_title("Aurora.2024.HDTV.MPEG-4.5.1.AAC-GRP")
    assert parsed.get("codec") is None
    assert parsed["channels"] == ["5.1"]


def test_four_channel_layout_after_mpeg_is_not_mpeg4():
    parsed = parse_title("Aurora - FRENCH - DVD R - MPEG 4.0 - AC3")
    assert parsed["codec"] == "mpeg"
    assert parsed["episodes"] == []


@pytest.mark.parametrize(
    "raw",
    [
        "Aurora - FRENCH - DVD R - MPEG 2 - AC3",
        "Aurora.S01.MPEG-2.AC3-GRP",
        "Aurora.S01.MPEG.2.AC3-GRP",
        "Aurora.S01.MPEG-1.MP2-GRP",
    ],
)
def test_mpeg_versions_are_not_episodes(raw):
    parsed = parse_title(raw)
    assert parsed["title"] == "Aurora"
    assert parsed["episodes"] == []
    assert parsed["codec"] == "mpeg"


def test_mpeg_version_after_a_named_codec_is_not_an_episode():
    parsed = parse_title("Aurora Saison 1 Intégrale WEBRIP H264-MPEG-2 AC3 48 KHZ")
    assert parsed["episodes"] == []
    assert parsed["codec"] == "avc"


def test_mpeg_version_is_not_a_group():
    assert parse_title("Aurora.2024.DVD9-GRP (Mpeg-2)").get("group") is None


@pytest.mark.parametrize(("marker", "channels"), [("MPEG.2.0", ["2.0"]), ("MPEG-2.5.1", ["5.1"])])
def test_channels_after_a_mpeg_version_stay_channels(marker, channels):
    assert parse_title(f"Aurora.2024.HDTV.{marker}-GRP")["channels"] == channels


@pytest.mark.parametrize(
    ("marker", "codec"),
    [
        ("XviD.MPEG", "xvid"),
        ("MPEG.DivX", "xvid"),
        ("AVC.MPEG", "avc"),
        ("x264-MPEG2", "avc"),
        ("MPEG-2.H264", "avc"),
        ("HEVC.MPG", "hevc"),
        ("XviD/MPEG-4/MPEG-3", "xvid"),
    ],
)
def test_named_codec_wins_over_any_mpeg_marker(marker, codec):
    raw = f"Aurora.2024.DVDRip.{marker}.AC3-GRP"
    assert parse_title(raw)["codec"] == codec
    assert parse(raw).codec == codec


def test_mpg_file_keeps_its_extension_and_group_after_a_named_codec():
    parsed = parse_title("Aurora.2024.x264-GRP.mpg")
    assert parsed["codec"] == "avc"
    assert parsed["group"] == "GRP"
    assert parsed["extension"] == "mpg"


@pytest.mark.parametrize(
    ("marker", "depth"),
    [
        ("10bits", "10bit"),
        ("10Bits", "10bit"),
        ("10-bits", "10bit"),
        ("10.bits", "10bit"),
        ("10.bit", "10bit"),
        ("10-bit", "10bit"),
        ("8bits", "8bit"),
        ("12bits", "12bit"),
        ("8-bits", "8bit"),
        ("12.bits", "12bit"),
    ],
)
def test_bit_depth_markers_share_one_value(marker, depth):
    raw = f"Aurora.S01.720p.{marker}.WEBRip.x265-GRP"
    parsed = parse_title(raw)
    assert parsed["bit_depth"] == depth
    assert parsed["episodes"] == []
    assert parse(raw).bit_depth == depth


@pytest.mark.parametrize(
    ("raw", "seasons", "episodes"),
    [
        ("Aurora.S02E08.Bits.and.Pieces.1080p.WEB-DL.x264-GRP", [2], [8]),
        ("Aurora.S02E10.Bits.and.Pieces.1080p.WEB-DL.x264-GRP", [2], [10]),
        ("Aurora.S08.Bits.720p", [8], []),
        ("Aurora.1x10.Bits.720p", [1], [10]),
        ("Aurora.Ep.10.Bits.720p", [], [10]),
        ("Aurora.Saison.10.Bits.720p", [10], []),
    ],
)
def test_word_bits_after_a_season_or_episode_is_not_a_bit_depth(raw, seasons, episodes):
    parsed = parse_title(raw)
    assert parsed["seasons"] == seasons
    assert parsed["episodes"] == episodes
    assert parsed.get("bit_depth") is None


@pytest.mark.parametrize(
    ("raw", "title"),
    [
        ("8-Bits.2019.1080p.x264", "8-Bits"),
        ("10-Bits.2019.720p", "10-Bits"),
        ("8Bits.S01E02.720p", "8Bits"),
        ("Game.128bits.2019", "Game 128bits"),
        ("Windows.10.Bits.2019", "Windows 10 Bits"),
        ("Aurora.Go.8.Bit.S02E01.1080p.WEB.H264-GRP", "Aurora Go 8 Bit"),
    ],
)
def test_bits_in_a_title_stay_in_the_title(raw, title):
    parsed = parse_title(raw)
    assert parsed["title"] == title
    assert parsed.get("bit_depth") is None


def test_separated_bit_depth_after_a_codec_is_read():
    assert parse_title("Aurora.S01.WEBRip.x265.10-bits-GRP")["bit_depth"] == "10bit"
    assert parse_title("Aurora.S01.WEBRip.AV1.8-bits-GRP")["bit_depth"] == "8bit"
    assert parse_title("Aurora.S01.WEBRip.x265.10-bit-GRP")["bit_depth"] == "10bit"


@pytest.mark.parametrize(
    "raw",
    [
        "Aurora.1968.MULTI.DVDRip.XVid-AC3.afrique31",
        "Aurora.2013.TRUEFRENCH.DVDRip.x264.AC3-zitoune69",
        "Aurora (2021) VOSTFR 1080p WEB x264 AAC - Sonje03",
        "Aurora.2014.French.1080p.France5.HDTV.H264",
        "Aurora.2021.FRENCH.720p.FRANCE5.HDTV.H264",
        "Aurora.S01.1080P.X265.10BIT.VOSTFR.[XSPITFIRE911]",
    ],
)
def test_word_ending_in_e_and_digits_is_not_an_episode(raw):
    parsed = parse_title(raw)
    assert parsed["title"].startswith("Aurora")
    assert parsed["episodes"] == []


@pytest.mark.parametrize(
    ("raw", "title"),
    [
        ("Sense8.S01.VOSTFR.WEBRip.x264-GRP", "Sense8"),
        ("SENSE8.S01.VOSTFR.WEBRip.x264-GRP", "SENSE8"),
        ("Formule1.2023.GP13.DUTCH.1080p.HDTV.x264-GRP", "Formule1"),
    ],
)
def test_title_ending_in_e_and_digits_stays_whole(raw, title):
    assert parse_title(raw)["title"] == title


@pytest.mark.parametrize(
    ("raw", "episodes"),
    [
        ("Ace.Of.The.Diamond.E32.720p.WEBRip.x264-GRP", [32]),
        ("AuroraS01E35.VFQ.WEB-DL.480p-H264.AAC-GRP", [35]),
        ("Detective.Laura.Diamond.S02E13.German.HDTV.720p.x264-GRP", [13]),
        ("Judge Developer 2016 02 25 S20E142", [142]),
        ("aurora.e05.720p.webrip.x264-grp", [5]),
        ("Aurora.S1Episode5.720p", [5]),
        ("AuroraEpisode5.720p", [5]),
        ("Aurora.Folge5.German.720p", [5]),
        ("Aurora.Epizode5.720p", [5]),
        ("Aurora.Folge.5.German.720p", [5]),
        ("Aurora.Epizoda.5.720p", [5]),
        ("Aurora.1xe05.720p", [5]),
    ],
)
def test_explicit_episode_markers_survive_removed_neighbours(raw, episodes):
    assert parse_title(raw)["episodes"] == episodes


def test_episode_word_inside_a_lowercase_word_is_not_read():
    parsed = parse_title("Aurora.Doppelepisode.12.HDTV")
    assert parsed["episodes"] == []
    assert parsed["title"] == "Aurora Doppelepisode 12"


@pytest.mark.parametrize(
    "raw",
    [
        "Aurora.2011.MULTi.1080p.BluRay.H264-ANGERFIST007",
        "Aurora.2016.MULTi.2160p.WEB.H265-R3DUCT0",
        "Aurora.1992.French.DVDRip.Xvid-Benoit666",
        "Aurora.2013.Multi.BluRay.1080p.AVC-D5T0",
        "Aurora.2004.TRUEFRENCH.1080p.x265.AAC.HEVC-P4T4T3",
    ],
)
def test_word_ending_in_t_and_digits_is_not_a_season(raw):
    assert parse_title(raw)["seasons"] == []


@pytest.mark.parametrize(
    ("raw", "seasons"),
    [
        ("Aurora T02", [2]),
        ("Aurora T01E05 1080p", [1]),
        ("AuroraT01E05.720p", [1]),
        ("Aurorat01e05.720p", [1]),
    ],
)
def test_explicit_t_season_markers_are_still_read(raw, seasons):
    assert parse_title(raw)["seasons"] == seasons


@pytest.mark.parametrize(
    "raw",
    [
        "Aurora.2019.FRENCH.HDTV.1080p.AVC.AC3-S7KO",
        "Aurora.1992.MULTi.1080p.BluRay.REMUX.AVC.DTS.HDMA.5.1-S2A",
        "Aurora.2020.FRENCH.1080p.HDTV.H264-S4LVE",
        "Aurora.2020.FRENCH.1080p.HDTV.H264-S4LVE.mkv",
        "Aurora.2020.FRENCH.1080p.HDTV.H264-S75KO",
    ],
)
def test_group_starting_with_s_and_digits_is_not_a_season(raw):
    assert parse_title(raw)["seasons"] == []


@pytest.mark.parametrize(
    ("raw", "seasons"),
    [
        ("Aurora-S01", [1]),
        ("Aurora-S01E05", [1]),
        ("Aurora-S01Bluray.2160p.HEVC", [1]),
        ("Aurora-S01D02.1080p", [1]),
        ("Aurora.S04SP1.FRENCH", [4]),
        ("Aurora.S02B.1080p", [2]),
    ],
)
def test_explicit_s_season_markers_are_still_read(raw, seasons):
    assert parse_title(raw)["seasons"] == seasons


@pytest.mark.parametrize(
    ("raw", "codec"),
    [
        ("Aurora.2022.Multi.BLURAY.1080p.AVC/x264/h.264", "avc"),
        ("Aurora.2020.HEVC/x265/h.265", "hevc"),
        ("Aurora.2020.FRENCH.BDRip.720p.264.AAC.mkv", "avc"),
        ("Aurora.2020.FRENCH.HDTV.264-GRP", "avc"),
        ("Aurora.2020.FRENCH.HDTV.265-GRP", "hevc"),
        ("Aurora.2020.H264.HDTV.264-GRP", "avc"),
    ],
)
def test_dotted_codec_number_is_not_an_episode(raw, codec):
    parsed = parse_title(raw)
    assert parsed["episodes"] == []
    assert parsed["codec"] == codec


def test_dotted_codec_number_leaves_the_group():
    assert parse_title("Aurora.2020.FRENCH.HDTV.264-GRP")["group"] == "GRP"


@pytest.mark.parametrize(
    ("raw", "episodes"),
    [
        ("Aurora - 264 [720p]", [264]),
        ("Aurora.264.720p", [264]),
        ("Aurora.Episode.265.720p", [265]),
        ("Aurora.265 [VOSTFR]", [265]),
        ("Aurora.264.HDTV.XviD-GRP", [264]),
    ],
)
def test_real_episode_264_or_265_is_still_read(raw, episodes):
    assert parse_title(raw)["episodes"] == episodes


@pytest.mark.parametrize(
    "raw",
    [
        "Aurora.2016.MULTi.1080p.BluRay.DTS.HDMA.7.1x264-GRP",
        "Aurora.2022.VOSTFR.DVDRip.AC3.5.1x264",
        "Aurora.2022.VOSTFR.720p.WEB-DL.AAC2.0x265",
        "Aurora.1984.MULTI.DVDRip.AC3x264-GRP",
        "Aurora.2021.FRENCH.720p.HDTV.MP4x264_GRP",
        "Aurora.2022.2160p.WEB-DL.EAC3.HDR10x265-GRP",
    ],
)
def test_x264_glued_to_a_number_is_not_a_season_and_an_episode(raw):
    parsed = parse_title(raw)
    assert parsed["seasons"] == []
    assert parsed["episodes"] == []


@pytest.mark.parametrize(
    ("raw", "seasons", "episodes"),
    [
        ("Aurora 1x05 720p", [1], [5]),
        ("Aurora.12x263.720p", [12], [263]),
        ("Aurora 1x266", [1], [266]),
        ("Aurora 1x265 VOSTFR", [1], [265]),
        ("Aurora.30x264.720p.HDTV", [30], [264]),
    ],
)
def test_season_and_episode_written_with_x_are_still_read(raw, seasons, episodes):
    parsed = parse_title(raw)
    assert parsed["seasons"] == seasons
    assert parsed["episodes"] == episodes


@pytest.mark.parametrize(
    ("raw", "audio"),
    [
        ("Aurora.2023.08.18.FRENCH.1080p.WEB.x264-GRP", ["fr-FR"]),
        ("Aurora.Monaco.13.01.24.VFF.WEB.1080p.X264", ["fr-FR"]),
        ("Aurora.Extra.23.03.21.VF.WEB-DL.1080p.H264-GRP", ["fr-FR"]),
        ("Aurora.2022-06-08.VOF.WEB.720p.x264", ["fr-FR"]),
        ("Aurora 11.12.2019.VFQ.720p.WEBRip.x264", ["fr-CA"]),
        ("Aurora.2025.06.30.MULTi.1080p.WEB.h264", ["multi"]),
        ("Aurora.2023.07.15.English.720P.WEB.H264", ["en-US"]),
    ],
)
def test_language_marker_after_a_date_is_read(raw, audio):
    assert parse_title(raw)["audio_languages"] == audio


def test_subtitle_marker_after_a_date_is_read():
    parsed = parse_title("Aurora.Emission.Du.30-04-18.VOSTFR.HDTV.720p.x264-GRP")
    assert parsed["subtitle_languages"] == ["fr-FR"]
    assert parsed["audio_languages"] == []


@pytest.mark.parametrize(
    ("raw", "quality"),
    [
        ("Aurora.24_01_18.HDTV.720p", "HDTV"),
        ("Aurora.14.04.22.WEBRiP.720p.x264-GRP", "WEBRip"),
        ("Aurora 10 03 24 Web dl x264 Vff", "WEB-DL"),
        ("Aurora.13-12-2017.TVRiP.x264.mkv", "TVRip"),
        ("Aurora.2019.11.09.HDTV.x264", "HDTV"),
    ],
)
def test_source_after_a_date_is_read(raw, quality):
    assert parse_title(raw)["quality"] == quality


@pytest.mark.parametrize(
    ("raw", "seasons", "episodes"),
    [
        ("Aurora.01-10-2018.S13.E13.HDTV.720p.x264", [13], [13]),
        ("Aurora.28-03-2018.S09-E09.WEB-DL", [9], [9]),
        ("Aurora.Chefs.E07.26-04-2019.WEB-DL.720p.x264", [], [7]),
        ("Aurora.S01E05.E06.2018.12.05.FRENCH.WEBDL.720p.AAC", [1], [5, 6]),
    ],
)
def test_season_and_episode_beside_a_date_are_read(raw, seasons, episodes):
    parsed = parse_title(raw)
    assert parsed["seasons"] == seasons
    assert parsed["episodes"] == episodes


def test_markers_after_a_date_are_all_read():
    parsed = parse_title("Aurora.2025.11.05.NF.REPACK.1080p.WEB.h264-GRP")
    assert parsed["date"] == "2025-11-05"
    assert parsed["network"] == "Netflix"
    assert parsed["repack"] is True
    assert parsed["codec"] == "avc"
    assert parsed["group"] == "GRP"
    assert parsed["title"] == "Aurora"


@pytest.mark.parametrize(
    ("raw", "group"),
    [
        ("Aurora.14.05.2019.WEB-DL", None),
        ("Aurora.Best-of.17-03-2018.TVRIP", None),
        ("Aurora.FR.720p.12.08.18-GRP", "GRP"),
    ],
)
def test_group_beside_a_date_keeps_its_own_word(raw, group):
    assert parse_title(raw).get("group") == group


def test_date_at_the_end_leaves_the_extension_readable():
    parsed = parse_title("Aurora 23-12-2017.mp4")
    assert parsed["date"] == "2017-12-23"
    assert parsed["extension"] == "mp4"


@pytest.mark.parametrize(
    "raw",
    [
        "Aurora.Finals.15-05-2019.French.HDTV.720p",
        "Aurora 07.09.19 french hdtv 1080p",
        "Aurora.Finals.Game1.15-05-2019.French.HDTV.720p",
    ],
)
def test_language_word_after_a_date_is_read_like_after_a_year(raw):
    parsed = parse_title(raw)
    assert parsed["audio_languages"] == ["fr-FR"]
    assert parsed["episodes"] == []


@pytest.mark.parametrize("anchor", ["12-05-2019", "2019"])
def test_date_ends_a_subtitle_list_like_a_year(anchor):
    parsed = parse_title(f"Aurora.720p.Subs.French.{anchor}.German.WEB")
    assert parsed["subtitle_languages"] == ["fr-FR"]
    assert parsed["audio_languages"] == ["de-DE"]


@pytest.mark.parametrize(
    "raw",
    [
        "Aurora.French.HDTV.720p",
        "French.Aurora.1971.1080p.BluRay.x264",
        "The.French.Aurora.2021.1080p.BluRay.x264",
    ],
)
def test_language_word_before_any_date_or_year_stays_in_the_title(raw):
    parsed = parse_title(raw)
    assert parsed["audio_languages"] == []
    assert "French" in parsed["title"]


@pytest.mark.parametrize(
    ("marker", "resolution"),
    [
        ("Blu-Ray.1080", "1080p"),
        ("BluRay-1080", "1080p"),
        ("mHD-1080", "1080p"),
        ("HDLight.1080", "1080p"),
        ("HDLight720", "720p"),
        ("WebRip720", "720p"),
        ("WEB720", "720p"),
        ("Web720", "720p"),
        ("Remux.1080", "1080p"),
        ("DVDrip.720", "720p"),
        ("HDrip1080", "1080p"),
        ("BDrip720", "720p"),
        ("WEB-DL-1080", "1080p"),
        ("HDRip-720", "720p"),
        ("HDTV-720", "720p"),
        ("TVripHD 1080", "1080p"),
        ("TVRip HD 720", "720p"),
        ("Web dl 1080", "1080p"),
        ("HDTVrip.720", "720p"),
        ("HD Light 1080", "1080p"),
        ("HDTV-Light.1080", "1080p"),
        ("HDTV.Rip.1080", "1080p"),
        ("WEB.1080.AVC", "1080p"),
        ("WEB.720.264", "720p"),
        ("PDTV.576", "576p"),
        ("BD-Rip.720", "720p"),
        ("UHD.2160", "2160p"),
        ("HEVC.1080", "1080p"),
    ],
)
def test_bare_resolution_after_a_source_is_read(marker, resolution):
    parsed = parse_title(f"Aurora.2020.{marker}.x264")
    assert parsed["title"] == "Aurora"
    assert parsed["resolution"] == resolution
    assert parsed["episodes"] == []


@pytest.mark.parametrize(
    ("raw", "resolution", "quality"),
    [
        ("Aurora.2020.French.HDTV.1080.x264", "1080p", "HDTV"),
        ("Aurora - 2016 - WEB-DL 720 - AVC - AAC", "720p", "WEB-DL"),
        ("Aurora-HDTV720.FRENCH.AVC.AAC", "720p", "HDTV"),
        ("Aurora (1999) - MULTIFR - BDRIP 1080 - H264 - AC3", "1080p", "BDRip"),
        ("Aurora.2020.VO.WEB.720.H264", "720p", "WEB"),
    ],
)
def test_bare_resolution_leaves_its_source_readable(raw, resolution, quality):
    parsed = parse_title(raw)
    assert parsed["title"] == "Aurora"
    assert parsed["resolution"] == resolution
    assert parsed["quality"] == quality
    assert parsed["episodes"] == []


@pytest.mark.parametrize(
    ("marker", "resolution"),
    [
        ("1080.BluRay", "1080p"),
        ("FRENCH.1080.BluRay", "1080p"),
        ("ENGLISH.1080.BluRay", "1080p"),
        ("GERMAN.720.HDTV", "720p"),
        ("iTALiAN.720.WEBRip", "720p"),
        ("SPANISH.1080.x264", "1080p"),
        ("RUSSIAN.1080.HEVC", "1080p"),
        ("DUAL.1080.COMPLETE.BLURAY", "1080p"),
        ("MULTi.1080.HDTV", "1080p"),
        ("VOSTFR.720.x264", "720p"),
        ("1080.DSNP.WEB-DL", "1080p"),
        ("720.NF.WEBRip", "720p"),
        ("1080.DTS.x264", "1080p"),
        ("1080.10bit.x265", "1080p"),
        ("2160.HDR10PLUS.WEBRip.x265", "2160p"),
        ("HD.720", "720p"),
        ("mHD-1080.VFF", "1080p"),
        ("FRENCH.1080.HDLight", "1080p"),
        ("TVripHD.720", "720p"),
        ("1080.UNTOUCHED", "1080p"),
        ("Bdrip.light.1080", "1080p"),
    ],
)
def test_bare_resolution_beside_a_release_marker_is_read(marker, resolution):
    parsed = parse_title(f"Aurora.2020.{marker}-GRP")
    assert parsed["title"] == "Aurora"
    assert parsed["resolution"] == resolution
    assert parsed["episodes"] == []


@pytest.mark.parametrize(
    ("raw", "episodes"),
    [
        ("One Piece VOSTFR 1080", [1080]),
        ("Naruto Shippuden VF 480", [480]),
        ("One Piece 1080 GERMAN", [1080]),
    ],
)
def test_episode_without_a_release_marker_is_not_a_resolution(raw, episodes):
    parsed = parse_title(raw)
    assert parsed["episodes"] == episodes
    assert parsed.get("resolution") is None


@pytest.mark.parametrize(
    ("raw", "title", "resolution"),
    [
        ("Aurora 720 WEB-DL x264", "Aurora", "720p"),
        ("Cobweb.720.DVDRip", "Cobweb", "720p"),
        ("Aurora.2020.MKV.1080.AC3", "Aurora", "1080p"),
        ("Aurora HD 720", "Aurora", "720p"),
    ],
)
def test_bare_resolution_right_after_the_title_is_read(raw, title, resolution):
    parsed = parse_title(raw)
    assert parsed["title"] == title
    assert parsed["resolution"] == resolution


@pytest.mark.parametrize(
    ("raw", "episodes"),
    [
        ("Aurora.Episode.1080.WEB.x264", [1080]),
        ("Aurora.Folge.2160.HDTV.x264-GRP", [2160]),
        ("Aurora.Capitulo.1080.HDTV.x264", [1080]),
        ("Аврора.Серия.720.HDTV.x264", [720]),
        ("Aurora Season 1 Episode 720 HDTV", [720]),
    ],
)
def test_number_after_an_episode_word_stays_an_episode(raw, episodes):
    parsed = parse_title(raw)
    assert parsed["episodes"] == episodes
    assert parsed.get("resolution") is None


def test_rejected_bare_number_is_not_a_metadata_anchor():
    parsed = parse_title("Aurora 720 Subs German Story 2019 1080 BluRay")
    assert parsed["resolution"] == "1080p"
    assert parsed["subtitle_languages"] == []


@pytest.mark.parametrize(
    "raw",
    [
        "Aurora 2010 BRRIP 1080 MB",
        "Aurora 2010 HDTV.720.Mo",
        "Aurora (2005) WEBRip 1080 Kbps AC3",
        "Aurora 2005 DVDRip 720*576",
    ],
)
def test_size_or_dimension_after_a_source_is_not_a_resolution(raw):
    assert parse_title(raw).get("resolution") is None


@pytest.mark.parametrize(
    "raw",
    [
        "Aurora.1080.Story.2020.x264",
        "Cobweb.720.2019.DVDRip",
        "Aurora.Web.480.2006.DVDRip",
        "Aurora Web 480 (2006)",
        "Aurora Web 1080",
        "The Web 480 Files",
        "CHARLOTTES WEB 480",
        "Aurora.720.2019.DVDRip",
        "Aurora 1080 VOSTFR",
        "Aurora - 1080 VOSTFR",
        "Aurora Full 720",
        "Aurora Small 480",
        "Aurora Complete 1080",
        "The.French.1080.Story.2020.BluRay.x264",
        "Aurora.2020.1080.mkv",
        "Aurora-GRP720-WEB-2023",
    ],
)
def test_title_number_is_not_a_resolution(raw):
    assert parse_title(raw).get("resolution") is None


@pytest.mark.parametrize(
    ("raw", "codec"),
    [
        ("Aurora 1964 Multi WEBrip 1080p AVCx264 AC3-GRP", "avc"),
        ("Aurora.2022.VOSTFR.DVDRip.AC3.5.1x264", "avc"),
        ("Aurora.2020.FRENCH.720p.HDTVx264-GRP", "avc"),
        ("Aurora.2018.1080p.WEB-DLH264-GRP", "avc"),
        ("Aurora.2019.MULTI.2160p.DV.HDRx265.EAC3-GRP", "hevc"),
        ("Aurora.2017.1080p.BluRay.TrueHD.Atmosx265-GRP", "hevc"),
        ("Aurora.2024.720p.DTSx265-GRP", "hevc"),
        ("Aurora.2022.2160p.WEB-DL.EAC3.HDR10x265-GRP", "hevc"),
        ("Aurora.2019.1080p.Blu-Rayx264-GRP", "avc"),
        ("Aurora.2019.1080p.UHD.BluRay.TrueHDx265-GRP", "hevc"),
        ("Aurora.2019.1080p.BluRay.FLACx264-GRP", "avc"),
        ("Aurora.2019.1080p.REMUXx264-GRP", "avc"),
        ("Aurora.2019.1080p.BluRay.xH264-GRP", "avc"),
        ("Aurora.2019.1080p.BluRay.HDLightx264-GRP", "avc"),
        ("Aurora.2020.720p.Xx264", "avc"),
        ("Aurora.S01.720p.WEB.x264H264-GRP", "avc"),
    ],
)
def test_codec_glued_to_the_marker_before_it_is_read(raw, codec):
    assert parse_title(raw)["codec"] == codec


def test_markers_glued_to_a_codec_are_read():
    parsed = parse_title("Aurora.2022.VOSTFR.DVDRip.AC3.5.1x264")
    assert parsed["quality"] == "DVDRip"
    assert parsed["audio"] == ["Dolby Digital"]
    assert parsed["channels"] == ["5.1"]
    assert parse_title("Aurora.Doc.French.HDTVx264")["quality"] == "HDTV"
    assert parse_title("Aurora.2021.720p.WEB-DLx264")["quality"] == "WEB-DL"
    assert parse_title("Aurora.2023.2160p.WEB.DV.HDRx265")["hdr"] == ["DV", "HDR"]


def test_name_ending_in_x264_is_not_a_codec():
    assert parse_title("Aurora.2018.1080p.Bluray.x264-EverX264")["group"] == "EverX264"
    for name in ("Foxx264", "Flightx264"):
        parsed = parse_title(f"{name}.2020.1080p")
        assert parsed["title"] == name
        assert parsed.get("codec") is None


@pytest.mark.parametrize(
    ("raw", "group"),
    [
        ("Aurora.2020.1080p.BluRay.x264.DTS-GRP", "GRP"),
        ("Aurora.2020.1080p.BluRay.DTS-GRP.mkv", "GRP"),
        ("Aurora.2020.1080p.BluRay.DTSx264-GRP", "GRP"),
        ("Aurora.2020.1080p.BluRay.x264.DTS-HD", None),
        ("Aurora.2020.1080p.BluRay.x264.DTS-MA", None),
        ("Aurora.2020.1080p.BluRay.x264.DTS-ES", None),
        ("Aurora.2020.1080p.BluRay.x264.DTS-HR", None),
        ("Aurora.2020.1080p.BluRay.x264.DTS-HRA", None),
    ],
)
def test_group_after_a_dts_marker_is_read(raw, group):
    parsed = parse_title(raw)
    assert parsed.get("group") == group
    assert parsed["audio"]


def test_channels_glued_to_dts_still_read_dts():
    parsed = parse_title("Aurora.2020.1080p.DTS7.1")
    assert parsed["audio"] == ["DTS Lossy"]
    assert parsed["episodes"] == []


@pytest.mark.parametrize(
    ("marker", "resolution"),
    [("1080p60", "1080p"), ("1080p50", "1080p"), ("720p25", "720p"), ("2160p120", "2160p")],
)
def test_frame_rate_after_the_resolution_is_not_an_episode(marker, resolution):
    parsed = parse_title(f"Aurora.S01.{marker}.hevc-GRP")
    assert parsed["resolution"] == resolution
    assert parsed["episodes"] == []


@pytest.mark.parametrize(
    ("marker", "expected"),
    [("VFB", "fr-BE"), ("vfb", "fr-BE"), ("VOQ", "fr-CA"), ("voq", "fr-CA"), ("VQ", "fr-CA")],
)
def test_explicit_belgian_and_quebec_french_versions(marker, expected):
    raw = f"Aurora.2024.{marker}.1080p.WEB-DL.x264.mkv"
    assert parse_title(raw)["audio_languages"] == [expected]
    assert parse(raw).audio_languages == [expected]


@pytest.mark.parametrize("title", ["The VQ Project", "A VOQ Story", "The FR2 Project"])
def test_french_version_markers_in_a_title_are_not_audio(title):
    raw = f"{title}.2024.1080p.WEB-DL.x264.mkv"
    assert parse_title(raw)["audio_languages"] == []
    assert parse(raw).audio_languages == []


def test_explicit_site_prefix_is_still_removed():
    parsed = parse_title("www.example.com - Aurora.2024.1080p.WEB-DL.x264.mkv")
    assert parsed["title"] == "Aurora"
    assert parsed["site"] == "www.example.com"


@pytest.mark.parametrize("raw", ["Rutracker.org", "BEST-TORRENTS.COM", "Ex-torrenty.org"])
def test_standalone_domain_is_still_a_site(raw):
    parsed = parse_title(raw)
    assert parsed["title"] == ""
    assert "site" in parsed


def test_zero_padded_absolute_episode_is_still_recognized():
    assert parse_title("0001.mkv")["episodes"] == [1]


def test_mixed_script_word_is_not_silently_shortened():
    raw = "АBullet.Train.2022.2160p.WEB-DL.x265-GRP"
    assert parse_title(raw)["title"] == "АBullet Train"


@pytest.mark.parametrize(
    ("raw", "title", "seasons", "episodes"),
    [
        ("NCIS Season 11 01.mp4", "NCIS", [11], [1]),
        ("Chernobyl E02 1 23 45.mp4", "Chernobyl", [], [2]),
        (
            "Watch Gary And His Demons Episode 10 - 0.00.07-0.11.02.mp4",
            "Watch Gary And His Demons",
            [],
            [10],
        ),
        (
            "Dragon Ball Z Movie - 09 - Bojack Unbound - 1080p BluRay x264 DTS 5.1 -DDR",
            "Dragon Ball Z Movie - 09 - Bojack Unbound",
            [],
            [],
        ),
    ],
)
def test_unmarked_numbers_do_not_override_explicit_structure(raw, title, seasons, episodes):
    data = parse_title(raw)
    assert data["title"] == title
    assert data["seasons"] == seasons
    assert data["episodes"] == episodes


@pytest.mark.parametrize(
    ("raw", "audio"),
    [
        ("Aurora.2022.2160p.BluRay.TrueHD.Atmos7.1.x265-GRP", ["Atmos", "TrueHD"]),
        ("Aurora.2022.2160p.WEB-DL.DDP7.1.H265-GRP", ["Dolby Digital Plus"]),
        ("Aurora.2022.1080p.BluRay.DTS-HD.MA7.1.x264-GRP", ["DTS-HD MA"]),
        ("Aurora.2022.1080i.BluRay.LPCM7.1.AVC", ["PCM"]),
    ],
)
def test_7_1_glued_to_its_audio_codec_is_read(raw, audio):
    parsed = parse_title(raw)
    assert parsed["channels"] == ["7.1"]
    assert parsed["audio"] == audio
    assert parsed["episodes"] == []


def test_number_ending_in_7_1_is_not_a_channel_layout():
    assert parse_title("Aurora.17.1.2020.1080p.WEB").get("channels") is None


@pytest.mark.parametrize(
    ("raw", "title", "date"),
    [
        ("Aurora 12 May 2024 1080p", "Aurora", "2024-05-12"),
        ("Aurora du 1er août 2024 720p", "Aurora", "2024-08-01"),
        ("Aurora vom 3.März.2023.GERMAN.720p", "Aurora", "2023-03-03"),
        ("Aurora 12 de mayo de 2024 1080p", "Aurora", "2024-05-12"),
        ("Aurora 12 maggio 2024 ITALIAN", "Aurora", "2024-05-12"),
        ("Aurora 1 de março de 2023 720p", "Aurora", "2023-03-01"),
        ("Aurora 5 oktober 2023 DUTCH", "Aurora", "2023-10-05"),
        ("Aurora.24-03-2021.1080p.WEB", "Aurora", "2021-03-24"),
        ("Аврора 12 марта 2020 WEBRip", "Аврора", "2020-03-12"),
        ("Aurora 5 maja 2023 PL 720p", "Aurora", "2023-05-05"),
        ("Аврора 5 травня 2023 720p", "Аврора", "2023-05-05"),
        ("Aurora 5 mars 2023 SWEDISH 720p", "Aurora", "2023-03-05"),
        ("Aurora 5 května 2023 CZECH 720p", "Aurora", "2023-05-05"),
        ("Aurora 5 toukokuuta 2023 FINNISH 720p", "Aurora", "2023-05-05"),
        ("Aurora 5 martie 2023 720p", "Aurora", "2023-03-05"),
        ("Aurora 15 MAYIS 2021 720p", "Aurora", "2021-05-15"),
        ("Aurora 15 mars 2031 FRENCH 720p", "Aurora", "2031-03-15"),
        ("Dragons.Den.2020.03.12.720p.HDTV", "Dragons Den", "2020-03-12"),
        ("Aurora.29&30.JUILLET.2019.HDTV.720p", "Aurora", "2019-07-30"),
        ("Aurora du 19 au 23 novembre 2018 720p", "Aurora", "2018-11-23"),
        ("Aurora - France 2-15-02-2020 720p", "Aurora - France 2", "2020-02-15"),
        ("Aurora.Best.of.28.11.2023.1080p.WEB", "Aurora Best of", "2023-11-28"),
    ],
)
def test_broadcast_dates_are_read_in_every_language(raw, title, date):
    data = parse_title(raw)
    assert data["title"] == title
    assert data["date"] == date
    assert data["episodes"] == []


@pytest.mark.parametrize(
    ("raw", "title", "year"),
    [
        ("Class.of.1984.1982.1080p.BluRay.x264-GRP", "Class of 1984", 1982),
        ("The.Stalker.1979.1080p.BluRay.x264-GRP", "The Stalker", 1979),
        ("Blade.Runner.2049.2017.1080p.BluRay.x264-GRP", "Blade Runner 2049", 2017),
        ("Attack of 13 November 2015 The Inquiry 2025 1080p WEB", None, 2025),
        ("Aurora.2030.S02.1080p.WEB.H264-GRP", "Aurora", 2030),
        ("15.août.2001.TRUEFRENCH.DVDRip.x264-GRP", "15 août", 2001),
        ("22.July.2018.1080p.WEB.H264-GRP", "22 July", 2018),
        ("Un.22.Juillet.2018.1080p.WEB.H264-GRP", "Un 22 Juillet", 2018),
        ("[RMC HD] 22 juillet 2018 1080p WEB", "22 juillet", 2018),
    ],
)
def test_the_release_year_is_told_from_a_year_of_the_title(raw, title, year):
    data = parse_title(raw)
    assert data["year"] == year
    assert title is None or data["title"] == title
    assert data["episodes"] == []


@pytest.mark.parametrize(
    ("raw", "seasons", "episodes"),
    [
        ("Aurora Season 2 - 10 [1080p]", [2], [10]),
        ("Aurora 2nd Season - 01 ~ 03 [720p]", [2], [1, 2, 3]),
        ("Aurora Second Season 1080p WEB", [2], []),
        ("Aurora Zweite Staffel German 1080p", [2], []),
        ("Aurora Terza Stagione ITALIAN 720p", [3], []),
        ("Aurora Season 1 - 3 + Extras [480p]", [1, 2, 3], []),
        ("Aurora Seasons 1 - 3 1080p", [1, 2, 3], []),
        ("Aurora Saisons 1 à 3 FRENCH", [1, 2, 3], []),
        ("Aurora Staffel 1 bis 3 German 1080p", [1, 2, 3], []),
        ("Aurora Temporadas 1 y 2 SPANISH", [1, 2], []),
        ("Aurora Seizoen 1 tot 3 DUTCH", [1, 2, 3], []),
        ("Aurora Episode 1 - 3 [1080p]", [], [1, 2, 3]),
        ("Aurora.S01.E01.A.E03.FRENCH", [1], [1, 2, 3]),
        ("Aurora Folgen 1 bis 3 German 720p", [], [1, 2, 3]),
        ("Aurora Capítulos 1 al 3 SPANISH", [], [1, 2, 3]),
        ("Aurora - S01 E15 - 459 (1080p)", [1], [15]),
        ("Aurora SAISONS 1 À 3 FRENCH", [1, 2, 3], []),
        ("Aurora Saison 1 (E01 à 03) FRENCH", [1], [1, 2, 3]),
        ("Aurora Folge 1 und Folge 2 German 720p", [], [1, 2]),
        ("Aurora Episodes 1-2-3-DVDRip", [], [1, 2, 3]),
        ("Aurora 6 saisons 78 épisodes FRENCH", [], []),
        ("Sofia the First Season 2 1080p", [2], []),
        ("Aurora 2nd Season 05 1080p", [2], [5]),
        ("Alarm.fuer.Cobra.11.Staffel.5.German.720p", [5], []),
        ("Aurora 1ère saison FRENCH", [1], []),
        ("Aurora Temporada 2 Capítulo 5 SPANISH", [2], [5]),
        ("Aurora Sezon 2 Odcinek 5 PL 1080p", [2], [5]),
        ("Aurora Säsong 1-3 SWEDISH 1080p", [1, 2, 3], []),
        ("Aurora Säsong 1 och 2 SWEDISH 1080p", [1, 2], []),
        ("Aurora Sæson 1 til 3 DANISH 1080p", [1, 2, 3], []),
        ("Aurora 2. sesong 5. episode NORWEGIAN 1080p", [2], [5]),
        ("Aurora 2 säsong 5 avsnitt SWEDISH 1080p", [2], [5]),
        ("Aurora 2. Sezon 5. Bölüm 1080p", [2], [5]),
        ("Aurora 2.Sezon 5.Bölüm 1080p", [2], [5]),
        ("Aurora 2. Staffel 5. Folge German 720p", [2], [5]),
        ("Aurora 2.Staffel 5.Folge German 720p", [2], [5]),
        ("Aurora S03E04 44. Folge German 720p", [3], [4]),
        ("Aurora 3x04 44. Folge German 720p", [3], [4]),
        ("Aurora 2. Sezon 14-16. Bölüm 1080p", [2], [14, 15, 16]),
        ("Aurora 3rd Season 2nd Part 1080p", [3], []),
        ("Aurora 2nd Season 5th Episode 1080p", [2], []),
        ("Aurora première saison 6 épisodes FRENCH", [1], []),
        ("Sofia the First Season 2 Episode 5 1080p", [2], [5]),
        ("Aurora Sezon 7 1080p", [7], []),
        ("Aurora S01E01.E02.et.E03.FRENCH.720p", [1], [1, 2, 3]),
        ("Naruto Season 7 1080p", [7], []),
        ("Naruto - 220 [1080p]", [], [220]),
    ],
)
def test_season_and_episode_ranges_are_read_in_every_language(raw, seasons, episodes):
    data = parse_title(raw)
    assert data["seasons"] == seasons
    assert data["episodes"] == episodes


def test_a_year_of_the_title_repeated_at_the_end_hides_no_marker():
    data = parse_title("Paris.Police.1905.S01.SDR.2160p.WEB.H265-GRP (Paris Police 1905)")
    assert data["title"] == "Paris Police 1905"
    assert data["hdr"] == ["SDR"]
    assert "year" not in data


@pytest.mark.parametrize(
    "raw",
    ["Aurora (12 episodes) DVDRip", "Aurora 12 Folgen German DVDRip", "Aurora 12 épisodes DVDRip"],
)
def test_a_count_of_episodes_is_a_whole_work_not_an_episode(raw):
    data = parse_title(raw)
    assert data["episodes"] == []
    assert data["complete"] is True


def test_a_network_tag_is_a_whole_word():
    assert parse_title("NFL.2024.Week.1.Ravens.Chiefs.1080p.WEB")["title"] == "NFL"
    assert parse_title("Aurora.2022.1080p.NF.WEB-DL.x264-GRP")["network"] == "Netflix"


def test_a_word_ending_after_an_accented_letter_holds_no_episode_marker():
    assert parse_title("La Mariée 1-2 FRENCH DVDRip")["title"] == "La Mariée"


def test_a_long_list_of_episodes_is_read_to_its_end():
    raw = "Aurora E" + " & ".join(str(number) for number in range(1, 41)) + " Bonus"
    assert parse_title(raw)["episodes"] == list(range(1, 41))
