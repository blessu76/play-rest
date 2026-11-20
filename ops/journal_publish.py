#!/usr/bin/env python3
"""play-rest 저널 로컬 발행기 — 12:00~18:00 KST, 하루 1편. launchd(ops/rest.ipe.play-rest-journal.plist.template)가 15분마다 부른다.

발행은 이 발행기 한 곳만 한다(GitHub 예약 실행·봇 커밋은 없다 — 예약이 저녁 8시 무렵에 돌아 12~18시를 못 지켰다).
발행 전용 클론(기본 ~/.ipe/play-publish/repo, PLAY_PUBLISH_DIR 로 바꾼다)에서만 돈다 — 개발 클론에서 돌리지 않는다.

하루 흐름:
  1) 그날의 무작위 슬롯(12:00~17:44 KST, 1분 단위)을 state 에 적는다 — 날마다 시각이 다르다.
  2) 슬롯이 지난 첫 틱에: fetch → main 을 origin/main 으로 reset --hard(갈라져 있어도 스스로 회복) → `build_site.py --now <오늘>`
     → 바뀐 것이 없으면 「오늘 나갈 것 없음」(done).
  3) 바뀌었으면 `scripts/check.sh` 가 GREEN 일 때만 commit. 아니면 되돌리고 다음 틱에 재시도.
  4) push 는 PLAY_PUSH=1 일 때만. push 가 거절·실패하면 origin/main 으로 되돌리고 done 으로 표시하지 않는다 → 다음 틱에 처음부터 다시(18시까지).
     PLAY_PUSH=0 이면 커밋만 하고(다음 실행의 reset 이 지운다) done 을 적는다 — 시험 운전.
  5) 0~12시와 18시 이후에는 아무것도 하지 않는다(따라잡기 없음).
종료 코드: 0 정상(발행·대기·건너뜀·완료) · 4 발행 클론이 아님 · 5 fetch/build/check/commit/push 실패(다음 틱에 재시도).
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
DEFAULT_REPO = os.path.expanduser("~/.ipe/play-publish/repo")  # 다른 게임 사이트의 ~/.ipe/<사이트>-publish/repo 규칙
DEFAULT_STATE = os.path.expanduser("~/.ipe/queue/play/slot.json")  # 다른 게임 사이트의 ~/.ipe/queue/<사이트>/slot.json 규칙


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
            st = json.load(f)
    except (OSError, ValueError):
        return {}
    ok = isinstance(st, dict) and isinstance(st.get("date"), str) and isinstance(st.get("slot"), str)
    if ok:
        try:
            hh, mm = map(int, st["slot"].split(":"))
            ok = 0 <= hh < 24 and 0 <= mm < 60
        except ValueError:
            ok = False
    return st if ok else {}  # 모양이 깨진 state 는 없는 것으로 본다(오늘 슬롯을 새로 뽑는다)


def save_state(path, state):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def git(repo, *args, timeout=None):
    return subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, timeout=timeout,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def run_build(repo, day):
    return subprocess.run([sys.executable, "scripts/build_site.py", "--now", day], cwd=repo, text=True, capture_output=True)


def run_check(repo):
    g = subprocess.run(["bash", "scripts/check.sh"], cwd=repo, text=True, capture_output=True)
    return (g.returncode == 0 and g.stdout.strip().endswith("GREEN")), (g.stdout + g.stderr)[-2000:]


def sync_to_origin(repo):
    """fetch 뒤 main 을 origin/main 으로 맞춘다(발행 전용 클론이라 로컬 작업은 없다). 성공하면 True.
    브랜치가 다르거나 로컬 커밋이 갈라져 있어도 여기서 회복한다. kit 등 무시 파일은 건드리지 않는다(clean 에 -x 없음)."""
    try:
        r = git(repo, "fetch", "--quiet", "origin", "main", timeout=GIT_TIMEOUT)
    except subprocess.TimeoutExpired:
        log("fetch 시간 초과 — 다음 틱에 재시도")
        return False
    if r.returncode:
        log("fetch 실패 — 다음 틱에 재시도: " + (r.stderr or r.stdout).strip())
        return False
    r = git(repo, "checkout", "--quiet", "-f", "-B", "main", "origin/main")
    if r.returncode:
        log("main 으로 맞추기 실패: " + (r.stderr or r.stdout).strip())
        return False
    git(repo, "reset", "--hard", "origin/main")
    git(repo, "clean", "-fd")
    return True


def publish(repo, day, push):
    """'published' | 'nothing' 이면 그날은 끝. 'error' 면 done 으로 두지 않는다(다음 틱에 처음부터). 'refuse' 는 발행 클론이 아님."""
    top = git(repo, "rev-parse", "--show-toplevel").stdout.strip()
    if not top or os.path.realpath(top) != os.path.realpath(repo):
        log(f"{repo} 는 git 클론의 최상위가 아니다 — 발행하지 않는다")
        return "refuse"
    if not sync_to_origin(repo):
        return "error"
    b = run_build(repo, day)
    if b.returncode:
        log("build 실패: " + (b.stderr or b.stdout).strip())
        return "error"
    if not git(repo, "status", "--porcelain").stdout.strip():
        log(f"{day} 기준 빌드가 이미 최신 — 오늘 나갈 것 없음")
        return "nothing"
    green, out = run_check(repo)
    if not green:
        log("check.sh 가 GREEN 이 아니다 — 생성물을 되돌리고 다음 틱에 재시도:\n" + out)
        git(repo, "reset", "--hard", "HEAD")
        git(repo, "clean", "-fd")
        return "error"
    git(repo, "add", "-A")
    c = git(repo, "commit", "-m", f"build: journal as of {day} (local publish)")
    if c.returncode:
        log("commit 실패: " + (c.stderr or c.stdout).strip())
        sync_to_origin(repo)
        return "error"
    log(f"{day} 저널 발행 커밋: " + git(repo, "rev-parse", "--short", "HEAD").stdout.strip())
    if push:
        try:
            r = git(repo, "push", "origin", "main", timeout=GIT_TIMEOUT)
            ok, err = r.returncode == 0, (r.stderr or r.stdout).strip()
        except subprocess.TimeoutExpired:
            ok, err = False, "시간 초과"
        if not ok:
            log("push 실패 — origin/main 으로 되돌리고 done 으로 표시하지 않는다(다음 틱에 재시도): " + err)
            sync_to_origin(repo)
            return "error"
        log("push 완료")
    return "published"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--now", help="테스트용 기준 시각(KST) 'YYYY-MM-DDTHH:MM' — 생략하면 지금")
    ap.add_argument("--state", default=os.environ.get("PLAY_STATE") or DEFAULT_STATE, help="state 파일(기본 ~/.ipe/queue/play/slot.json)")
    ap.add_argument("--repo", default=os.environ.get("PLAY_PUBLISH_DIR") or DEFAULT_REPO, help="발행 전용 클론(기본 ~/.ipe/play-publish/repo)")
    ap.add_argument("--push", action="store_true", default=os.environ.get("PLAY_PUSH") == "1",
                    help="발행 뒤 origin main 에 push (기본: PLAY_PUSH=1 일 때만)")
    ap.add_argument("--no-push", dest="push", action="store_false", help="push 하지 않는다(PLAY_PUSH 무시)")
    a = ap.parse_args(argv)
    now = dt.datetime.strptime(a.now, "%Y-%m-%dT%H:%M").replace(tzinfo=KST) if a.now else dt.datetime.now(KST)
    state = load_state(a.state)
    action, state = decide(now, state, random.SystemRandom())
    if action in ("early", "late", "done", "wait"):
        if action == "wait":
            save_state(a.state, state)
        msg = {"early": "12시 전 — 대기", "late": "18시 넘음 — 오늘은 건너뛴다", "done": "오늘 발행 완료"}
        log(msg.get(action) or f"오늘 슬롯 {state['slot']} 전 — 대기")
        return 0
    save_state(a.state, state)  # 슬롯을 정한 상태를 먼저 남긴다
    status = publish(a.repo, now.date().isoformat(), a.push)
    if status == "error":
        return 5
    if status == "refuse":
        return 4
    state["done"] = True
    save_state(a.state, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
