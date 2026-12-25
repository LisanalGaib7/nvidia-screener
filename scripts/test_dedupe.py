"""
중복제거 키 회귀 테스트. 중복제거 오류는 눈에 안 보이는 종류라(잘못 합치면 사건이
조용히 사라진다) 키를 바꿀 때마다 돌린다.

사례는 2026-09-24 실측에서 가져왔다. 그날 수집분의 소문자 근거가 전혀 없는
최악의 실행(run_common 비움)을 가정한다 — 사전만으로 버텨야 한다.

실행: python scripts/test_dedupe.py
"""
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))
from news_monitor import (_dedupe_key, _sent_match, KEY_NOISE,  # noqa: E402
                          _confirm_of, _card_of, _has_amount)
import check_news as N          # noqa: E402
import check_pltr_news as P     # noqa: E402
import check_hanwha_news as H   # noqa: E402

NV, PL = N.CONFIG, P.CONFIG

# 서로 다른 사건 — 합쳐지면 안 된다 (합쳐지면 뒤엣것이 사라진다)
MUST_SPLIT = [
    (NV, "Nvidia-backed AI cloud firm Nscale reveals revenue surge in US IPO filing",
         "Nvidia-Backed AI Drugmaker Iambic Therapeutics Files for IPO"),
    (NV, "Nvidia-backed AI cloud firm Nscale reveals revenue surge in US IPO filing",
         "NVIDIA Invests Another $1.5 Billion in SB Energy Ahead of IPO"),
    (NV, "Nvidia-backed AI cloud firm Nscale reveals revenue surge in US IPO filing",
         "Nvidia-Backed AI Startup Seeks $10 Billion Before Australian IPO"),
    (NV, "Nvidia-Backed Startup Tests Investor Appetite",
         "Nvidia Backed This AI Drug Startup. AbbVie Just Became a Partner"),
    (NV, "Nebius Revenue Surges 454% as Nvidia-Backed Neocloud Rivals Reshape AI",
         "Nvidia-Backed Nscale Touts $103 Billion In Contracted Revenue"),
    # PLTR은 계약 뉴스가 핵심 — "Contract"가 키에 들어가면 다른 계약끼리 막는다
    (PL, "Palantir Wins $48M Army Contract To Modernize Ammunition Systems",
         "Palantir Secures NHS Contract Extension Worth $330 Million"),
]
# 같은 사건 — 묶여야 한다 (안 묶이면 중복 발송)
MUST_MERGE = [
    (NV, "Nvidia-backed AI cloud firm Nscale reveals revenue surge in US IPO filing",
         "Nvidia-Backed UK AI Cloud Firm Nscale Files for NYSE IPO"),
    (NV, "Nvidia-backed Zankore Indonesia secures US$3.1 billion loan",
         "Nvidia-backed Zankore raises a $3.1bn loan to buy Nvidia GPUs for Indonesia"),
    (NV, "Nvidia-Backed AI Drugmaker Iambic Therapeutics Files for IPO",
         "NVIDIA-backed Iambic Therapeutics files for IPO"),
    (PL, "Palantir taps ex-Labour deputy Tom Watson to steer UK push",
         "Palantir Hires Ex-Labour Deputy Tom Watson as It Aims to Expand U.K. Operations"),
]


