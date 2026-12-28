"""Regression & contract tests for ETS Full Audio timelines and timestamps invariants.

Pure Python 3.12 standard library (zero external dependencies).
Works both locally (with full ETS MP3 tracks under toeic_plan/ets_audio/) and in CI
environments where large .mp3 binaries are absent (via temporary fake-MP3 fixtures).
Never mutates production data files.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import shutil
import tempfile
import threading
import unittest
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from toeic_web import analytics, audio_bank, parser
from toeic_web.parser import PLAN_DIR
from toeic_web.server import create_server

_TIMESTAMPS_PATH = PLAN_DIR / "ets_audio" / "timestamps.json"
_SAMPLE_MP3_BYTES = b"ID3\x03\x00\x00\x00\x00\x00\x00" + (b"\xff\xfb\x90\x00" * 2048)

_CORE_FIXTURE_PACKS = (
    "ets2023_t01_listening.json",
    "ets2021_t01_part2.json",
    "ets2021_t01_part34.json",
    "ets2023_t01_reading.json",
)


def _get_header(headers: dict[str, str], name: str) -> str | None:
    target = name.lower()
    for key, value in headers.items():
        if key.lower() == target:
            return value
    return None


def _load_raw_timestamps() -> dict[str, Any]:
    return json.loads(_TIMESTAMPS_PATH.read_text(encoding="utf-8"))


def _has_real_ets_mp3s(track_files: list[str] | None = None) -> bool:
    ets_dir = PLAN_DIR / "ets_audio"
    if not ets_dir.is_dir():
        return False
    if track_files is None:
        raw = _load_raw_timestamps()
        tracks = raw.get("tracks") or {}
        track_files = [str(meta.get("file") or "") for meta in tracks.values()]
    return bool(track_files) and all(bool(fn) and (ets_dir / fn).is_file() for fn in track_files)


@contextlib.contextmanager
def _build_temp_plan_dir(
    *,
    pack_filenames: tuple[str, ...] = _CORE_FIXTURE_PACKS,
    include_fake_mp3s: bool = True,
) -> Iterator[Path]:
    """Create an isolated temp plan_dir with copied JSON packs, timestamps, and optional fake MP3s."""
    with tempfile.TemporaryDirectory(prefix="toeic_audio_full_") as tmp:
        tmp_plan = Path(tmp)
        packs_dir = tmp_plan / "packs"
        ets_dir = tmp_plan / "ets_audio"
        packs_dir.mkdir(parents=True)
        ets_dir.mkdir(parents=True)

        for fname in pack_filenames:
            shutil.copy2(PLAN_DIR / "packs" / fname, packs_dir / fname)

        shutil.copy2(_TIMESTAMPS_PATH, ets_dir / "timestamps.json")

        if include_fake_mp3s:
            raw_ts = _load_raw_timestamps()
            for meta in (raw_ts.get("tracks") or {}).values():
                mp3_name = str(meta.get("file") or "")
                if mp3_name.endswith(".mp3"):
                    (ets_dir / mp3_name).write_bytes(_SAMPLE_MP3_BYTES)

        yield tmp_plan


@contextlib.contextmanager
def _audio_plan_dir(
    *,
    required_mp3s: list[str] | None = None,
    force_ci_fixture: bool = False,
) -> Iterator[Path]:
    """Yield real PLAN_DIR when required ETS MP3s exist locally, else a CI temp fixture."""
    if not force_ci_fixture and _has_real_ets_mp3s(required_mp3s):
        yield PLAN_DIR
        return
    with _build_temp_plan_dir(include_fake_mp3s=True) as tmp_plan:
        yield tmp_plan


class TestAudioFull(unittest.TestCase):
    """Invariants for ETS timestamps.json, continuous Full Audio timelines, Quick Drills, and HTTP API."""

    def _assert_mp3_continuous_invariants(
        self,
        full_audio: dict[str, Any],
        *,
        expected_scope: str | None = None,
        expected_spans: int | None = None,
        expected_cues: int | None = None,
        expected_has_directions: bool | None = None,
        expected_skipped_gaps: int | None = None,
        expected_is_quick_drill: bool | None = None,
    ) -> None:
        self.assertIsInstance(full_audio, dict)
        self.assertEqual(full_audio.get("mode"), "mp3_continuous")
        self.assertNotIn("segments", full_audio, "Full Audio must never include AI/TTS segments")

        if expected_scope is not None:
            self.assertEqual(full_audio.get("scope_kind"), expected_scope)
        if expected_is_quick_drill is not None:
            self.assertIs(full_audio.get("is_quick_drill"), expected_is_quick_drill)
        if expected_has_directions is not None:
            self.assertIs(full_audio.get("has_directions"), expected_has_directions)
        if expected_skipped_gaps is not None:
            self.assertEqual(full_audio.get("skipped_gap_count"), expected_skipped_gaps)

        spans = full_audio.get("spans")
        cues = full_audio.get("cues")
        self.assertIsInstance(spans, list)
        self.assertIsInstance(cues, list)
        self.assertGreater(len(spans), 0)
        self.assertGreater(len(cues), 0)

        if expected_spans is not None:
            self.assertEqual(len(spans), expected_spans)
        if expected_cues is not None:
            self.assertEqual(len(cues), expected_cues)

        total_dur = float(full_audio["total_duration_sec"])
        total_with_dir = float(full_audio["total_duration_with_directions_sec"])
        self.assertGreater(total_dur, 0.0)
        self.assertGreaterEqual(total_with_dir, total_dur)

        if full_audio.get("has_directions"):
            self.assertGreater(total_with_dir, total_dur)
            dir_start = spans[0].get("directions_start_sec")
            self.assertIsInstance(dir_start, (int, float))
            self.assertGreaterEqual(float(dir_start), 0.0)
            self.assertLess(float(dir_start), float(spans[0]["start_sec"]))

        # Verify span boundaries and contiguous timeline layout
        prev_tl_end = 0.0
        for idx, sp in enumerate(spans):
            mp3_url = str(sp.get("mp3_url") or "")
            self.assertTrue(
                mp3_url.startswith("/api/audio/ets/") and mp3_url.endswith(".mp3"),
                f"Unexpected span mp3_url at index {idx}: {mp3_url!r}",
            )
            self.assertGreater(float(sp["end_sec"]), float(sp["start_sec"]))
            tl_start = float(sp["timeline_start_sec"])
            tl_end = float(sp["timeline_end_sec"])
            self.assertAlmostEqual(tl_start, prev_tl_end, places=2)
            self.assertGreater(tl_end, tl_start)
            prev_tl_end = tl_end

        self.assertAlmostEqual(total_dur, prev_tl_end, places=2)

        # Verify cue bounds inside their parent span and strictly monotonic timeline_start_sec
        prev_cue_tl_start: float | None = None
        for idx, cue in enumerate(cues):
            self.assertEqual(cue.get("index"), idx)
            sp_idx = cue.get("span_index")
            self.assertIsInstance(sp_idx, int)
            self.assertGreaterEqual(sp_idx, 0)
            self.assertLess(sp_idx, len(spans))
            sp = spans[sp_idx]

            t_start = float(cue["track_start_sec"])
            t_end = float(cue["track_end_sec"])
            self.assertGreater(t_end, t_start)
            self.assertGreaterEqual(t_start, float(sp["start_sec"]))
            self.assertLessEqual(t_end, float(sp["end_sec"]))
            self.assertEqual(cue.get("track_id"), sp.get("track_id"))

            tl_start = float(cue["timeline_start_sec"])
            tl_end = float(cue["timeline_end_sec"])
            self.assertGreater(tl_end, tl_start)
            self.assertGreaterEqual(tl_start, float(sp["timeline_start_sec"]))
            self.assertLessEqual(tl_end, float(sp["timeline_end_sec"]) + 0.02)

            if prev_cue_tl_start is not None:
                self.assertGreater(
                    tl_start,
                    prev_cue_tl_start,
                    f"Cue timeline_start_sec not monotonically increasing at cue {idx}: "
                    f"{prev_cue_tl_start} -> {tl_start}",
                )
            prev_cue_tl_start = tl_start

    def test_timestamps_invariants_across_all_25_tracks(self) -> None:
        self.assertTrue(_TIMESTAMPS_PATH.is_file(), f"Missing {_TIMESTAMPS_PATH}")
        raw = _load_raw_timestamps()

        tracks = raw.get("tracks")
        by_qid = raw.get("by_qid")
        by_group = raw.get("by_group")
        self.assertIsInstance(tracks, dict)
        self.assertIsInstance(by_qid, dict)
        self.assertIsInstance(by_group, dict)

        # 1. All 25 tracks exist with valid metadata and part_directions dict
        self.assertEqual(len(tracks), 25, f"Expected 25 ETS tracks, got {len(tracks)}")
        for tid, meta in tracks.items():
            with self.subTest(track_id=tid):
                self.assertIsInstance(meta, dict)
                self.assertTrue(str(meta.get("file") or "").endswith(".mp3"))
                self.assertGreater(float(meta.get("duration_sec") or 0.0), 0.0)
                self.assertIn("part_directions", meta, f"Track {tid} missing part_directions")
                self.assertIsInstance(meta["part_directions"], dict)

        # Group Part 2 questions and Part 3/4 groups by track_id and record first start per Part
        p2_by_track: dict[str, list[tuple[int, str, dict[str, Any]]]] = defaultdict(list)
        grp_by_track: dict[str, list[tuple[int, str, dict[str, Any]]]] = defaultdict(list)
        first_start_by_track_part: dict[str, dict[str, float]] = defaultdict(dict)

        # 2. Validate every Part 2 question duration (>= 11.5s), confidence (>= 0.50), and bounds
        self.assertGreater(len(by_qid), 0)
        for qid, entry in by_qid.items():
            tid = str(entry.get("track_id") or "")
            self.assertIn(tid, tracks, f"{qid} references unknown track {tid!r}")
            start_sec = float(entry["start_sec"])
            end_sec = float(entry["end_sec"])
            conf = float(entry.get("confidence") or 0.0)
            dur = end_sec - start_sec
            track_dur = float(tracks[tid]["duration_sec"])

            self.assertGreaterEqual(start_sec, 0.0, f"{qid} has negative start_sec")
            self.assertLessEqual(end_sec, track_dur, f"{qid} exceeds track duration {track_dur}")
            self.assertGreaterEqual(
                dur,
                11.5,
                f"Part 2 {qid} on {tid} clipped too short ({dur:.2f}s < 11.5s)",
            )
            self.assertGreaterEqual(
                conf,
                0.50,
                f"Part 2 {qid} on {tid} has low confidence ({conf:.3f} < 0.50)",
            )

            q_num = int(entry["q_num"])
            part = str(entry.get("part") or "Part 2")
            p2_by_track[tid].append((q_num, qid, entry))
            prev_min = first_start_by_track_part[tid].get(part)
            if prev_min is None or start_sec < prev_min:
                first_start_by_track_part[tid][part] = start_sec

        # 3. Validate every Part 3/4 group duration (>= 45.0s), dialogue nesting, and confidence (>= 0.50)
        self.assertGreater(len(by_group), 0)
        for gkey, entry in by_group.items():
            tid = str(entry.get("track_id") or "")
            self.assertIn(tid, tracks, f"{gkey} references unknown track {tid!r}")
            start_sec = float(entry["start_sec"])
            dlg_start = float(entry["dialogue_start_sec"])
            dlg_end = float(entry["dialogue_end_sec"])
            end_sec = float(entry["end_sec"])
            conf = float(entry.get("confidence") or 0.0)
            dur = end_sec - start_sec
            track_dur = float(tracks[tid]["duration_sec"])

            self.assertGreaterEqual(start_sec, 0.0, f"{gkey} has negative start_sec")
            self.assertLessEqual(end_sec, track_dur, f"{gkey} exceeds track duration {track_dur}")
            self.assertGreaterEqual(
                dur,
                45.0,
                f"Group {gkey} on {tid} truncated too short ({dur:.2f}s < 45.0s)",
            )
            self.assertLessEqual(
                start_sec,
                dlg_start,
                f"Group {gkey}: start_sec ({start_sec}) > dialogue_start_sec ({dlg_start})",
            )
            self.assertLessEqual(
                dlg_start,
                dlg_end,
                f"Group {gkey}: dialogue_start_sec ({dlg_start}) > dialogue_end_sec ({dlg_end})",
            )
            self.assertLessEqual(
                dlg_end,
                end_sec,
                f"Group {gkey}: dialogue_end_sec ({dlg_end}) > end_sec ({end_sec})",
            )
            self.assertGreaterEqual(
                conf,
                0.50,
                f"Group {gkey} on {tid} has low confidence ({conf:.3f} < 0.50)",
            )

            q_nums = entry["q_nums"]
            self.assertIsInstance(q_nums, list)
            self.assertGreater(len(q_nums), 0)
            part = str(entry.get("part") or "")
            self.assertIn(part, {"Part 3", "Part 4"})
            grp_by_track[tid].append((int(q_nums[0]), gkey, entry))
            prev_min = first_start_by_track_part[tid].get(part)
            if prev_min is None or start_sec < prev_min:
                first_start_by_track_part[tid][part] = start_sec

        # 4. Verify part_directions values (when present: numeric >= 0 and < first question of that Part)
        for tid, meta in tracks.items():
            part_dirs = meta["part_directions"]
            for part_name, dir_sec in part_dirs.items():
                with self.subTest(track_id=tid, part=part_name):
                    self.assertIn(part_name, {"Part 2", "Part 3", "Part 4"})
                    self.assertIsInstance(dir_sec, (int, float))
                    self.assertNotIsInstance(dir_sec, bool)
                    self.assertGreaterEqual(float(dir_sec), 0.0)
                    first_q_start = first_start_by_track_part[tid].get(part_name)
                    if first_q_start is not None:
                        self.assertLess(
                            float(dir_sec),
                            first_q_start,
                            f"{tid} {part_name} directions ({dir_sec}s) must precede first question ({first_q_start}s)",
                        )

        # 5. Verify ZERO overlaps within every track for Part 2 and for Part 3/4
        for tid, items in p2_by_track.items():
            items.sort(key=lambda row: row[0])
            for idx in range(1, len(items)):
                prev_num, prev_qid, prev_e = items[idx - 1]
                cur_num, cur_qid, cur_e = items[idx]
                self.assertLessEqual(
                    float(prev_e["end_sec"]),
                    float(cur_e["start_sec"]),
                    f"Part 2 overlap on {tid}: {prev_qid} (Q{prev_num}, end={prev_e['end_sec']}) "
                    f"> {cur_qid} (Q{cur_num}, start={cur_e['start_sec']})",
                )

        for tid, items in grp_by_track.items():
            items.sort(key=lambda row: row[0])
            for idx in range(1, len(items)):
                prev_num, prev_key, prev_e = items[idx - 1]
                cur_num, cur_key, cur_e = items[idx]
                self.assertLessEqual(
                    float(prev_e["end_sec"]),
                    float(cur_e["start_sec"]),
                    f"Part 3/4 overlap on {tid}: {prev_key} (Q{prev_num}, end={prev_e['end_sec']}) "
                    f"> {cur_key} (Q{cur_num}, start={cur_e['start_sec']})",
                )

        # 6. Spot-check previously broken / clipped / truncated entries
        q15 = by_qid["ETS23_T10_Q015"]
        self.assertGreaterEqual(float(q15["end_sec"]) - float(q15["start_sec"]), 15.0)
        self.assertGreaterEqual(float(q15["confidence"]), 0.50)

        for gkey in (
            "ets2021_t01_part34:ETS21_T01_Q071",
            "ets2021_t05_part34:ETS21_T05_Q035",
            "ets2023_t01_listening:ETS23_T01_Q044",
            "ets2023_t08_listening:ETS23_T08_Q095",
            "ets2023_t08_listening:ETS23_T08_Q098",
        ):
            with self.subTest(spot_check=gkey):
                self.assertIn(gkey, by_group)
                entry = by_group[gkey]
                dur = float(entry["end_sec"]) - float(entry["start_sec"])
                self.assertGreaterEqual(dur, 65.0, f"{gkey} duration regressed to {dur:.2f}s")
                self.assertLess(float(entry["start_sec"]), float(entry["dialogue_start_sec"]))
                self.assertLess(float(entry["dialogue_start_sec"]), float(entry["dialogue_end_sec"]))
                self.assertLess(float(entry["dialogue_end_sec"]), float(entry["end_sec"]))
                self.assertGreaterEqual(float(entry["confidence"]), 0.50)

        # Adjacent fixed Part 4 groups on ets2023_t08 must remain strictly non-overlapping
        self.assertLessEqual(
            float(by_group["ets2023_t08_listening:ETS23_T08_Q095"]["end_sec"]),
            float(by_group["ets2023_t08_listening:ETS23_T08_Q098"]["start_sec"]),
        )

    def test_pack_and_section_full_audio_payloads(self) -> None:
        # Exercise real local MP3s when present (or fake-MP3 CI fixture when absent)
        with _audio_plan_dir(required_mp3s=["ets2023_t01.mp3", "ets2021_t01.mp3"]) as active_plan_dir:
            # 1. ETS 2023 Test 01 Listening (Part 2-4, missing Q65-67 in Part 3)
            pack_23 = parser.load_pack("ets2023_t01_listening", active_plan_dir)
            audio_bank.attach_audio_to_pack(pack_23, active_plan_dir)

            pack_fa = pack_23.get("full_audio")
            self.assertIsNotNone(pack_fa)
            self._assert_mp3_continuous_invariants(
                pack_fa,
                expected_scope="full_listening",
                expected_spans=2,
                expected_cues=47,
                expected_has_directions=True,
                expected_skipped_gaps=1,
                expected_is_quick_drill=False,
            )
            self.assertEqual(pack_fa["parts"], ["Part 2", "Part 3", "Part 4"])

            sections_23 = pack_23["sections"]
            self.assertEqual(len(sections_23), 3)

            # Section 0: Part 2 (25 questions, single uncut span + directions)
            sec0_fa = sections_23[0]["full_audio"]
            self._assert_mp3_continuous_invariants(
                sec0_fa,
                expected_scope="part2_only",
                expected_spans=1,
                expected_cues=25,
                expected_has_directions=True,
                expected_skipped_gaps=0,
                expected_is_quick_drill=False,
            )
            self.assertEqual(sec0_fa["cues"][0]["q_nums"], [7])
            self.assertEqual(sec0_fa["cues"][-1]["q_nums"], [31])

            # Section 1: Part 3 (missing Q65-67 -> cleanly splits into 2 spans, skipped_gap_count == 1)
            sec1_fa = sections_23[1]["full_audio"]
            self._assert_mp3_continuous_invariants(
                sec1_fa,
                expected_scope="part34_continuous",
                expected_spans=2,
                expected_cues=12,
                expected_has_directions=True,
                expected_skipped_gaps=1,
                expected_is_quick_drill=False,
            )
            span0_cues = [c for c in sec1_fa["cues"] if c["span_index"] == 0]
            span1_cues = [c for c in sec1_fa["cues"] if c["span_index"] == 1]
            self.assertEqual(span0_cues[0]["q_nums"], [32, 33, 34])
            self.assertEqual(span0_cues[-1]["q_nums"], [62, 63, 64])
            self.assertEqual(span1_cues[0]["q_nums"], [68, 69, 70])
            self.assertEqual(len(span1_cues), 1)

            # Section 2: Part 4 (Q71-100, single uncut span, 10 cues, directions included)
            sec2_fa = sections_23[2]["full_audio"]
            self._assert_mp3_continuous_invariants(
                sec2_fa,
                expected_scope="part34_continuous",
                expected_spans=1,
                expected_cues=10,
                expected_has_directions=True,
                expected_skipped_gaps=0,
                expected_is_quick_drill=False,
            )
            self.assertEqual(sec2_fa["cues"][0]["q_nums"], [71, 72, 73])
            self.assertEqual(sec2_fa["cues"][-1]["q_nums"], [98, 99, 100])
            self.assertGreater(
                sec2_fa["total_duration_with_directions_sec"],
                sec2_fa["total_duration_sec"],
            )

            # 2. ETS 2021 Test 01 Part 2 only
            pack_21_p2 = parser.load_pack("ets2021_t01_part2", active_plan_dir)
            audio_bank.attach_audio_to_pack(pack_21_p2, active_plan_dir)
            self._assert_mp3_continuous_invariants(
                pack_21_p2["full_audio"],
                expected_scope="part2_only",
                expected_spans=1,
                expected_cues=25,
                expected_has_directions=True,
                expected_skipped_gaps=0,
                expected_is_quick_drill=False,
            )
            self._assert_mp3_continuous_invariants(
                pack_21_p2["sections"][0]["full_audio"],
                expected_scope="part2_only",
                expected_spans=1,
                expected_cues=25,
                expected_has_directions=True,
                expected_skipped_gaps=0,
                expected_is_quick_drill=False,
            )

            # 3. ETS 2021 Test 01 Part 3-4 (continuous across Part 3 -> Part 4 with fixed Q71 tail)
            pack_21_p34 = parser.load_pack("ets2021_t01_part34", active_plan_dir)
            audio_bank.attach_audio_to_pack(pack_21_p34, active_plan_dir)
            self._assert_mp3_continuous_invariants(
                pack_21_p34["full_audio"],
                expected_scope="part34_continuous",
                expected_spans=1,
                expected_cues=17,
                expected_has_directions=True,
                expected_skipped_gaps=0,
                expected_is_quick_drill=False,
            )
            self._assert_mp3_continuous_invariants(
                pack_21_p34["sections"][0]["full_audio"],
                expected_scope="part34_continuous",
                expected_spans=1,
                expected_cues=13,
                expected_has_directions=True,
                expected_skipped_gaps=0,
                expected_is_quick_drill=False,
            )
            self._assert_mp3_continuous_invariants(
                pack_21_p34["sections"][1]["full_audio"],
                expected_scope="part34_continuous",
                expected_spans=1,
                expected_cues=4,
                expected_has_directions=True,
                expected_skipped_gaps=0,
                expected_is_quick_drill=False,
            )

            # 4. Reading pack must have NO full_audio on pack or any section
            pack_reading = parser.load_pack("ets2023_t01_reading", active_plan_dir)
            audio_bank.attach_audio_to_pack(pack_reading, active_plan_dir)
            self.assertNotIn("full_audio", pack_reading)
            for sec in pack_reading["sections"]:
                self.assertNotIn("full_audio", sec)

        # 5. Missing-MP3 fallback on isolated temp plan_dir without any .mp3 files (zero AI TTS)
        with _build_temp_plan_dir(
            pack_filenames=("ets2023_t01_listening.json",),
            include_fake_mp3s=False,
        ) as missing_plan_dir:
            pack_missing = parser.load_pack("ets2023_t01_listening", missing_plan_dir)
            audio_bank.attach_audio_to_pack(pack_missing, missing_plan_dir)

            fa_missing = pack_missing.get("full_audio")
            self.assertIsInstance(fa_missing, dict)
            self.assertEqual(fa_missing["mode"], "ets_audio_missing")
            self.assertEqual(fa_missing["scope_kind"], "full_listening")
            self.assertEqual(fa_missing["spans"], [])
            self.assertEqual(fa_missing["cues"], [])
            self.assertEqual(fa_missing["total_duration_sec"], 0.0)
            self.assertEqual(fa_missing["total_duration_with_directions_sec"], 0.0)
            self.assertIs(fa_missing["has_directions"], False)
            self.assertNotIn("segments", fa_missing)

            for sec in pack_missing["sections"]:
                sec_fa = sec.get("full_audio")
                self.assertIsInstance(sec_fa, dict)
                self.assertEqual(sec_fa["mode"], "ets_audio_missing")
                self.assertEqual(sec_fa["spans"], [])
                self.assertEqual(sec_fa["cues"], [])
                self.assertNotIn("segments", sec_fa)
                for q in sec["questions"]:
                    if "audio" in q:
                        self.assertEqual(q["audio"]["mode"], "ets_audio_missing")
                        self.assertNotIn("segments", q["audio"])

    def test_quick_drill_full_audio_modes(self) -> None:
        with _audio_plan_dir() as active_plan_dir, tempfile.TemporaryDirectory(
            prefix="toeic_qd_audio_"
        ) as state_tmp:
            tmp_root = Path(state_tmp)
            err_log = tmp_root / "error_log.json"
            err_log.write_text('{"errors": []}', encoding="utf-8")
            history_path = tmp_root / "study_history.json"

            # Part 2 Quick Drill (5 questions -> part2_only, 5 cues)
            qd_p2 = analytics.generate_quick_drill(
                part="Part 2",
                count=5,
                seed=42,
                plan_dir=active_plan_dir,
                history_path=history_path,
                error_log_path=err_log,
            )
            self.assertEqual(qd_p2["question_count"], 5)
            self.assertIn("full_audio", qd_p2)
            self._assert_mp3_continuous_invariants(
                qd_p2["full_audio"],
                expected_scope="part2_only",
                expected_spans=5,
                expected_cues=5,
                expected_has_directions=False,
                expected_skipped_gaps=0,
                expected_is_quick_drill=True,
            )

            # Part 3 Quick Drill (2 conversation groups -> part34_continuous, 2 cues)
            qd_p3 = analytics.generate_quick_drill(
                part="Part 3",
                count=2,
                seed=42,
                plan_dir=active_plan_dir,
                history_path=history_path,
                error_log_path=err_log,
            )
            self.assertEqual(qd_p3["group_count"], 2)
            self.assertIn("full_audio", qd_p3)
            self._assert_mp3_continuous_invariants(
                qd_p3["full_audio"],
                expected_scope="part34_continuous",
                expected_spans=2,
                expected_cues=2,
                expected_has_directions=False,
                expected_skipped_gaps=0,
                expected_is_quick_drill=True,
            )

            # Part 4 Quick Drill (2 talk groups -> part34_continuous, 2 cues)
            qd_p4 = analytics.generate_quick_drill(
                part="Part 4",
                count=2,
                seed=42,
                plan_dir=active_plan_dir,
                history_path=history_path,
                error_log_path=err_log,
            )
            self.assertEqual(qd_p4["group_count"], 2)
            self.assertIn("full_audio", qd_p4)
            self._assert_mp3_continuous_invariants(
                qd_p4["full_audio"],
                expected_scope="part34_continuous",
                expected_spans=2,
                expected_cues=2,
                expected_has_directions=False,
                expected_skipped_gaps=0,
                expected_is_quick_drill=True,
            )

            # Mixed Listening 10-min Quick Drill -> full_audio attached, is_quick_drill=True, has_directions=False
            qd_list = analytics.generate_quick_drill(
                mode="listening",
                duration_minutes=10,
                seed=42,
                plan_dir=active_plan_dir,
                history_path=history_path,
                error_log_path=err_log,
            )
            self.assertIn("full_audio", qd_list)
            self._assert_mp3_continuous_invariants(
                qd_list["full_audio"],
                expected_scope="full_listening",
                expected_has_directions=False,
                expected_skipped_gaps=0,
                expected_is_quick_drill=True,
            )
            self.assertEqual(
                len(qd_list["full_audio"]["spans"]),
                len(qd_list["full_audio"]["cues"]),
            )

            # Part 5 Reading Quick Drill -> must have NO full_audio key
            qd_p5 = analytics.generate_quick_drill(
                part="Part 5",
                count=5,
                seed=42,
                plan_dir=active_plan_dir,
                history_path=history_path,
                error_log_path=err_log,
            )
            self.assertEqual(qd_p5["question_count"], 5)
            self.assertNotIn("full_audio", qd_p5)

    def test_http_api_returns_full_audio_on_pack_and_quick_drill(self) -> None:
        with _audio_plan_dir() as active_plan_dir, tempfile.TemporaryDirectory(
            prefix="toeic_http_audio_"
        ) as state_tmp:
            tmp_root = Path(state_tmp)
            err_log = tmp_root / "error_log.json"
            err_log.write_text('{"errors": []}', encoding="utf-8")
            history_path = tmp_root / "study_history.json"
            vocab_path = tmp_root / "vocab_data.json"

            httpd = create_server(
                host="127.0.0.1",
                port=0,
                plan_dir=active_plan_dir,
                error_log_path=err_log,
                history_path=history_path,
                vocab_path=vocab_path,
            )
            host, port = httpd.server_address[:2]
            thread = threading.Thread(
                target=httpd.serve_forever,
                kwargs={"poll_interval": 0.05},
                daemon=True,
            )
            thread.start()

            def _request(
                path: str,
                *,
                method: str = "GET",
                body: dict[str, Any] | None = None,
            ) -> tuple[int, dict[str, str], bytes]:
                conn = http.client.HTTPConnection(host, port, timeout=15)
                try:
                    headers: dict[str, str] = {}
                    raw_body: bytes | None = None
                    if body is not None:
                        raw_body = json.dumps(body).encode("utf-8")
                        headers["Content-Type"] = "application/json; charset=utf-8"
                        headers["Content-Length"] = str(len(raw_body))
                    conn.request(method, path, body=raw_body, headers=headers)
                    resp = conn.getresponse()
                    return resp.status, dict(resp.getheaders()), resp.read()
                finally:
                    conn.close()

            try:
                # GET /api/packs/ets2023_t01_listening
                st_pack, _, body_pack = _request("/api/packs/ets2023_t01_listening")
                self.assertEqual(st_pack, 200)
                pack_data = json.loads(body_pack.decode("utf-8"))

                self.assertIn("full_audio", pack_data)
                self._assert_mp3_continuous_invariants(
                    pack_data["full_audio"],
                    expected_scope="full_listening",
                    expected_spans=2,
                    expected_cues=47,
                    expected_has_directions=True,
                    expected_skipped_gaps=1,
                    expected_is_quick_drill=False,
                )
                self.assertEqual(pack_data["sections"][0]["full_audio"]["scope_kind"], "part2_only")
                self.assertEqual(
                    pack_data["sections"][1]["full_audio"]["scope_kind"], "part34_continuous"
                )
                self.assertEqual(
                    pack_data["sections"][2]["full_audio"]["scope_kind"], "part34_continuous"
                )

                # Verify emitted span mp3_url is directly streamable with HTTP Range support
                span_url = pack_data["full_audio"]["spans"][0]["mp3_url"]
                st_head, hdr_head, body_head = _request(span_url, method="HEAD")
                self.assertEqual(st_head, 200)
                self.assertEqual(_get_header(hdr_head, "Content-Type"), "audio/mpeg")
                self.assertEqual(_get_header(hdr_head, "Accept-Ranges"), "bytes")
                self.assertEqual(body_head, b"")

                # GET /api/packs/ets2023_t01_reading -> no full_audio
                st_read, _, body_read = _request("/api/packs/ets2023_t01_reading")
                self.assertEqual(st_read, 200)
                read_data = json.loads(body_read.decode("utf-8"))
                self.assertNotIn("full_audio", read_data)

                # POST /api/quick-drill (Part 3, count=2)
                st_qd, _, body_qd = _request(
                    "/api/quick-drill",
                    method="POST",
                    body={"part": "Part 3", "count": 2, "seed": 42},
                )
                self.assertEqual(st_qd, 200)
                qd_data = json.loads(body_qd.decode("utf-8"))
                self.assertIn("full_audio", qd_data)
                self._assert_mp3_continuous_invariants(
                    qd_data["full_audio"],
                    expected_scope="part34_continuous",
                    expected_spans=2,
                    expected_cues=2,
                    expected_has_directions=False,
                    expected_skipped_gaps=0,
                    expected_is_quick_drill=True,
                )

                # POST /api/quick-drill (Part 5, count=5) -> no full_audio
                st_qd5, _, body_qd5 = _request(
                    "/api/quick-drill",
                    method="POST",
                    body={"part": "Part 5", "count": 5, "seed": 42},
                )
                self.assertEqual(st_qd5, 200)
                qd5_data = json.loads(body_qd5.decode("utf-8"))
                self.assertNotIn("full_audio", qd5_data)
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join(timeout=5.0)


if __name__ == "__main__":
    unittest.main()
