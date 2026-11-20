"""ops/journal_publish.py 의 날짜·슬롯 결정 로직 — 12~18시 창, 날마다 다른 슬롯, 18시 이후 건너뜀, 하루 1회."""
import datetime as dt
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ops"))
import journal_publish as jp  # noqa: E402

KST = jp.KST


def at(day, hhmm):
    return dt.datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M").replace(tzinfo=KST)


class DecideTests(unittest.TestCase):
    def test_before_window_waits_and_creates_no_state(self):
        action, state = jp.decide(at("2026-11-20", "11:59"), {}, random.Random(1))
        self.assertEqual(action, "early")
        self.assertEqual(state, {})

    def test_after_window_skips_without_catch_up(self):
        action, state = jp.decide(at("2026-11-20", "18:00"), {}, random.Random(1))
        self.assertEqual(action, "late")
        self.assertEqual(state, {})

    def test_slot_is_drawn_inside_12_to_1744(self):
        for seed in range(200):
            slot = jp.pick_slot(random.Random(seed))
            hh, mm = map(int, slot.split(":"))
            self.assertGreaterEqual(hh * 60 + mm, 12 * 60, slot)
            self.assertLessEqual(hh * 60 + mm, 17 * 60 + 44, slot)

    def test_slots_differ_between_days(self):
        rng = random.Random(7)
        slots = {jp.decide(at(f"2026-11-{d:02d}", "12:00"), {}, rng)[1]["slot"] for d in range(20, 30)}
        self.assertGreater(len(slots), 1)

    def test_waits_until_slot_then_publishes(self):
        state = {"date": "2026-11-20", "slot": "14:30", "done": False}
        self.assertEqual(jp.decide(at("2026-11-20", "14:29"), dict(state), random.Random(0))[0], "wait")
        self.assertEqual(jp.decide(at("2026-11-20", "14:30"), dict(state), random.Random(0))[0], "publish")

    def test_done_means_no_second_publish_the_same_day(self):
        state = {"date": "2026-11-20", "slot": "12:00", "done": True}
        self.assertEqual(jp.decide(at("2026-11-20", "17:00"), state, random.Random(0))[0], "done")

    def test_new_day_resets_state(self):
        state = {"date": "2026-11-19", "slot": "12:00", "done": True}
        action, new = jp.decide(at("2026-11-20", "12:30"), state, random.Random(3))
        self.assertEqual(new["date"], "2026-11-20")
        self.assertFalse(new["done"])
        self.assertEqual(action, "publish" if new["slot"] <= "12:30" else "wait")


class MainTests(unittest.TestCase):
    def test_early_late_and_wait_exit_zero_without_git(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            state = os.path.join(d, "state.json")
            for now in ("2026-11-20T11:30", "2026-11-20T18:30"):  # 빈 state 로 창 밖이어도 죽지 않는다
                self.assertEqual(jp.main(["--now", now, "--state", state, "--repo", d]), 0, now)
            jp.save_state(state, {"date": "2026-11-20", "slot": "15:00", "done": False})
            self.assertEqual(jp.main(["--now", "2026-11-20T14:00", "--state", state, "--repo", d]), 0)


class StateTests(unittest.TestCase):
    def test_round_trip_and_missing_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "state.json")
            self.assertEqual(jp.load_state(path), {})
            jp.save_state(path, {"date": "2026-11-20", "slot": "13:05", "done": False})
            self.assertEqual(jp.load_state(path)["slot"], "13:05")


if __name__ == "__main__":
    unittest.main()