def main():
    fail = 0
    for cfg, a, b in MUST_SPLIT:
        ka, kb = _dedupe_key(a, cfg), _dedupe_key(b, cfg)
        ok = not (ka & kb)
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 분리  {a[:38]!r} / {b[:38]!r}  공유={sorted(ka & kb)}")
    for cfg, a, b in MUST_MERGE:
        ka, kb = _dedupe_key(a, cfg), _dedupe_key(b, cfg)
        ok = bool(ka & kb)
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 병합  {a[:38]!r} / {b[:38]!r}  공유={sorted(ka & kb)}")

    # 교차 실행: 오염된 과거 키가 새 사건을 막지 않아야 한다 (실제 상태 파일에 있던 형태)
    now = datetime(2026, 9, 21, 12, tzinfo=timezone.utc)
    state = {"sent": [{"title": "nvidia-backed ai cloud firm nscale reveals revenue surge in us ipo filing",
                       "key": ["ipo", "nscale"], "ts": "2026-09-19T02:10:00+00:00"}]}
    for h, want_block in (("Nvidia-Backed AI Drugmaker Iambic Therapeutics Files for IPO", False),
                          ("Nvidia-Backed UK AI Cloud Firm Nscale Files for NYSE IPO", True)):
        m = {"headline": h, "dkey": _dedupe_key(h, NV)}
        blocked = _sent_match(m, state, now, KEY_NOISE) is not None
        ok = blocked == want_block
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 교차  {h[:52]!r} → {'차단' if blocked else '통과'}")

    # 확정 보도 통과 — 추측 기사 뒤 금액 붙은 확정 기사는 막지 않는다 (2026-10-27 Meta 실제 제목·키)
    now = datetime(2026, 10, 28, 12, tzinfo=timezone.utc)
    for old_t, old_k, h, want in (
            ("nvidia investment interest in meta ai expansion lifts nvidia stock higher", ["meta"],
             "Nvidia to invest $3 billion in Meta, expand partnership on Muse", True),
            # 앞 기사에도 금액이 있으면 이미 확정을 보낸 것
            ("naver seals $9 billion brookfield deal for nvidia-backed ai factories", ["brookfield", "naver"],
             "Nvidia acquires over 4% stake in Naver for $1bn", False),
            # 신규 투자 섹션이 아니면 해당 없음
            ("australia regulator probes bankers’ role in nvidia-backed firmus ipo", ["australia", "firmus"],
             "Australia's ASIC looks into why NVIDIA-backed Firmus's $5B IPO failed", False)):
        state = {"sent": [{"title": old_t, "key": old_k, "ts": "2026-10-27T03:00:00+00:00"}]}
        m = {"headline": h, "dkey": _dedupe_key(h, NV)}
        got = _confirm_of(m, state, now, KEY_NOISE, None, None, NV) is not None
        ok = got == want
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 확정  {h[:52]!r} → {'통과' if got else '차단'}")

    # 카드 표시 — 별칭 단어 경계, 일반어 첫 단어는 이름 전체로
    for h, want in (("Coherent slides 25% in three months as Nvidia-backed optics ramp", "Coherent Corp"),
                    ("Nvidia to invest $3 billion in Meta, expand partnership on Muse", "Meta Platforms"),
                    ("Nvidia-backed startup helps chipmakers generate revenue", None),
                    ("Nvidia eyes metaverse push", None)):
        got = _card_of(h, NV.cards)
        ok = got == want
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 카드  {h[:52]!r} → {got}")

    # 금액 판정
    for h, want in (("Tesla and Nvidia to Invest KRW3.7 Trillion in Samsung", True),
                    ("MediaTek targets global AI leadership as Nvidia invests US$3.5 billion", True),
                    ("Nvidia Secures 4.13% Stake in Naver", False),
                    ("Nvidia backs five UK startups", False)):
        ok = _has_amount(h) == want
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 금액  {h[:52]!r} → {_has_amount(h)}")

    # 2026-11-07 실측: 국적 형용사·통화 한 단어로 다른 사건이 막혔다 (상태 파일의 실제 키)
    now = datetime(2026, 11, 3, 12, tzinfo=timezone.utc)
    for old_t, old_k, h in (
            ("did you hear that nvidia and tesla invested trillions in the same korean company", ["korean"],
             "Dunamu & Partners Sole South Korean Investor in Starcloud's approximately $250 Million Round"),
            ("nvidia backs five uk startups with usd $250 million", ["five", "usd"],
             "NVIDIA Backs Bengaluru AI Startup in USD 14 Million Funding Round")):
        state = {"sent": [{"title": old_t, "key": old_k, "ts": "2026-11-01T03:00:00+00:00"}]}
        m = {"headline": h, "dkey": _dedupe_key(h, NV)}
        blocked = _sent_match(m, state, now, KEY_NOISE) is not None
        fail += blocked
        print(f"{'FAIL' if blocked else 'OK  '} 교차  {h[:52]!r} → {'차단' if blocked else '통과'}")

    # 한글 레인은 키 방식이 달라 영향이 없어야 한다
    hk = _dedupe_key("한화엔진, 1조원 규모 선박엔진 공급계약 체결", H.CONFIG)
    ok = hk == {"한화엔진1조원규모선박엔진"}
    fail += not ok
    print(f"{'OK  ' if ok else 'FAIL'} 한글  키={hk}")

    fail += pltr_cases()
    fail += rss_date_cases()
    fail += in_run_sim_cases()
    fail += lane_option_cases()
    print(f"\n실패 {fail}건")
    sys.exit(1 if fail else 0)


