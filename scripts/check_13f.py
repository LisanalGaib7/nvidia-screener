"""
NVIDIA 13F 공시 감지 스크립트 (GitHub Actions: thirteenf_monitor.yml)
data.sec.gov submissions API에서 최신 13F-HR 제출일을 확인하고,
app.py의 FILINGS_HISTORY에 반영된 마지막 공시일보다 새로우면 알림 문구를 만든다.

마지막 반영일을 별도 상수로 하드코딩하지 않는 이유: app.py의 LAST_VERIFIED와
따로 관리하다 둘 다 갱신을 놓쳐, 이미 반영 완료된 공시에 알림이 계속 온 사고가
있었음(2026-08-23). app.py가 유일한 소스 — 여기선 그걸 파싱만 한다.

로컬 n8n만 돌던 시절 PC가 꺼진 3.5주 동안 Q3 2026 13F를 못 잡았다(2026-11-10~12-05).
"SEC가 클라우드 IP를 막는다"는 예전 기록은 틀렸다 — 러너에서도 data.sec.gov는 200이고,
403은 User-Agent 이름(axios 등)에 따라 로컬·러너 똑같이 났다(2026-12-20 실측).
"""
import ast
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
APP_PY = ROOT / "app.py"
STATE = ROOT / "data" / "thirteenf_state.json"
CIK = "0001045810"  # NVIDIA Corp
# 공개 레포라 연락처는 넣지 않는다. 일반 이름은 로컬·러너 모두 200, "axios/1.7.9"는 둘 다 403(2026-12-20).
HEADERS = {"User-Agent": "nvidia-screener-monitor"}
# 반영 전까지 같은 공시를 다시 알리는 간격 — 매일 오면 무시하게 되고, 한 번뿐이면 놓친다.
REMIND_DAYS = 7
KST = timezone(timedelta(hours=9))


def last_reflected_13f():
    """app.py의 FILINGS_HISTORY에서 최신 13F 공시일을 파생.
    quarter가 채워진 항목만 13F(PIPE·워런트·SC 13G 등은 quarter가 비어 자동 제외)."""
    src = APP_PY.read_text(encoding="utf-8")
    tree = ast.parse(src)
    node = next(
        (n.value for n in tree.body
         if isinstance(n, ast.Assign)
         and any(isinstance(t, ast.Name) and t.id == "FILINGS_HISTORY" for t in n.targets)),
        None,
    )
    if node is None:
        raise RuntimeError("app.py에서 FILINGS_HISTORY를 찾을 수 없음")
    rows = ast.literal_eval(node)
    thirteen_f = [r for r in rows if r.get("quarter")]
    if not thirteen_f:
        raise RuntimeError("FILINGS_HISTORY에 quarter가 있는 13F 항목이 없음")
    return max(thirteen_f, key=lambda r: r["filed"])["filed"]


def get_latest_13f():
    # data.sec.gov — EDGAR 공식 submissions API
    url = f"https://data.sec.gov/submissions/CIK{CIK}.json"
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    recent = resp.json()["filings"]["recent"]
    for form, filed, acc in zip(recent["form"], recent["filingDate"], recent["accessionNumber"]):
        if form == "13F-HR":
            return filed, acc
    return None, None


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def should_alert(acc, state, today):
    """처음 보는 접수번호면 보내고, 같은 공시는 REMIND_DAYS마다 다시 보낸다."""
    if state.get("acc") != acc or not state.get("alerted"):
        return True
    return (today - date.fromisoformat(state["alerted"])).days >= REMIND_DAYS


def output(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            for k, v in kv.items():
                f.write(f"{k}={v}\n")


def main():
    try:
        last_reflected = last_reflected_13f()
    except (SyntaxError, ValueError, RuntimeError) as e:
        # 조용히 넘어가면 진짜 새 공시를 놓칠 수 있으니 크게 실패시킨다.
        print(f"app.py 파싱 실패: {e}")
        sys.exit(2)

    latest_date, acc_no = get_latest_13f()
    print(f"마지막 반영일: {last_reflected} · SEC 최신 13F: {latest_date} ({acc_no})")
    if not latest_date or latest_date <= last_reflected:
        print("✅ 변동 없음")
        output(found="false", state_changed="false")
        return

    today = datetime.now(KST).date()
    state = load_state()
    if not should_alert(acc_no, state, today):
        print(f"⏸ 미반영이지만 {state['alerted']}에 알림 — {REMIND_DAYS}일 뒤 다시 알림")
        output(found="false", state_changed="false")
        return

    reminder = state.get("acc") == acc_no
    days = (today - date.fromisoformat(latest_date)).days
    filing_url = (
        "https://www.sec.gov/cgi-bin/browse-edgar"
        f"?action=getcompany&CIK={CIK}&type=13F&dateb=&owner=include&count=5"
    )
    head = f"🚨 NVIDIA 13F 미반영 {days}일째" if reminder else "🚨 NVIDIA 새 13F 공시 감지!"
    (ROOT / "13f_alert.txt").write_text(
        f"{head}\n\n"
        f"📅 공시일: {latest_date}\n"
        f"📋 접수번호: {acc_no}\n"
        f"📌 마지막 반영일: {last_reflected}\n\n"
        f"👉 app.py 업데이트 필요\n"
        f"🔗 {filing_url}",
        encoding="utf-8",
    )
    STATE.write_text(json.dumps({"acc": acc_no, "alerted": today.isoformat()}, indent=2) + "\n",
                     encoding="utf-8")
    print(f"🚨 {'재알림' if reminder else '새 13F 감지'}: {latest_date} > {last_reflected}")
    output(found="true", state_changed="true")


if __name__ == "__main__":
    main()
