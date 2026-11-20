#!/usr/bin/env python3
"""play-rest 저널 로컬 발행기 — 12:00~18:00 KST, 하루 1편. launchd(ops/rest.ipe.play-rest-journal.plist)가 15분마다 부른다.

왜 로컬인가: GitHub 예약 실행(deploy.yml 의 daily, cron 12:05 KST)은 2026-11-13~19 동안 매일 저녁 8시 무렵에 돌았다
(gh run list 확인). 12~18시 발행을 보장할 수 없어 같은 Mac 의 다른 게임 웹(duskblocks 등)처럼 로컬에서 발행한다.
GitHub daily 는 그대로 두되, 18:00 KST 이후의 예약 실행은 그날 빌드를 건너뛴다(deploy.yml 의 window gate).

하루 흐름:
  1) 그날의 무작위 슬롯(12:00~17:44 KST, 1분 단위)을 state 에 적는다 — 날마다 시각이 다르다.
  2) 슬롯이 지난 첫 틱에 `build_site.py --now <오늘>` → 바뀐 것이 없으면 「오늘 나갈 것 없음」(done).
  3) 바뀌었으면 `scripts/check.sh` 가 GREEN 일 때만 commit(main). 아니면 되돌리고 다음 틱에 재시도.
  4) push 는 PLAY_PUSH=1 일 때만(기본 꺼짐 — 방장 리뷰·설치 승인 뒤에 켠다). push 가 실패해도 발행은 유지되고,
     다음 실행이 「앞선 커밋」을 다시 push 한다.
  5) 18:00 KST 이후에는 그날 몫을 따라잡지 않는다(건너뜀).
종료 코드: 0 정상(발행·대기·건너뜀·완료) · 4 main 아님/작업 트리 더러움 · 5 pull/build/check 실패(다음 틱에 재시도).
"""
import argparse
import datetime as dt
import json
import os
import random
import subprocess
import sys

KST = dt.timezone(dt.timedelta(hours=9))
WINDOW_OPEN = dt.time(12, 0)
WINDOW_SHUT = dt.time(18, 0)
SLOT_LAST_MIN = 17 * 60 + 44  # 슬롯은 12:00 ~ 17:44 KST
GIT_TIMEOUT = 60  # 초. 네트워크가 멎어도 틱이 멈추지 않게 한다.
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
STATE_PATH = os.path.expanduser("~/.ipe/state/play-rest-journal/state.json")