def lane_option_cases():
    """title_ttl_days·source_require·idf_corpus — 켠 레인에만 적용되는 옵션."""
    import dataclasses
    from news_monitor import _idf_table, _title_sim
    fail = 0
    title = "Nvidia to invest $2 billion in Acme Robotics"
    # _replay의 '지금'은 2026-10-21 — 40일 전에 보낸 같은 제목
    old = {"sent": [{"title": title.lower(), "key": ["acme"], "ts": "2026-09-11T05:00:00+00:00"}],
           "last_run": "2026-10-20T05:00:00+00:00"}
    for days, want in ((0, True), (90, False)):
        shown, _ = _replay(dataclasses.replace(NV, title_ttl_days=days), [(title, "Reuters")], old)
        ok = (title in shown) == want
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 제목TTL {days}일 → {'발송' if title in shown else '차단'}")
    for need, src, want in (({}, "Filler News", True),
                            ({"filler": r"\bdatacenter\b"}, "Filler News", False),
                            ({"filler": r"\brobotics\b"}, "Filler News", True),
                            ({"filler": r"\bdatacenter\b"}, "Reuters", True)):
        shown, _ = _replay(dataclasses.replace(NV, source_require=need), [(title, src)])
        ok = (title in shown) == want
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 매체조건 {need} [{src}] → {'통과' if title in shown else '제외'}")
    # 한 사건이 수집분을 채우면 고유어 가중치가 떨어진다 — 고정 말뭉치를 더하면 회복된다
    a, b = "한빛은행 남해 바다숲 조성", "한빛은행, 남해에 바다숲 만든다"
    pool = [a, b, "한빛은행 남해 바다숲 3호", "남해 바다숲 조성한 한빛은행"]
    few = _title_sim(a, b, _idf_table(pool))
    many = _title_sim(a, b, _idf_table(pool + SIM_CORPUS))
    ok = many > few
    fail += not ok
    print(f"{'OK  ' if ok else 'FAIL'} 고정 말뭉치 유사도 {few:.2f} → {many:.2f}")
    return fail


def rss_date_cases():
    """RSS pubDate — 표준 형식과 일부 CMS의 'YYYY-MM-DD HH:MM:SS'(시간대 없음)."""
    from news_monitor import _rss_date
    utc = timezone.utc
    cases = [
        (("Thu, 09 Oct 2026 03:10:00 +0000", 0), datetime(2026, 10, 9, 3, 10, tzinfo=utc)),
        (("2026-10-08 18:05:02", 9), datetime(2026, 10, 8, 9, 5, 2, tzinfo=utc)),
        (("2026-10-08 18:05:02", 0), datetime(2026, 10, 8, 18, 5, 2, tzinfo=utc)),
        (("not a date", 0), None),
        (("", 0), None),
    ]
    fail = 0
    for (raw, tz), want in cases:
        got = _rss_date(raw, tz)
        ok = got == want
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 날짜  {raw!r} tz={tz} → {got}")
    return fail


