"""ops/journal_publish.py 의 날짜·슬롯 결정 로직 — 12~18시 창, 날마다 다른 슬롯, 18시 이후 건너뜀, 하루 1회."""
import datetime as dt
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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
                self.assertEqual(jp.main(["--now", now, "--state", state, "--repo", d, "--no-push"]), 0, now)
            jp.save_state(state, {"date": "2026-11-20", "slot": "15:00", "done": False})
            self.assertEqual(jp.main(["--now", "2026-11-20T14:00", "--state", state, "--repo", d, "--no-push"]), 0)


class StateTests(unittest.TestCase):
    def test_round_trip_and_missing_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "state.json")
            self.assertEqual(jp.load_state(path), {})
            jp.save_state(path, {"date": "2026-11-20", "slot": "13:05", "done": False})
            self.assertEqual(jp.load_state(path)["slot"], "13:05")


def sh(cwd, *args):
    r = subprocess.run(args, cwd=cwd, text=True, capture_output=True)
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout.strip()


class PublishTests(unittest.TestCase):
    """임시 bare origin + 발행 전용 클론 + 「다른 사람」 클론. 빌드·check 는 가짜로 바꿔 끼운다(실제 사이트 빌드는 check.sh 가 본다)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.origin = os.path.join(self.tmp, "origin.git")
        sh(self.tmp, "git", "init", "--bare", "-b", "main", self.origin)
        seed = self.clone("seed")
        with open(os.path.join(seed, "build.txt"), "w") as f:
            f.write("as of 2026-11-19\n")
        sh(seed, "git", "add", "-A")
        sh(seed, "git", "commit", "-m", "seed")
        sh(seed, "git", "push", "origin", "main")
        self.repo = self.clone("publisher")
        self.other = self.clone("other")
        self.state = os.path.join(self.tmp, "home", ".ipe", "queue", "play", "slot.json")
        self.green = True
        self.on_check = None
        self.builds = []
        for name, fn in (("run_build", self.fake_build), ("run_check", self.fake_check)):
            p = mock.patch.object(jp, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def clone(self, name):
        d = os.path.join(self.tmp, name)
        sh(self.tmp, "git", "clone", "-q", self.origin, d)
        sh(d, "git", "config", "user.email", "t@example.com")
        sh(d, "git", "config", "user.name", "t")
        return d

    def fake_build(self, repo, day):
        self.builds.append(day)
        with open(os.path.join(repo, "build.txt"), "w") as f:
            f.write(f"as of {day}\n")
        return subprocess.CompletedProcess([], 0, "", "")

    def fake_check(self, repo):
        if self.on_check:
            self.on_check()
        return self.green, "GREEN" if self.green else "RED"

    def run_main(self, now, push=True):
        return jp.main(["--now", now, "--state", self.state, "--repo", self.repo, "--push" if push else "--no-push"])

    def origin_head(self):
        return sh(self.origin, "git", "rev-parse", "main")

    def test_publish_pushes_once_per_day_and_state_done(self):
        before = self.origin_head()
        self.assertEqual(self.run_main("2026-11-20T17:50"), 0)  # 슬롯이 17:44 이하이므로 반드시 발행
        self.assertNotEqual(self.origin_head(), before)
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), self.origin_head())
        self.assertTrue(jp.load_state(self.state)["done"])
        head = self.origin_head()
        self.assertEqual(self.run_main("2026-11-20T17:55"), 0)  # 같은 날 두 번째 틱
        self.assertEqual(self.origin_head(), head)
        self.assertEqual(self.builds, ["2026-11-20"])

    def test_push_rejected_recovers_and_is_not_done(self):
        def other_pushes():  # check 와 push 사이에 다른 쪽이 push — 로컬 push 는 non-fast-forward 로 거절된다
            self.on_check = None
            with open(os.path.join(self.other, "x.txt"), "w") as f:
                f.write("x")
            sh(self.other, "git", "add", "-A")
            sh(self.other, "git", "commit", "-m", "other")
            sh(self.other, "git", "push", "origin", "main")
        self.on_check = other_pushes
        self.assertEqual(self.run_main("2026-11-20T17:50"), 5)
        self.assertFalse(jp.load_state(self.state).get("done"))
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), self.origin_head())  # 갈라짐이 풀렸다
        self.assertEqual(self.run_main("2026-11-20T17:55"), 0)  # 다음 틱이 처음부터 다시 발행
        self.assertTrue(jp.load_state(self.state)["done"])
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), self.origin_head())
        self.assertEqual(sh(self.origin, "git", "show", "main:build.txt"), "as of 2026-11-20")
        self.assertEqual(sh(self.origin, "git", "show", "main:x.txt"), "x")

    def test_diverged_local_main_is_reset_before_publish(self):
        with open(os.path.join(self.repo, "stale.txt"), "w") as f:
            f.write("old")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-m", "stale local commit")
        sh(self.other, "git", "commit", "-q", "--allow-empty", "-m", "origin moved")
        sh(self.other, "git", "push", "origin", "main")
        self.assertEqual(self.run_main("2026-11-20T17:50"), 0)
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), self.origin_head())
        self.assertNotIn("stale.txt", sh(self.origin, "git", "ls-tree", "--name-only", "main"))

    def test_check_red_rolls_back_and_retries(self):
        before = self.origin_head()
        self.green = False
        self.assertEqual(self.run_main("2026-11-20T17:50"), 5)
        self.assertEqual(self.origin_head(), before)
        self.assertEqual(sh(self.repo, "git", "status", "--porcelain"), "")
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), before)
        self.assertFalse(jp.load_state(self.state).get("done"))
        self.green = True
        self.assertEqual(self.run_main("2026-11-20T17:55"), 0)
        self.assertNotEqual(self.origin_head(), before)

    def test_outside_window_does_nothing(self):
        before = self.origin_head()
        for now in ("2026-11-20T00:30", "2026-11-20T11:59", "2026-11-20T18:00", "2026-11-20T21:10"):
            self.assertEqual(self.run_main(now), 0, now)
        self.assertEqual(self.builds, [])
        self.assertEqual(self.origin_head(), before)

    def test_no_push_mode_commits_locally_only(self):
        before = self.origin_head()
        self.assertEqual(self.run_main("2026-11-20T17:50", push=False), 0)
        self.assertEqual(self.origin_head(), before)
        self.assertNotEqual(sh(self.repo, "git", "rev-parse", "HEAD"), before)

    def test_refuses_when_not_a_clone_toplevel(self):
        sub = os.path.join(self.repo, "sub")
        os.makedirs(sub)
        before = self.origin_head()
        self.assertEqual(jp.main(["--now", "2026-11-20T17:50", "--state", self.state, "--repo", sub, "--push"]), 4)
        self.assertEqual(self.origin_head(), before)

    def test_broken_state_is_ignored(self):
        os.makedirs(os.path.dirname(self.state))
        for bad in ("[]", '{"date": "2026-11-20"}', '{"date": "2026-11-20", "slot": "xx"}'):
            with open(self.state, "w") as f:
                f.write(bad)
            self.assertEqual(jp.load_state(self.state), {}, bad)


class InstallTests(unittest.TestCase):
    def test_plist_has_no_hardcoded_home_and_fills_placeholders(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ops")
        with open(os.path.join(root, "rest.ipe.play-rest-journal.plist.template"), encoding="utf-8") as f:
            self.assertNotIn("/Users/", f.read())
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, "PLAY_LAUNCH_AGENTS_DIR": d, "PLAY_HOME": d + "/home/someone", "PLAY_PUSH": "1"}
            r = subprocess.run(["bash", os.path.join(root, "install_launchd.sh")], env=env, text=True, capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(d, "rest.ipe.play-rest-journal.plist"), encoding="utf-8") as f:
                out = f.read()
            self.assertIn(d + "/home/someone/.ipe/play-publish/repo/ops/journal_publish.py", out)
            self.assertNotIn("__HOME__", out)
            self.assertNotIn("__PUSH__", out)
            self.assertIn("<key>PLAY_PUSH</key><string>1</string>", out)


if __name__ == "__main__":
    unittest.main()