def log(msg):
    print(f"{dt.datetime.now(KST):%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def pick_slot(rng):
    """그날의 발행 슬롯 'HH:MM'(KST) — 12:00 ~ 17:44 사이 무작위."""
    m = 12 * 60 + rng.randint(0, SLOT_LAST_MIN - 12 * 60)
    return "%02d:%02d" % divmod(m, 60)


def decide(now, state, rng):
    """(행동, state). now 는 KST aware datetime. 행동: early · late · done · wait · publish."""
    today = now.date().isoformat()
    t = now.time()
    if t < WINDOW_OPEN:
        return "early", state
    if t >= WINDOW_SHUT:
        return "late", state  # 18:00 이후 — 그날은 건너뛴다(따라잡기 없음)
    if state.get("date") != today:
        state = {"date": today, "slot": pick_slot(rng), "done": False}
    if state.get("done"):
        return "done", state
    hh, mm = map(int, state["slot"].split(":"))
    if t < dt.time(hh, mm):
        return "wait", state
    return "publish", state


def load_state(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(path, state):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def git(repo, *args, timeout=None):
    return subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, timeout=timeout,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def push_if_ahead(repo):
    """main 이 origin 보다 앞서 있으면 push. 실패는 로그만(커밋은 남는다, 다음 실행이 다시 민다)."""
    ahead = git(repo, "rev-list", "--count", "origin/main..main").stdout.strip()
    if ahead in ("", "0"):
        return
    try:
        r = git(repo, "push", "origin", "main", timeout=GIT_TIMEOUT)
        log("push 완료" if r.returncode == 0 else "push 실패(발행은 유지): " + (r.stderr or r.stdout).strip())
    except subprocess.TimeoutExpired:
        log("push 시간 초과(발행은 유지)")


def publish(repo, day, push):
    """'published' | 'nothing' 이면 그날은 끝. 'error' 면 state 를 done 으로 두지 않는다."""
    if git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() != "main" or \
            git(repo, "status", "--porcelain").stdout.strip():
        log("main 브랜치가 아니거나 작업 트리가 깨끗하지 않아 발행하지 않는다")
        return "refuse"
    if push:
        try:
            r = git(repo, "pull", "--ff-only", "origin", "main", timeout=GIT_TIMEOUT)
        except subprocess.TimeoutExpired:
            log("pull 시간 초과 — 발행하지 않는다(다음 틱에 재시도)")
            return "error"
        if r.returncode:
            log("pull 실패 — 발행하지 않는다(다음 틱에 재시도): " + (r.stderr or r.stdout).strip())
            return "error"
    b = subprocess.run([sys.executable, "scripts/build_site.py", "--now", day], cwd=repo,
                       text=True, capture_output=True)
    if b.returncode:
        log("build 실패: " + (b.stderr or b.stdout).strip())
        return "error"
    if not git(repo, "status", "--porcelain").stdout.strip():
        log(f"{day} 기준 빌드가 이미 최신 — 오늘 나갈 것 없음")
        return "nothing"
    g = subprocess.run(["bash", "scripts/check.sh"], cwd=repo, text=True, capture_output=True)
    if g.returncode or not g.stdout.strip().endswith("GREEN"):
        log("check.sh 가 GREEN 이 아니다 — 생성물을 되돌리고 다음 틱에 재시도:\n" + (g.stdout + g.stderr)[-2000:])
        git(repo, "reset", "--hard", "HEAD")
        git(repo, "clean", "-fd")
        return "error"
    git(repo, "add", "-A")
    c = git(repo, "commit", "-m", f"build: journal as of {day} (local publish)")
    if c.returncode:
        log("commit 실패: " + (c.stderr or c.stdout).strip())
        return "error"
    log(f"{day} 저널 발행 커밋: " + git(repo, "rev-parse", "--short", "HEAD").stdout.strip())
    return "published"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--now", help="테스트용 기준 시각(KST) 'YYYY-MM-DDTHH:MM' — 생략하면 지금")
    ap.add_argument("--state", default=STATE_PATH, help="state 파일(기본 ~/.ipe/state/play-rest-journal/state.json)")
    ap.add_argument("--repo", default=REPO, help="발행할 클론(main 이 체크아웃된 곳)")
    ap.add_argument("--push", action="store_true", default=os.environ.get("PLAY_PUSH") == "1",
                    help="발행 뒤 origin main 에 push (기본: PLAY_PUSH=1 일 때만)")
    a = ap.parse_args(argv)
    now = dt.datetime.strptime(a.now, "%Y-%m-%dT%H:%M").replace(tzinfo=KST) if a.now else dt.datetime.now(KST)
    state = load_state(a.state)
    action, state = decide(now, state, random.SystemRandom())
    if action in ("early", "late", "done", "wait"):
        if action == "wait":
            save_state(a.state, state)
        msg = {"early": "12시 전 — 대기", "late": "18시 넘음 — 오늘은 건너뛴다", "done": "오늘 발행 완료"}
        log(msg.get(action) or f"오늘 슬롯 {state['slot']} 전 — 대기")
        if a.push:
            push_if_ahead(a.repo)
        return 0
    save_state(a.state, state)  # 슬롯을 정한 상태를 먼저 남긴다
    status = publish(a.repo, now.date().isoformat(), a.push)
    if status == "error":
        return 5
    if status == "refuse":
        return 4
    state["done"] = True
    save_state(a.state, state)
    if a.push:
        push_if_ahead(a.repo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