# 2026-10-05 PLTR 실행 하루치 제목 일부 — 제목 유사도의 희귀도 기준(idf). 운영은 그날
# 수집분 전체로 계산한다. 같은 사건 0.27 이상 / 다른 사건 0.22 이하는 7일·1일 두 기준에서
# 같았지만, 이 고정 표본에서도 가르는지 함께 본다.
PLTR_DAY = [
    "ICE observer lawsuit shows how Palantir records can feed border screening, analytics",
    "Justin Bieber Faces Fierce Backlash Over Private Performance for Palantir Executives",
    "Could Palantir be banned from working in the NHS?",
    "Palantir's UK Reckoning: A £330 Million NHS Contract Hangs on a December Deadline",
    "Thousands back demand for Coventry council to end £1.25m Palantir contract",
    "Government Contract Update: $92M payment to PALANTIR USG INC",
    "Pressure grows on UK government to end Palantir NHS contract",
    "Palantir's Two-Front Test: Arcadia in Europe, Armada at Home",
    "Palantir calls on Stephen Conroy for reputation rehabilitation",
    "NHS may not be able to replace Palantir before £330m deal deadline",
    "UK fears grow over AI giant Palantir's health service deal",
    "Inklings | German government questioned on WFP and Palantir",
    "Palantir Weds Sovereign AI to Modular Data Centers as Washington Demand and European Doubts Pull in",
    "Palantir (PLTR) Defense Momentum Strengthens the Bullish Case",
    "Palantir stock gets a sovereign AI infrastructure deal",
    "What Is Driving Palantir Technologies (NASDAQ:PLTR) After Its Armada Tie-Up?",
    "Michael Burry Says He's Still Short Palantir After Stock Sees Recovery Following Trump's Endorsement",
    "Palantir Grew Revenue 85% and Raised Full-Year Guidance by 10 Points — So Why Is PLTR Down 26% YTD?",
]


def pltr_cases():
    """PLTR 레인 — 2026-10-05 리뷰에서 실측한 오판 사례. 상태 파일에 실제로 있던 키를 쓴다."""
    from news_monitor import (_idf_table, _title_sim, _window_hours, _group_index,
                              _looks_truncated)
    fail = 0
    now = datetime(2026, 10, 4, 6, tzinfo=timezone.utc)
    stored = {
        "nurses": ("san francisco nurses protest ice connection with palantir",
                   ["francisco", "ice", "san"], "2026-10-01T05:40:37+00:00"),
        "drone": ("french drone maker partners with european answer to palantir",
                  ["european", "french"], "2026-10-02T04:47:58+00:00"),
        "nhs": ("local campaigners call for nhs to tear up £330m palantir contract",
                ["nhs"], "2026-10-02T15:35:41+00:00"),
        "armada": ("palantir and armada partner to accelerate sovereign ai infrastructure",
                   ["armada"], "2026-10-02T05:25:36+00:00"),
        "watson": ("palantir hires ex-labour deputy tom watson as it aims to expand u.k. operations",
                   ["aims", "deputy", "ex-labour", "expand", "hires", "operations", "tom",
                    "u.k", "watson"], "2026-10-02T04:36:36+00:00"),
    }
    cases = [  # (새 제목, 과거 발송, 막혀야 하나)
        ("ICE Put Protester Photos Into Palantir's Surveillance Database", "nurses", False),
        ("ICE Is Reportedly Putting ICE Observers, Protesters in a Palantir Database", "nurses", False),
        ("European unions urge governments to scrap all Palantir deals", "drone", False),
        ("Louise Haigh hints at NHS ban on Palantir", "nhs", False),
        ("Palantir Technologies, Armada Partner on Sovereign Data Infrastructure Offering", "armada", True),
        ("Tom Watson's move to Palantir is the latest sign of how far the rot has spread in UK politics",
         "watson", True),
    ]
    idf = _idf_table(PLTR_DAY + [c[0] for c in cases])
    single = lambda a, b: _title_sim(a, b, idf) >= PL.cross_run_sim  # noqa: E731
    for h, which, want in cases:
        t, k, ts = stored[which]
        state = {"sent": [{"title": t, "key": k, "ts": ts}]}
        m = {"headline": h, "dkey": _dedupe_key(h, PL)}
        blocked = _sent_match(m, state, now, KEY_NOISE, None, single) is not None
        ok = blocked == want
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} PLTR교차  {h[:50]!r} → {'차단' if blocked else '통과'}"
              f"  (유사도 {_title_sim(h, t, idf):.2f})")

    # 수집 창 — 직전 실행 이후 + 1h, [25h, 72h]
    for last, want in ((None, 25), ("2026-10-03T00:00:00+00:00", 31), ("2026-09-20T00:00:00+00:00", 72)):
        got = _window_hours({"last_run": last} if last else {}, now)
        ok = abs(got - want) < 1e-6
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 창  직전={last} → {got:.1f}h (기대 {want}h)")

    # 섹션 판정 — 논란이 'contract'보다 먼저, 단어 경계
    for h, want in (("NHS England must end its £330 million Palantir contract", "🏛"),
                    ("Palantir wins European Union contract for data platform", "📄"),
                    ("Palantir partners with Bank of America on AI", "📄"),
                    ("French drone maker partners with European answer to Palantir", "🤝")):
        got = PL.groups[_group_index(h, PL)]["label"][0]
        ok = got == want
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 섹션  {h[:50]!r} → {got} (기대 {want})")

    # 잘린 제목 — 낱말 중간에서 잘린 것만
    for h, want in (("Palantir's software integration drives growth b", True),
                    ("Palantir backs Plan B", False), ("Palantir wins a", False)):
        ok = _looks_truncated(h) == want
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 잘림  {h!r} → {_looks_truncated(h)}")
    return fail


# 2026-10-11~20 실제 발송·수집 제목. 희귀도(idf) 기준용 — 창 밖 날짜로 넣어 발송
# 후보에는 안 들어가고 유사도 계산에만 쓰인다.
SIM_CORPUS = [
    "Nvidia weighs bolder bet on open-weight AI, including possible ReflectionAI acquisition",
    "Nvidia in talks to invest further in Reflection AI or buy it, FT reports",
    "Scrapped IPO of Nvidia-Backed Company Points to Limits of AI Boom",
    "Nvidia-backed Firmus shelves IPO as AI valuation fears mount",
    "Nvidia-Backed Neoclouds Face a Test as IREN, CoreWeave and Nebius Stocks Slide",
    "Nvidia to invest in rival chip startup d-Matrix at $5B valuation",
    "Nvidia invests in four French technology startups, Les Echos reports",
    "Nvidia Takes Stakes in Doctolib, Pigment, Genesis AI and Entalpic",
    "Nvidia backs five UK startups, including Cambridge quantum firm Riverlane",
    "Nvidia-Backed AI Drugmaker Iambic Raises $150 Million in US IPO",
    "Nvidia-Backed Agility's $2.5B SPAC Clears SEC, Vote Nov. 2",
    "Nvidia plans investment in Reflex Aerospace to expand satellite production in Germany",
    "Nvidia explores US$4.5B investment in Batam to expand Indonesia's AI infrastructure",
    "Nvidia backs OpenClaw, putting robotics potential, agent security in focus",
    "Microsoft exits major UK data centre project with Nvidia-backed developer",
    "NBIS Stock Rallies After The Nvidia-Backed Company Lands $775M Debt Deal To Fund AI Buildout",
    "Palantir Hits Record High as Wall Street Bets Big on Sovereign AI",
    "Polymarket Taps Palantir To Police Sports Prediction Markets",
    "ICE Used Palantir Tech to Track Protesters and Rights Observers",
    "Palantir drops legal case against Sadiq Khan over cancelled £50mn contract",
    "Surf Air Mobility Expands Palantir-Powered AI Push With Fifth Aviation Software Deal",
    "Westpac silent on petition calling on bank to cut ties with Palantir",
    "Knox and Palantir Partner to Further Accelerate Delivery of Software through Largest Federal Cloud",
    "Seattle protesters call on WA to ditch pension investments in Palantir",
    "Ondas and Palantir Launch Regna AI for Sovereign Defense Systems",
    "Palantir patient data tech rejected by many NHS trusts in England",
    "Nvidia's Jensen Huang announces plans to invest US$2 bn in Europe",
    "Customers Bank announces collaboration with Palantir Technologies",
    "Customers Bank and Palantir team up on AI-driven deposit onboarding",
]


def _replay(cfg, fresh, state=None):
    """run_monitor를 고정 수집분으로 돌려 (보낸 제목 목록, 저장된 이력)을 돌려준다."""
    import dataclasses, io, contextlib, json, tempfile
    import news_monitor as NM
    now = datetime(2026, 10, 21, 5, tzinfo=timezone.utc)
    old = "Mon, 01 Jun 2026 00:00:00 GMT"
    items = [{"title": f"{t} - Filler", "link": f"https://x/{i}", "pub": old, "source": "Filler"}
             for i, t in enumerate(SIM_CORPUS)]
    items += [{"title": f"{t} - {s}", "link": f"https://y/{i}", "source": s,
               "pub": "Tue, 20 Oct 2026 20:00:00 GMT"} for i, (t, s) in enumerate(fresh)]
    with tempfile.TemporaryDirectory() as d:
        st = os.path.join(d, "state.json")
        with open(st, "w", encoding="utf-8") as f:
            json.dump(state or {"sent": [], "last_run": "2026-10-20T05:00:00+00:00"}, f)
        c = dataclasses.replace(cfg, state_file=st, out_file=os.path.join(d, "msg.txt"),
                                log_file="", ir_feed="", rss_feeds=[])

        class Fixed(datetime):
            @classmethod
            def now(cls, tz=None):
                return now
        saved = NM.datetime, NM._fetch_all
        NM.datetime, NM._fetch_all = Fixed, (lambda cfg, errors=None: list(items))
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                NM.run_monitor(c)
        finally:
            NM.datetime, NM._fetch_all = saved
        shown = [l[4:].rsplit("  [", 1)[0] for l in buf.getvalue().splitlines()
                 if l.startswith("  - ")]
        with open(st, encoding="utf-8") as f:
            return shown, json.load(f)


def in_run_sim_cases():
    """회차 안 제목 유사도 묶기 — 10-11~20 실발송에서 키가 못 묶은 같은 사건과,
    유사도가 높게 나오는 다른 사건(정형 제목·같은 매체)."""
    fail = 0
    cases = [  # (레인, [(제목, 매체)], 함께 나가면 안 되나)
        (NV, [("NVIDIA invests $250 million in UK AI safety research", "NewsBytes"),
              ("Business News | NVIDIA to Invest USD 250 Million in UK AI Safety Research over Five Years",
               "LatestLY")], True),
        (NV, [("Nvidia-backed doubleAI launches AI model that cuts compute costs", "Quartz"),
              ("Nvidia-Backed doubleAI Debuts AI 'Code Execution' Models", "PYMNTS.com")], True),
        (PL, [("Customers Bank Taps Palantir to Rebuild Deposit Onboarding", "Securities.io"),
              ("Customers Bank Taps Palantir Platform for AI Deposit Onboarding", "TOKENPOST")], True),
        (PL, [("Volunteer police chief fired after Palantir probe", "cedarnews.net"),
              ("Chief of Met Police volunteer force sacked over intimate images after Palantir probe",
               "The Mirror")], True),
        # 같은 매체의 정형 제목 — 유사도 0.5지만 다른 나라 투자
        (NV, [("NVIDIA Announces New Investments in France's Startups", "NVIDIA Blog"),
              ("NVIDIA Announces New Investments in the UK Startup Ecosystem", "NVIDIA Blog")], False),
        (NV, [("Nvidia to invest $1 billion over five years in quantum computing and U.S. science",
               "디지털투데이"),
              ("NVIDIA Reportedly Considers $1 Billion Investment in Humanoid Robotics Startup Figure AI",
               "Konsulteer")], False),
        (PL, [("127 Groups Urge Europe to Cut Ties With Palantir", "tovima.com"),
              ("Westpac silent on petition calling on bank to cut ties with Palantir", "Cyber Daily")],
         False),
    ]
    for cfg, fresh, want_merge in cases:
        shown, _ = _replay(cfg, fresh)
        merged = sum(t in shown for t, _ in fresh) == 1
        ok = merged == want_merge
        fail += not ok
        print(f"{'OK  ' if ok else 'FAIL'} 회차안  {fresh[0][0][:44]!r} / {fresh[1][0][:30]!r} → "
              f"{'묶임' if merged else '따로'} (보낸 {len(shown)}건)")

    # 유사도로 묶여 빠진 기사는 이력에 제목만 남는다 → 다음 회차 같은 제목 재수집을 막는다
    fresh = cases[0][1]
    shown, state = _replay(NV, fresh)
    dup = next(t for t, _ in fresh if t not in shown)
    rec = [e for e in state["sent"] if e["title"] == dup.lower()]
    ok = len(rec) == 1 and rec[0]["key"] == []
    fail += not ok
    print(f"{'OK  ' if ok else 'FAIL'} 이력  묶인 기사 제목 기록 {rec[:1]}")
    shown2, _ = _replay(NV, [(dup, "LatestLY")], state)
    ok = shown2 == []
    fail += not ok
    print(f"{'OK  ' if ok else 'FAIL'} 이력  다음 회차 같은 제목 → {'차단' if ok else shown2}")
    return fail


if __name__ == "__main__":
    main()
