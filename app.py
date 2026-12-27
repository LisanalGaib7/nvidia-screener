import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import re
import time
import html
from datetime import datetime, date, timedelta
from concurrent.futures import ThreadPoolExecutor

st.set_page_config(
    page_title="NVIDIA Portfolio Tracker",
    page_icon="🟢",
    layout="wide",
    initial_sidebar_state="auto",  # 데스크탑 펼침 / 모바일 접힘 (자동)
)

if "lang" not in st.session_state:
    # ?lang=en 으로 들어오면 영어로 시작(해외 공유용 링크). 그 밖에는 기존대로 한국어
    st.session_state.lang = "ENG" if st.query_params.get("lang", "").lower().startswith("en") else "KOR"

TRANSLATIONS = {
    # 메트릭
    "metric_holdings":      {"KOR": "현재 13F 보유",                "ENG": "13F Holdings"},
    "metric_invested":      {"KOR": "투자 금액",                     "ENG": "Invested"},
    "metric_invested_excl": {"KOR": "금액 비공개 {n}곳 제외",          "ENG": "{n} excluded, amount not disclosed"},
    "metric_avg_ytd":       {"KOR": "평균 YTD",                     "ENG": "Avg YTD"},
    "metric_near_high":     {"KOR": "52주 고가 대비",               "ENG": "vs 52W High"},
    "tooltip_13f":          {"KOR": "SEC 13F 공시 확인",             "ENG": "SEC 13F Confirmed"},
    "tooltip_invest_rank":  {"KOR": "투자금액 순",                   "ENG": "By Investment Size"},
    "tooltip_ytd_rank":     {"KOR": "YTD 수익률 순",                 "ENG": "By YTD Return"},
    "tooltip_near_high":    {"KOR": "52주 고가 대비 (고가에 가까운 순)", "ENG": "vs 52W High (closest first)"},
    # 섹션 헤더
    "group_new":            {"KOR": "2026 신규 투자",                "ENG": "2026 New Investments"},
    "group_hold":           {"KOR": "기존 보유",                     "ENG": "Current Holdings"},  # 분기는 LAST_13F_QUARTER로 붙임
    "group_partner":        {"KOR": "전략 파트너십",                  "ENG": "Strategic Partnership"},
    "group_exited":         {"KOR": "청산 완료",                     "ENG": "Exited"},
    # 테이블 컬럼
    "col_company":          {"KOR": "기업",                          "ENG": "Company"},
    "col_price":            {"KOR": "현재가",                        "ENG": "Price"},
    "col_daily":            {"KOR": "일간등락",                      "ENG": "Daily"},
    "col_ytd":              {"KOR": "YTD",                          "ENG": "YTD"},
    "col_cap":              {"KOR": "시총",                          "ENG": "Mkt Cap"},
    "col_pe":               {"KOR": "P/E",                          "ENG": "P/E"},
    "col_52w":              {"KOR": "52주범위",                      "ENG": "52W Range"},
    "col_entry":            {"KOR": "진입",                          "ENG": "Entry"},
    "col_exit":             {"KOR": "청산",                          "ENG": "Exit"},
    "col_hold":             {"KOR": "보유",                          "ENG": "Held"},
    # 사이드바
    "sb_show":              {"KOR": "표시 항목",                     "ENG": "Show"},
    "sb_holdings":          {"KOR": "현재 보유 (13F)",               "ENG": "Current Holdings (13F)"},
    "sb_partner":           {"KOR": "전략 파트너십",                  "ENG": "Strategic Partnership"},
    "sb_exited":            {"KOR": "청산 완료",                     "ENG": "Exited"},
    "sb_sort":              {"KOR": "정렬 기준",                     "ENG": "Sort By"},
    "sb_tag_guide":         {"KOR": "태그 가이드",                   "ENG": "Tag Guide"},
    "sb_share":             {"KOR": "공유하기",                      "ENG": "Share"},
    "sb_feedback":          {"KOR": "Feedback",                     "ENG": "Feedback"},
    "sb_sort_invest":       {"KOR": "투자금액",                      "ENG": "Investment"},
    "sb_sort_ytd":          {"KOR": "YTD 수익률",                    "ENG": "YTD Return"},
    "sb_sort_cap":          {"KOR": "시가총액",                      "ENG": "Market Cap"},
    "sb_sort_daily":        {"KOR": "일간 등락률",                   "ENG": "Daily Change"},
    "sb_sort_date":         {"KOR": "투자 날짜",                     "ENG": "Invest Date"},
    # 뉴스탭
    "news_price":           {"KOR": "현재가",                        "ENG": "Price"},
    "news_daily":           {"KOR": "일간등락",                      "ENG": "Daily"},
    "news_title":           {"KOR": "종목별 최신 뉴스",               "ENG": "Latest News by Stock"},
    "news_caption":         {"KOR": "Yahoo Finance 기준",            "ENG": "Source: Yahoo Finance"},
    "news_caption_live":    {"KOR": "시세 Finnhub 실시간 · 뉴스 Yahoo Finance", "ENG": "Quotes Finnhub real-time · News Yahoo Finance"},
    "news_stock":           {"KOR": "종목",                          "ENG": "Stock"},
    "news_loading":         {"KOR": "뉴스 로드 중...",                "ENG": "Loading news..."},
    "news_none":            {"KOR": "뉴스 없음",                     "ENG": "No news found"},
    # 알림 배너
    "alert_title":          {"KOR": "최신 투자 알림",                 "ENG": "Latest Investment Alerts"},
    # 첫 화면 헤드라인과 올해 투자 카드(HERO_V2)
    "yi_kicker":            {"KOR": "SEC 13F와 공시 원문 기준",        "ENG": "From SEC 13F filings and primary disclosures"},
    "yi_title":             {"KOR": "{year}년 상장사 투자 {total}",    "ENG": "{year} public-company commitments: {total}"},
    # 금액 뒤 조사(가/이)는 $25M처럼 끝 글자에 따라 틀리므로 쓰지 않는 문장 구조로
    "yi_deck":              {"KOR": "{n}건 중 가장 많이 투자한 섹터는 {cat}: {names} {k}곳에 {amt} ({pct})",
                             "ENG": "Largest sector of the {n}: {cat}. {names}, {amt} ({pct})"},
    # 보기 칩 + 정렬(사이드바에서 옮김)
    "chip_view":            {"KOR": "보기",                         "ENG": "Show"},
    "chip_current":         {"KOR": "현재 보유",                     "ENG": "Holdings"},
    "chip_sort":            {"KOR": "정렬",                         "ENG": "Sort"},
    "yi_by_cat":            {"KOR": "분야별",                        "ENG": "By sector"},
    "yi_by_cat_sub":        {"KOR": "{year}년 공개 약정 {n}건",        "ENG": "{n} disclosed commitments in {year}"},
    "yi_timeline":          {"KOR": "타임라인",                       "ENG": "Timeline"},
    "yi_timeline_sub":      {"KOR": "점 색은 분야, 크기는 약정액",        "ENG": "Dot color = sector, size = amount"},
    "yi_timeline_sub_m":    {"KOR": "색은 분야",                      "ENG": "Color = sector"},
    "yi_each":              {"KOR": "각 {amt}",                      "ENG": "{amt} each"},
    "yi_note":              {"KOR": "{names} {k}곳은 투자금 비공개로 제외",
                             "ENG": "{names}: excluded, investment amount not disclosed"},
    # 13F 탭
    "filings_title":        {"KOR": "NVIDIA 13F 공시 히스토리",       "ENG": "NVIDIA 13F Filing History"},
    "filings_caption":      {"KOR": "SEC EDGAR 13F 기반 · 글로벌 주요 언론 교차검증 · 미확인 항목은 별도 표기",
                             "ENG": "Based on SEC EDGAR 13F · Cross-verified with global media · Unconfirmed items marked separately"},
    "timeline_title":       {"KOR": "공시 타임라인",                  "ENG": "Filing Timeline"},
    "filings_company":      {"KOR": "기업",                          "ENG": "Company"},
    "filings_type":         {"KOR": "변동 유형",                     "ENG": "Change Type"},
    "filings_xaxis":        {"KOR": "공시일",                        "ENG": "Filing Date"},
    # 퍼포먼스 탭
    "perf_ytd_start":       {"KOR": "YTD 시작",                     "ENG": "YTD Start"},
    "perf_yaxis":           {"KOR": "정규화 주가 (100=YTD시작)",      "ENG": "Normalized Price (100=YTD Start)"},
    # 섹터 탭
    "ptd_fmv_note":         {"KOR": "투자 금액 비공개 · 9/30 기준 지분 가치", "ENG": "Amount invested not disclosed · stake value as of 9/30"},
    "basis_toggle_label":   {"KOR": "기준",                          "ENG": "Basis"},
    "basis_committed":      {"KOR": "투자 금액",                      "ENG": "Invested"},
    "basis_fmv":            {"KOR": "보유 가치",                      "ENG": "Stake Value"},
    "basis_excl_committed": {"KOR": "금액 비공개로 제외: ",            "ENG": "Excluded, amount not disclosed: "},
    "basis_excl_fmv":       {"KOR": "13F에 안 잡혀 제외: ",           "ENG": "Excluded, not in 13F: "},
    "basis_fmv_nbis_note":  {"KOR": "※ NBIS는 보통주만 반영. 워런트까지 넣으면 실제 지분은 9.3%", "ENG": "※ NBIS shows common stock only. Including warrants, the actual stake is 9.3%"},
    "sector_count":         {"KOR": "섹터별 투자액 비중", "ENG": "Investment by Sector"},
    "sector_invest":        {"KOR": "종목별 투자액 비중", "ENG": "Investment by Holding"},
    "vc_toggle":            {"KOR": "이 종목들이 왜 함께 묶였을까요? (밸류체인 보기)", "ENG": "Why are these companies grouped together? (View value chain)"},
    "vc_stage_supply":      {"KOR": "공급",       "ENG": "Supply"},
    "vc_stage_core":        {"KOR": "데이터센터 본체", "ENG": "Data center core"},
    "vc_stage_intra":       {"KOR": "광연결",     "ENG": "Optical interconnect"},
    "vc_stage_ext":         {"KOR": "이동통신망",  "ENG": "Mobile network"},
    "vc_desc_supply":       {"KOR": "칩 설계·제조", "ENG": "Chip design & mfg"},
    "vc_desc_core":         {"KOR": "NVIDIA GPU가 실제로 도는 곳", "ENG": "Where NVIDIA GPUs actually run"},
    "vc_desc_intra":        {"KOR": "랙 안팎 데이터 전송", "ENG": "Data transfer within & between racks"},
    "vc_desc_ext":          {"KOR": "5G·6G 기지국에 AI 통합", "ENG": "AI integrated into 5G/6G base stations"},
    "vc_empty":             {"KOR": "해당 없음",   "ENG": "None"},
    "vc_aria":              {"KOR": "NVIDIA 포트폴리오 종목을 데이터센터 밸류체인 단계별로 배치한 흐름도: 반도체 설계·제조에서 데이터센터 인프라, 광 인터커넥트, 통신까지",
                              "ENG": "Flow diagram placing NVIDIA portfolio holdings along the data center value chain: from chip design and manufacturing through data center infrastructure, optical interconnect, to telecom"},
    # 사이드바 데이터
    "sb_data_sources":      {"KOR": "데이터 출처",                   "ENG": "Data Sources"},
    "sb_media":             {"KOR": "글로벌 주요 언론 교차검증",       "ENG": "Global Media Cross-verification"},
    "sb_disclaimer":        {"KOR": "투자 조언 아님",              "ENG": "Not Financial Advice"},
    # 통합 '데이터' 섹션 (라벨:값)
    "sb_data_title":        {"KOR": "데이터",                       "ENG": "DATA"},
    "sb_row_quote":         {"KOR": "시세",                         "ENG": "Quotes"},
    "sb_row_filing":        {"KOR": "공시",                         "ENG": "Filings"},
    "sb_row_asof":          {"KOR": "기준일",                       "ENG": "As of"},
    "sb_row_fund":          {"KOR": "펀더멘털",                      "ENG": "Fundamentals"},
    "sb_fund_snap_v":       {"KOR": "전일 스냅샷",                   "ENG": "Prev-close snapshot"},
    "sb_quote_fallback":    {"KOR": "Yahoo · 전일 종가",             "ENG": "Yahoo · prev close"},
    # 헤더 방문자 배지
    "vis_online":           {"KOR": "접속 {n}명",                    "ENG": "{n} online"},
    "vis_total":            {"KOR": "누적 {x}",                     "ENG": "{x} total"},
    "sb_delay":             {"KOR": "Data: Yahoo Finance", "ENG": "Data: Yahoo Finance"},
    "sb_asof":              {"KOR": "전일 종가 기준", "ENG": "Prev. close"},
    "sb_src_live":          {"KOR": "주가 실시간 · Finnhub", "ENG": "Live quotes · Finnhub"},
    "sb_src_close":         {"KOR": "장 마감 종가 · Finnhub", "ENG": "Market closed · Finnhub"},
    "sb_fund_snap":         {"KOR": "시총·PER 등은 전일 기준", "ENG": "Mkt cap·P/E as of prev close"},
    "sb_refresh":           {"KOR": "↻ 새로고침",                    "ENG": "↻ Refresh"},
    "csv_export":           {"KOR": "⬇ CSV 내보내기",                 "ENG": "⬇ Export CSV"},
    # 피드백
    "fb_type":              {"KOR": "유형",                          "ENG": "Type"},
    "fb_rating":            {"KOR": "만족도",                        "ENG": "Rating"},
    "fb_content":           {"KOR": "내용",                          "ENG": "Content"},
    "fb_content_ph":        {"KOR": "예) INTC 투자금액이 다릅니다 / OO 기업도 추가해주세요",
                             "ENG": "e.g. INTC investment amount is incorrect / Please add XX company"},
    "fb_name":              {"KOR": "닉네임 (선택)",                  "ENG": "Nickname (optional)"},
    "fb_name_ph":           {"KOR": "익명",                          "ENG": "Anonymous"},
    "fb_submit":            {"KOR": "제출하기",                       "ENG": "Submit"},
    "fb_empty":             {"KOR": "내용을 입력해주세요.",            "ENG": "Please enter your feedback."},
    "fb_ok":                {"KOR": "피드백 감사합니다!",              "ENG": "Thank you for your feedback!"},
    "fb_cat_data":          {"KOR": "데이터 오류 제보",               "ENG": "Data Error Report"},
    "fb_cat_new":           {"KOR": "신규 투자 제보",                 "ENG": "New Investment Tip"},
    "fb_cat_feat":          {"KOR": "기능 요청",                     "ENG": "Feature Request"},
    "fb_cat_bug":           {"KOR": "버그 신고",                     "ENG": "Bug Report"},
    "fb_cat_etc":           {"KOR": "기타 의견",                     "ENG": "Other"},
    # 로딩
    "loading":              {"KOR": "실시간 주가 데이터 로드 중...",   "ENG": "Loading live market data..."},
    # 변동 유형
    "change_new":           {"KOR": "신규",  "ENG": "New"},
    "change_increase":      {"KOR": "증가",  "ENG": "Increase"},
    "change_decrease":      {"KOR": "감소",  "ENG": "Decrease"},
    "change_exit":          {"KOR": "청산",  "ENG": "Exit"},
    "change_hold":          {"KOR": "유지",  "ENG": "Hold"},
    # 퍼포먼스 탭 제목
    "perf_title":           {"KOR": "YTD 주가 성과 비교",             "ENG": "YTD Price Performance Comparison"},
    # 태그 가이드
    "tag_core_desc":        {"KOR": "$1B 이상 직접 지분투자<br>SEC 13F 공시 확인",
                             "ENG": "Direct equity investment $1B+<br>SEC 13F filing confirmed"},
    "tag_new_desc":         {"KOR": "투자 발표 후 12개월 이내<br>신규 진입 종목",
                             "ENG": "Within 12 months of announcement<br>New entry"},
    "tag_seed_desc":        {"KOR": "$1B 미만 소규모 전략투자<br>또는 IPO 참여",
                             "ENG": "Strategic investment under $1B<br>or IPO participation"},
    "tag_partner_desc":     {"KOR": "지분투자 없는<br>공식 전략 파트너십",
                             "ENG": "Official strategic partnership<br>without equity investment"},
    "tag_exited_desc":      {"KOR": "과거 보유 후<br>완전 청산 완료",
                             "ENG": "Fully liquidated<br>from prior holdings"},
    # 기타
    "no_news":              {"KOR": "최근 뉴스가 없습니다.",           "ENG": "No recent news found."},
    "footer_delay":         {"KOR": "Yahoo Finance · 전일 종가 기준",   "ENG": "Yahoo Finance · Prev. close"},
    "footer_live":          {"KOR": "시세 Finnhub · 펀더멘털 Yahoo 스냅샷", "ENG": "Quotes Finnhub · Fundamentals Yahoo snapshot"},
    "detail_basis":         {"KOR": "투자 근거",                      "ENG": "Investment Basis"},
}

def t(key):
    lang = st.session_state.get("lang", "KOR")
    return TRANSLATIONS.get(key, {}).get(lang, key)

# ── Google Analytics 4 ───────────────────────────────────────────────────────
# components.html srcdoc iframe은 null-origin → GA4 히트가 Google에 안 나감.
# window.parent(앱 iframe, same-origin)에 스크립트를 직접 주입.
import streamlit.components.v1 as components
components.html("""
<script>
(function() {
  var p = window.parent;
  if (!p || p.gaInjected) return;
  p.gaInjected = true;
  var s = p.document.createElement('script');
  s.async = true;
  s.src = 'https://www.googletagmanager.com/gtag/js?id=G-BEQNGDCDKC';
  p.document.head.appendChild(s);
  p.dataLayer = p.dataLayer || [];
  p.gtag = function(){ p.dataLayer.push(arguments); };
  p.gtag('js', new Date());
  p.gtag('config', 'G-BEQNGDCDKC', {
    'page_location': 'https://nvidiascreener.streamlit.app/',
    'page_title': 'NVIDIA Portfolio Tracker'
  });
})();
</script>
""", height=0)

# ── 디자인 토큰 (새 UI 요소를 추가할 때 여기부터 볼 것) ──────────────────────
# 색·폰트 크기·반경·굵기·여백의 전체 허용 값과 근거는 레포 루트 DESIGN.md가 정본(SSOT).
# 여기 없는 값이 필요하면 그 자리에서 새로 만들지 말고 DESIGN.md를 먼저 고칠 것.
# 요약 — 강조 예산: 브랜드 그린(#76b900)은 1차(탭 활성)와 데이터(상승)에서만 쓰고,
# 2차(토글·필터)·3차(캡션·라벨)에는 금지. 기본값 조합(캡슐 radius + 채도 100% 채우기 +
# 굵은 글씨)은 피한다 — 결정을 안 한 티가 나고 2차가 1차보다 강해지는 원인이 된다.
st.markdown("""
<style>
  /* ── 기본 배경 ── */
  .stApp, .main, section[data-testid="stSidebar"] > div:first-child {
    background-color: #080808;
  }
  section[data-testid="stSidebar"] { background-color: #0e0e0e; border-right: 1px solid #1a1a1a; }

  /* ── 사이드바 펼침 토글 (접힘 상태에서만 노출 = 주로 모바일) ── */
  /* Streamlit 1.57: 컨트롤은 button[data-testid="stExpandSidebarButton"] 자체,
     아이콘은 머티리얼 폰트(stIconMaterial). 구버전 testid도 함께 커버. */
  button[data-testid="stExpandSidebarButton"],
  [data-testid="stSidebarCollapsedControl"] button,
  [data-testid="collapsedControl"] button {
    width: 40px !important;
    height: 40px !important;
    border-radius: 10px !important;  /* radius-lg로 수렴(이전 9px) */
    background: #0e0e0e !important;
    border: 1.5px solid #76b900 !important;
    animation: sb-pulse 1.6s ease-in-out infinite;
    position: relative !important;
    overflow: hidden;
  }
  /* 기본 화살표 아이콘(머티리얼 폰트 / svg) 숨김 */
  button[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"],
  button[data-testid="stExpandSidebarButton"] svg,
  [data-testid="stSidebarCollapsedControl"] button [data-testid="stIconMaterial"],
  [data-testid="collapsedControl"] button [data-testid="stIconMaterial"],
  [data-testid="stSidebarCollapsedControl"] button svg,
  [data-testid="collapsedControl"] button svg { display: none !important; }
  /* ☰ 햄버거로 교체 */
  button[data-testid="stExpandSidebarButton"]::after,
  [data-testid="stSidebarCollapsedControl"] button::after,
  [data-testid="collapsedControl"] button::after {
    content: "☰";
    position: absolute;
    top: 50%; left: 50%;
    transform: translate(-50%, -50%);
    color: #76b900 !important;
    font-size: 20px;
    line-height: 1;
  }
  @keyframes sb-pulse {
    0%, 100% { box-shadow: 0 0 0 0 rgba(118,185,0,0.5); }
    50%      { box-shadow: 0 0 0 8px rgba(118,185,0,0); }
  }

  /* ── 상단 툴바: Share(라벨)만 남기고 아이콘 액션(편집·GitHub·⋮ 등) 숨김 ── */
  /* Share는 stToolbarActionButtonLabel, 나머지는 stToolbarActionButtonIcon 보유 → :has로 구분 */
  [data-testid="stToolbarActionButton"]:has([data-testid="stToolbarActionButtonIcon"]) {
    display: none !important;
  }

  /* ── 타이포그래피 ── */
  html, body, [class*="css"] { font-family: 'Inter', 'SF Pro Display', system-ui, sans-serif; }
  h1 { color: #f0f1ef !important; font-size: 1.7rem !important; font-weight: 600 !important; letter-spacing: -0.5px !important; }
  h2 { color: #c3c9d1 !important; font-size: 1.1rem !important; font-weight: 500 !important; letter-spacing: 0 !important; }
  h3 { color: #9aa3b0 !important; font-size: 0.8rem !important; font-weight: 600 !important;
       letter-spacing: 0.3px !important; }
  /* 본문 단락. 이전 #606060은 대비 3.18:1로 WCAG AA(4.5:1) 미달이라 실제로 안 읽혔다.
     게다가 Streamlit은 위젯 라벨(탭·토글 텍스트)도 <p>로 감싸는데 여기 !important가
     걸려 있어, 버튼에 지정한 색·크기를 전부 덮어썼다(탭이 13px 의도와 달리 14px로 렌더).
     위젯 안쪽 <p>는 아래 각 위젯 블록에서 inherit으로 되돌린다. */
  p, .stMarkdown p { color: #9aa3b0 !important; font-size: 0.88rem; line-height: 1.6; }

  /* ── 강조 텍스트 ── */
  .txt-primary   { color: #f0f1ef; }
  .txt-secondary { color: #9aa3b0; }
  .txt-accent    { color: #76b900; font-weight: 600; }
  .txt-gold      { color: #c87f00; font-weight: 600; }
  .txt-dim       { color: #828a94; font-size: 0.75rem; letter-spacing: 0.3px; }

  /* ── 신규 투자 알림 배너 ── */
  @keyframes banner-snap {
    0%   { opacity: 0; transform: translateY(-8px); }
    60%  { opacity: 1; transform: translateY(2px); }
    100% { opacity: 1; transform: translateY(0); }
  }
  .alert-banner {
    background: #0e0e0e;
    border: 1px solid #2a2200;
    border-left: 3px solid #c87f00;
    border-radius: 6px;
    padding: 14px 20px;
    margin-bottom: 20px;
    animation: banner-snap 0.25s cubic-bezier(0.22, 1, 0.36, 1) both;
  }
  .alert-title { color: #c87f00; font-size: 0.7rem; font-weight: 600;
                 letter-spacing: 0.8px; text-transform: uppercase; margin: 0 0 10px; }
  .alert-item  { display: flex; align-items: baseline; gap: 10px; padding: 7px 0; font-size: 0.84rem; line-height: 1.5; }
  .alert-item + .alert-item { border-top: 1px solid #1a1a1a; }
  .alert-date  { color: #828a94; font-size: 0.72rem; min-width: 82px; flex-shrink: 0; font-variant-numeric: tabular-nums; }
  .alert-co    { color: #f0f1ef; font-weight: 600; }
  .alert-desc  { color: #9aa3b0; }

  /* ── 첫 화면 헤드라인 + 올해 투자 카드 (HERO_V2) — 값은 DESIGN.md 토큰만 ── */
  .yi-hero { display: flex; flex-direction: column; gap: 8px; max-width: 860px; margin: 4px 0 24px; }
  .yi-kicker { color: #828a94; font-size: 12px; }
  .yi-hero-title { margin: 0; color: #f0f1ef; font-size: 32px; font-weight: 600; letter-spacing: -0.5px; line-height: 1.25; }
  .yi-hero-title .yi-amt { color: #c87f00; }
  .yi-deck { margin: 0; color: #9aa3b0; font-size: 15px; line-height: 1.6; }
  .yi-card { background: #0e0e0e; border: 1px solid #2a2d33; border-radius: 6px; padding: 16px 24px 20px;
             display: flex; flex-direction: column; gap: 16px; margin-bottom: 24px; }
  .yi-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 8px; }
  .yi-h { margin: 0; color: #f0f1ef; font-size: 15px; font-weight: 600; }
  .yi-sub { color: #828a94; font-size: 12px; }
  .yi-bar { display: flex; height: 16px; border-radius: 3px; overflow: hidden; gap: 4px; }
  .yi-bar > div { min-width: 4px; }
  .yi-row { display: grid; grid-template-columns: 12px minmax(0, 150px) 64px 44px minmax(0, 1fr); gap: 12px;
            align-items: baseline; padding: 8px 0; border-bottom: 1px solid #1a1a1a; font-size: 13px; }
  .yi-sw { width: 10px; height: 10px; border-radius: 3px; align-self: center; }
  .yi-cat { color: #f0f1ef; font-weight: 600; }
  .yi-num { color: #c87f00; text-align: right; }
  .yi-pct { color: #828a94; text-align: right; }
  .yi-mem { color: #9aa3b0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .yi-tl { border-top: 1px solid #2a2d33; padding-top: 16px; display: flex; flex-direction: column; gap: 8px; }
  .yi-zone { position: relative; }
  .yi-axis { position: relative; height: 1px; background: #2a2d33; }
  .yi-tick { position: absolute; top: -3px; width: 1px; height: 7px; background: #2a2d33; }
  .yi-dot { position: absolute; top: 0; border-radius: 50%; transform: translate(-50%, -50%); box-shadow: 0 0 0 3px #0e0e0e; }
  .yi-ev { position: absolute; display: flex; flex-direction: column; }
  .yi-ev.up { bottom: 0; } .yi-ev.down { top: 0; }
  .yi-ev.c { transform: translateX(-50%); align-items: center; }
  .yi-ev.s { align-items: flex-start; }
  .yi-ev.e { transform: translateX(-100%); align-items: flex-end; }
  .yi-stem { flex-grow: 1; width: 1px; background: #2a2d33; }
  .yi-lab { white-space: nowrap; line-height: 1.35; }
  .yi-ev.c .yi-lab { text-align: center; } .yi-ev.e .yi-lab { text-align: right; }
  .yi-lab b { display: block; color: #f0f1ef; font-size: 13px; font-weight: 600; }
  .yi-lab span { color: #c87f00; font-size: 12px; }
  .yi-lab i { color: #828a94; font-style: normal; }
  .yi-month { position: absolute; color: #828a94; font-size: 11px; }
  .yi-note { color: #828a94; font-size: 11px; }
  .yi-list { display: flex; flex-direction: column; }
  .yi-li { display: grid; grid-template-columns: 44px 12px minmax(0, 1fr) auto; gap: 8px; align-items: baseline;
           padding: 8px 0; border-bottom: 1px solid #1a1a1a; font-size: 13px; }
  .yi-li .yi-d { color: #828a94; font-size: 12px; }
  .yi-li .yi-n { color: #f0f1ef; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

  /* ── 배지 ── */
  .badge-core    { background: transparent; color: #4a90d9; border: 1px solid #1e3a5f;
                   border-radius: 3px; padding: 1px 7px; font-size: 0.65rem; font-weight: 600;
                   letter-spacing: 0.8px; text-transform: uppercase; }
  .badge-new     { background: transparent; color: #c87f00; border: 1px solid #3d2600;
                   border-radius: 3px; padding: 1px 7px; font-size: 0.65rem; font-weight: 600;
                   letter-spacing: 0.8px; text-transform: uppercase; }
  .badge-seed    { background: transparent; color: #76b900; border: 1px solid #2a3f00;
                   border-radius: 3px; padding: 1px 7px; font-size: 0.65rem; font-weight: 600;
                   letter-spacing: 0.8px; text-transform: uppercase; }
  /* badge-watch/partner/exited 이전 색(#555/#7c5cbf/#333)은 10.4px bold라 large-text
     예외(14pt bold 이상)에 못 들어가는데 대비가 각각 2.69/3.95/1.59:1로 AA 미달이었다.
     동일 색감을 유지하면서 4.5:1 이상으로 교체(2026-08-18). */
  .badge-watch   { background: transparent; color: #828a94; border: 1px solid #1a1a1a;
                   border-radius: 3px; padding: 1px 7px; font-size: 0.65rem; font-weight: 600;
                   letter-spacing: 0.8px; text-transform: uppercase; }
  .badge-partner { background: transparent; color: #9370d8; border: 1px solid #2a1a4a;
                   border-radius: 3px; padding: 1px 7px; font-size: 0.65rem; font-weight: 600;
                   letter-spacing: 0.8px; text-transform: uppercase; }
  .badge-exited  { background: transparent; color: #828a94; border: 1px solid #1a1a1a;
                   border-radius: 3px; padding: 1px 7px; font-size: 0.65rem; font-weight: 600;
                   letter-spacing: 0.8px; text-transform: uppercase; text-decoration: line-through; }

  /* ── 수익률 색상 ── */
  .positive { color: #5a9e3a; font-weight: 600; }
  .negative { color: #e05656; font-weight: 600; }  /* 이전 #a03030은 배경 대비 2.8:1로 AA 미달, 13F 감소색과 통일 */

  /* ── 뉴스 카드 ── */
  .news-card {
    background: #0e0e0e;
    border: 1px solid #1a1a1a;
    border-left: 2px solid #76b900;
    border-radius: 3px;
    padding: 12px 16px;
    margin-bottom: 6px;
  }
  .news-title { color: #c3c9d1; font-size: 0.88rem; font-weight: 500; line-height: 1.4; }
  .news-meta  { color: #828a94; font-size: 0.72rem; margin-top: 4px; letter-spacing: 0.3px; }

  /* ── 13F 공시 카드 ── */
  .filing-row {
    background: #0e0e0e;
    border: 1px solid #14161a;
    border-radius: 3px;
    padding: 10px 16px;
    margin-bottom: 4px;
  }
  .filing-new      { border-left: 3px solid #22c55e !important; }
  .filing-increase { border-left: 3px solid #4a90d9 !important; }
  .filing-decrease { border-left: 3px solid #e05656 !important; }
  .filing-exit     { border-left: 3px solid #8b949e !important; }
  .filing-hold     { border-left: 3px solid #6366f1 !important; }

  /* ── 지표 카드 ── */
  div[data-testid="stMetricValue"] { color: #76b900 !important; font-size: 1.6rem !important; font-weight: 600 !important; letter-spacing: -0.5px; }
  div[data-testid="stMetricLabel"] { color: #828a94 !important; font-size: 0.68rem !important;
                                     text-transform: uppercase; letter-spacing: 0.8px; }
  div[data-testid="stMetric"] {
    background: linear-gradient(160deg, #0e0e0e, #080808) !important;
    border: 1px solid #1a1a1a !important;
    border-top: 1px solid #2a2d33 !important;
    border-radius: 6px; padding: 18px !important;
  }

  /* ── 팝오버 ── */
  div[data-testid="stPopover"] button {
    background: transparent !important;
    border: 1px solid #2a2d33 !important;
    color: #828a94 !important;
    border-radius: 3px !important;
    font-size: 0.68rem !important;
    letter-spacing: 0.8px;
    padding: 2px 8px !important;
    text-transform: uppercase;
    transition: all 0.15s;
  }
  div[data-testid="stPopover"] button:hover {
    border-color: #76b900 !important;
    color: #76b900 !important;
  }
  div[data-testid="stPopoverBody"] {
    background: #0e0e0e !important;
    border: 1px solid #20242b !important;
    border-radius: 6px !important;
    padding: 16px !important;
    min-width: 320px !important;
    max-width: 400px !important;
  }


  /* ⚠️ segmented_control/pills는 Streamlit 버전마다 내부 DOM이 다르다 — 셀렉터를 반드시 병기할 것.
       ~1.57 (baseweb):   div[data-baseweb="button-group"] / button[data-testid="stBaseButton-segmented_control(Active)"]
       1.61~ (react-aria): div[role="radiogroup"]           / button[data-variant="segmented_control"] + [data-selected="true"]
     한쪽만 쓰면 다른 버전에선 매칭이 0건이라 CSS가 통째로 무시되고 Streamlit 기본 박스 탭이 노출된다
     (2026-08-17: requirements가 streamlit>=1.40으로 열려 있어 클라우드가 1.61로 올라가며 실제로 발생).
     그래서 requirements.txt는 버전 고정 — 올릴 땐 로컬에서 이 3곳(탭·기준토글·13F필) 먼저 확인. */
  .st-key-main_tabs div[data-testid="stButtonGroup"] { position: relative !important; }
  .st-key-main_tabs div[data-testid="stButtonGroup"] > div[data-baseweb="button-group"],
  .st-key-main_tabs div[data-testid="stButtonGroup"] > div[role="radiogroup"] {
    border: none !important; border-bottom: 1px solid rgba(255,255,255,0.09) !important;
    border-radius: 0 !important; background: transparent !important;
    gap: 22px !important; padding: 0 !important;
    flex-wrap: nowrap !important; overflow-x: auto !important;
    scrollbar-width: none !important;
  }
  .st-key-main_tabs div[data-testid="stButtonGroup"] > div[data-baseweb="button-group"]::-webkit-scrollbar,
  .st-key-main_tabs div[data-testid="stButtonGroup"] > div[role="radiogroup"]::-webkit-scrollbar { display: none !important; }
  /* 라벨은 문장형 13px. 대문자+넓은 자간은 폭을 19% 더 먹으면서 정보를 안 늘려
     모바일에서 뒤 두 탭이 화면 밖으로 밀려났었다(375px 가용 343 vs 필요 461).
     대문자는 알림 배너 제목·배지 같은 눈썹 라벨에만 남겨 위계도 분리. */
  .st-key-main_tabs button[data-testid^="stBaseButton-segmented_control"],
  .st-key-main_tabs button[data-variant="segmented_control"] {
    color: #9aa3b0 !important;  /* 대비 7.87:1 — 탭바 전체를 '조작 요소'로 인식시키려 한 단계 밝힘 */
    font-size: 0.8125rem !important; font-weight: 500 !important;
    letter-spacing: 0 !important; text-transform: none !important;
    padding: 13px 1px !important; min-height: 44px !important;  /* 터치 타깃 하한 */
    background: transparent !important; border: none !important;
    border-bottom: 2px solid transparent !important;
    border-radius: 0 !important; box-shadow: none !important; white-space: nowrap !important;
    flex-shrink: 0 !important;  /* 자연 폭 유지 → 압축(글자 잘림) 대신 넘치면 가로 스크롤 */
    position: relative !important;
    transition: color 0.2s ease, border-color 0.2s ease !important;
  }
  /* 라벨 <p>가 전역 p 규칙(#9aa3b0 !important, 14px)에 덮이지 않게 되돌린다.
     font-size는 inherit이면 버튼이 아니라 중간 마크다운 컨테이너(14px)를 물어오므로 명시. */
  .st-key-main_tabs button[data-testid^="stBaseButton-segmented_control"] p,
  .st-key-main_tabs button[data-variant="segmented_control"] p {
    color: inherit !important; font-family: inherit !important;
    font-weight: inherit !important; font-size: 0.8125rem !important;
  }
  .st-key-main_tabs button[data-testid="stBaseButton-segmented_control"]:hover,
  .st-key-main_tabs button[data-variant="segmented_control"]:not([data-selected="true"]):hover {
    color: #c3c9d1 !important; background: transparent !important;  /* 기본색을 밝힌 만큼 hover도 위로 */
  }
  .st-key-main_tabs button[data-testid="stBaseButton-segmented_controlActive"],
  .st-key-main_tabs button[data-variant="segmented_control"][data-selected="true"] {
    color: #f0f1ef !important;
    font-weight: 600 !important;
    background: transparent !important;
    border-bottom: 2px solid #76b900 !important;
  }
  /* 활성 밑줄 글로우 — 버튼 자체는 box-shadow:none을 유지해야 하므로 ::after로 얹음 */
  .st-key-main_tabs button[data-testid="stBaseButton-segmented_controlActive"]::after,
  .st-key-main_tabs button[data-variant="segmented_control"][data-selected="true"]::after {
    content: ""; position: absolute; left: 0; right: 0; bottom: -2px; height: 2px;
    background: #76b900; box-shadow: 0 0 10px rgba(118,185,0,0.55);
    pointer-events: none;
  }

  /* sector_basis 토글 — 세그먼트 트랙(S1, 2026-08-18). 강조 예산 원칙: 브랜드 그린은
     '지금 어디 있나(탭)'와 '상승' 두 곳에만 쓰고, 2차 필터는 표면 밝기 차이로만 선택
     상태를 표현한다. 이전 필(캡슐+그린 전면 채우기) 버전은 활성 상태 잉크가 2,618px²로
     활성 탭 밑줄(91px²)의 29배였고, 그린이 여러 역할을 겸하며 뜻을 잃었었다. */
  .st-key-sector_basis div[data-testid="stButtonGroup"] > div[data-baseweb="button-group"],
  .st-key-sector_basis div[data-testid="stButtonGroup"] > div[role="radiogroup"] {
    display: inline-flex !important; border: 1px solid #1a1a1a !important; background: #0e0e0e !important;
    border-radius: 6px !important; gap: 2px !important; padding: 3px !important;
  }
  .st-key-sector_basis button[data-testid^="stBaseButton-segmented_control"],
  .st-key-sector_basis button[data-variant="segmented_control"] {
    color: #9aa3b0 !important; font-size: 0.78125rem !important; font-weight: 500 !important;
    letter-spacing: 0 !important; text-transform: none !important;
    padding: 6px 13px !important; background: transparent !important;
    border: none !important; border-radius: 6px !important;
    box-shadow: none !important; transition: color 0.2s ease, background 0.2s ease, box-shadow 0.2s ease !important;
  }
  .st-key-sector_basis button[data-testid^="stBaseButton-segmented_control"] p,
  .st-key-sector_basis button[data-variant="segmented_control"] p {
    color: inherit !important; font-family: inherit !important;
    font-weight: inherit !important; font-size: 0.78125rem !important;
  }
  .st-key-sector_basis button[data-testid="stBaseButton-segmented_control"]:hover,
  .st-key-sector_basis button[data-variant="segmented_control"]:not([data-selected="true"]):hover {
    color: #c3c9d1 !important;
  }
  .st-key-sector_basis button[data-testid="stBaseButton-segmented_controlActive"],
  .st-key-sector_basis button[data-variant="segmented_control"][data-selected="true"] {
    color: #f0f1ef !important; font-weight: 600 !important;
    background: #20242b !important; box-shadow: inset 0 0 0 1px #2a2d33 !important;
  }
  /* "기준" 라벨을 3차 눈썹으로 — 이전엔 14px로 토글 글자(11.5px)보다 커서 위계가 역전돼 있었음 */
  .st-key-sector_basis label[data-testid="stWidgetLabel"] p {
    color: #828a94 !important; font-size: 0.656rem !important; font-weight: 600 !important;
    letter-spacing: 0.8px !important; text-transform: uppercase !important;
  }
  /* 모바일은 간격을 좁혀 5개를 한 화면에 (360px 가용 328 vs 간격 12px일 때 필요 321).
     예전엔 잘린 탭을 알리려 우측에 '›' 그라데이션을 뒀는데, 이제 안 잘리므로 제거.
     더 좁은 화면 대비 가로 스크롤(nowrap + overflow-x:auto)은 안전판으로 남겨둠. */
  @media (max-width: 640px) {
    .st-key-main_tabs div[data-testid="stButtonGroup"] > div[data-baseweb="button-group"],
    .st-key-main_tabs div[data-testid="stButtonGroup"] > div[role="radiogroup"] {
      gap: 12px !important;
    }
  }

  /* 탭 전환 시 콘텐츠 페이드인 — 탭 본문을 active_tab-keyed 컨테이너(tabbodyN)로 감싸
     매 전환마다 강제 remount → 제목·표·차트가 일제히 떠오름. (형제 셀렉터로는 React가
     같은 타입 요소를 재사용해 개별 요소엔 애니가 안 걸려 차트만 페이드됐었음.)
     opacity만 사용(transform 금지: stacking context로 차트 툴팁 가림 버그 방지).
     같은 탭 내 위젯 조작은 key 불변이라 remount 안 돼 안 깜빡임. */
  [class*="st-key-tabbody"] { animation: nvChartFade 0.45s ease both; }
  @keyframes nvChartFade { from { opacity: 0 } to { opacity: 1 } }

  /* 섹터 탭 — 데이터센터 밸류체인 흐름도 (expander 안, 파이차트 위) */
  .vc-flow { display: flex; flex-wrap: wrap; align-items: stretch; gap: 0; }
  .vc-box {
    border: 1.5px solid; border-radius: 10px; padding: 12px 14px; min-width: 140px;  /* radius-lg로 수렴(이전 8px) */
    flex: 1 1 140px; background: rgba(255,255,255,0.015);
  }
  .vc-box-empty { border-style: dashed; }
  .vc-stage-lbl { font-size: 9px; color: #828a94; text-transform: uppercase; letter-spacing: 0.8px; margin-bottom: 6px; }
  .vc-name { font-size: 12.5px; font-weight: 500; margin-bottom: 4px; }
  .vc-amt { font-size: 17px; font-weight: 500; font-variant-numeric: tabular-nums; margin-bottom: 2px; }
  .vc-amt.vc-empty { font-size: 12.5px; color: #828a94; font-weight: 400; }
  .vc-tickers { font-size: 10px; color: #c3c9d1; margin-bottom: 6px; }
  .vc-desc { font-size: 9.5px; color: #9aa3b0; }
  .vc-arrow { align-self: center; flex: 0 0 auto; width: 28px; height: 20px; position: relative; }
  .vc-arrow::after {
    content: "\\2192"; position: absolute; left: 50%; top: 50%;
    transform: translate(-50%, -50%); color: #828a94; font-size: 16px;
  }
  @media (max-width: 640px) {
    .vc-flow { flex-direction: column; }
    .vc-box { flex-basis: auto; }
    .vc-arrow { width: 100%; height: 24px; }
    .vc-arrow::after { content: "\\2193"; }
  }

  /* ── 사이드바 텍스트 ── */
  .stSidebar h2, .stSidebar h3 { color: #f0f1ef !important; }
  .stSidebar p, .stSidebar label { color: #828a94 !important; }
  .stSidebar li { color: #828a94 !important; }
  .stSidebar .stSelectbox label, .stSidebar .stMultiSelect label { color: #828a94 !important; font-size:0.72rem !important; letter-spacing:0.8px; text-transform:uppercase; }

  /* ── 버튼 (일반 + 다운로드 통일) ── */
  .stButton > button, .stDownloadButton > button {
                       background: transparent !important; border: 1px solid #20242b !important;
                       color: #828a94 !important; border-radius: 3px !important; font-size: 0.75rem !important;
                       letter-spacing: 0; transition: all 0.2s; font-weight: 400 !important; }
  .stButton > button:hover, .stDownloadButton > button:hover {
                       border-color: #76b900 !important; color: #76b900 !important; }

  /* ── 언어 토글(KOR/ENG) — 세그먼트 트랙(2026-08-18, sector_basis와 동일 어휘로 통일) ──
     이전엔 캡슐(radius 20px) + weight 800 + 자간 2px + 선택 시 오렌지 그라디언트 풀칠로
     금지 목록 3개(캡슐, 굵기, 자간)를 동시 위반했었다. 언어 선택은 2차 필터와 같은 성격
     (강조 예산상 브랜드색·상태색을 안 쓰는 등급)이라 다른 토글들과 같은 트랙 스타일로 교체.
     셀렉터는 구/신 Streamlit 버전 병기(위 segmented_control 블록 상단 주석 참고). */
  .st-key-lang_pills [data-testid="stButtonGroup"] > div[data-baseweb="button-group"],
  .st-key-lang_pills [data-testid="stButtonGroup"] > div[role="radiogroup"] {
    display: inline-flex !important; border: 1px solid #1a1a1a !important; background: #0e0e0e !important;
    border-radius: 6px !important; gap: 2px !important; padding: 3px !important;
  }
  .st-key-lang_pills button[data-testid^="stBaseButton-pills"],
  .st-key-lang_pills button[data-variant="pills"] {
    color: #9aa3b0 !important; font-size: 0.72rem !important; font-weight: 500 !important;
    letter-spacing: 0.3px !important; text-transform: none !important;
    padding: 5px 14px !important; background: transparent !important;
    border: none !important; border-radius: 6px !important;
    box-shadow: none !important; transition: color 0.2s ease, background 0.2s ease !important;
  }
  .st-key-lang_pills button[data-variant="pills"] p { color: inherit !important; font: inherit !important; }
  .st-key-lang_pills button[data-testid="stBaseButton-pills"]:hover,
  .st-key-lang_pills button[data-variant="pills"]:not([data-selected="true"]):hover {
    color: #c3c9d1 !important;
  }
  .st-key-lang_pills button[data-testid="stBaseButton-pillsActive"],
  .st-key-lang_pills button[data-variant="pills"][data-selected="true"] {
    color: #f0f1ef !important; font-weight: 600 !important;
    background: #20242b !important; box-shadow: inset 0 0 0 1px #2a2d33 !important;
  }

  /* ── 보기 칩 + 정렬(2026-10-27, 사이드바에서 옮김) — 2차 컨트롤: 밝기 차이만, 초록·캡슐 금지.
     테마 primaryColor(#76b900)가 선택 칩에 그대로 칠해지므로 이 스코프에서 덮는다. ── */
  .st-key-view_bar { margin: 0 0 12px; }
  [class*="st-key-view_chips"] [data-testid="stButtonGroup"] > div[data-baseweb="button-group"],
  [class*="st-key-view_chips"] [data-testid="stButtonGroup"] > div[role="radiogroup"] {
    flex-wrap: wrap !important; gap: 8px !important;
  }
  [class*="st-key-view_chips"] button[data-testid^="stBaseButton-pills"],
  [class*="st-key-view_chips"] button[data-variant="pills"] {
    min-height: 36px !important; padding: 0 12px !important; border-radius: 6px !important;
    border: 1px solid #1a1a1a !important; background: transparent !important; box-shadow: none !important;
    color: #9aa3b0 !important; font-size: 13px !important; font-weight: 500 !important;
    letter-spacing: 0 !important; text-transform: none !important;
  }
  [class*="st-key-view_chips"] button[data-variant="pills"] p,
  [class*="st-key-view_chips"] button[data-testid^="stBaseButton-pills"] p { color: inherit !important; font: inherit !important; }
  [class*="st-key-view_chips"] button[data-testid="stBaseButton-pills"]:hover,
  [class*="st-key-view_chips"] button[data-variant="pills"]:not([data-selected="true"]):hover { color: #c3c9d1 !important; }
  [class*="st-key-view_chips"] button[data-testid="stBaseButton-pillsActive"],
  [class*="st-key-view_chips"] button[data-variant="pills"][data-selected="true"] {
    color: #f0f1ef !important; background: #20242b !important; border-color: #2a2d33 !important;
  }
  [class*="st-key-sort_by"] [data-baseweb="select"] > div {
    min-height: 36px !important; background: transparent !important;
    border: 1px solid #2a2d33 !important; border-radius: 6px !important; box-shadow: none !important;
  }
  [class*="st-key-sort_by"] [data-baseweb="select"] > div:focus-within { border-color: #c3c9d1 !important; }
  [class*="st-key-sort_by"] [data-baseweb="select"] div, [class*="st-key-sort_by"] [data-baseweb="select"] span {
    color: #c3c9d1 !important; font-size: 13px !important;
  }
  /* 1.61(운영 고정 버전)은 baseweb select가 아니라 div[role=group] > input[role=combobox] 구조
     (2026-10-27 운영 DOM 실측). 위 규칙이 안 닿아 테마 바탕(#111827)과 8px 반경이 나왔음. 양쪽 병기. */
  /* 높이 36px = 칩과 같게. 안쪽 input·button이 38px 고정이라 상자가 40px이 됐었다(운영 실측). */
  [class*="st-key-sort_by"] [data-testid="stSelectbox"] [role="group"] {
    height: 36px !important; min-height: 36px !important; align-items: center !important;
    background: transparent !important;
    border: 1px solid #2a2d33 !important; border-radius: 6px !important; box-shadow: none !important;
  }
  [class*="st-key-sort_by"] [data-testid="stSelectbox"] [role="group"]:focus-within { border-color: #c3c9d1 !important; }
  [class*="st-key-sort_by"] input[role="combobox"] {
    height: 34px !important; padding: 0 8px !important;
    color: #c3c9d1 !important; font-size: 13px !important; background: transparent !important;
  }
  [class*="st-key-sort_by"] [data-testid="stSelectbox"] [role="group"] > button { height: 34px !important; }
  /* "정렬" 머리말은 닫힌 상자에만 한 번 — 목록 항목마다 붙이면 소음이었다(2026-10-28 사용자 지적).
     위젯 키에 언어가 붙어(sort_by_KOR/ENG) 정적 CSS로 언어별 글자를 줄 수 있다.
     글자는 TRANSLATIONS["chip_sort"]와 같게 유지할 것. */
  [class*="st-key-sort_by"] [role="group"]::before,
  [class*="st-key-sort_by"] [data-baseweb="select"] > div::before {
    padding-left: 12px; color: #828a94; font-size: 12px; white-space: nowrap; flex-shrink: 0;
    align-self: center;
  }
  .st-key-sort_by_KOR [role="group"]::before, .st-key-sort_by_KOR [data-baseweb="select"] > div::before { content: "정렬"; }
  .st-key-sort_by_ENG [role="group"]::before, .st-key-sort_by_ENG [data-baseweb="select"] > div::before { content: "Sort"; }

  /* ── 피드백 FAB ──────────────────────────────────────────────────────────
     이 화면은 카드가 폭을 꽉 채워 빈 모서리가 없다 — 어디에 둬도 겹친다(우하단 9/11,
     좌하단 10/11 실측). 그래서 위치가 아니라 '언제 떠 있나'로 푼다: 아래로 스크롤하는
     동안(읽는 중)엔 숨기고, 멈추거나 위로 올리면 되돌아온다(스크립트는 아래 참고).
     기본값을 보이는 상태로 두는 건 의도적 — JS가 실패해도 진입점이 사라지면 안 된다.
     반경은 캡슐 대신 10px(radius-lg): 원형+브랜드색 풀칠은 금지 목록 2번에 걸린다. */
  .st-key-feedback_fab {
    position: fixed !important; right: 16px; bottom: 16px; z-index: 60;
    width: 44px; height: 44px;
    opacity: 1; transform: none;
    transition: opacity 0.2s ease, transform 0.2s ease;
  }
  body.nv-fab-hide .st-key-feedback_fab {
    opacity: 0; transform: translateY(8px); pointer-events: none;
  }
  /* 구/신 Streamlit 셀렉터 병기 — 버전마다 버튼 data-testid가 달라진다(2026-08-18 사고) */
  .st-key-feedback_fab button[data-testid="stBaseButton-secondary"],
  .st-key-feedback_fab button {
    width: 44px !important; height: 44px !important;
    min-height: 44px !important; padding: 0 !important;
    background: #76b900 !important; border: none !important;
    border-radius: 10px !important;
    box-shadow: 0 6px 18px rgba(118,185,0,0.32) !important;
    display: flex !important; align-items: center; justify-content: center;
    transition: transform 0.15s ease !important;
  }
  .st-key-feedback_fab button:hover { transform: scale(1.05); }
  .st-key-feedback_fab button [data-testid="stIconMaterial"],
  .st-key-feedback_fab button span { color: #080808 !important; }

  /* 피드백 모달 — 기본 스크림이 rgba(151,163,195,.25)로 밝아 다크 테마에서 뒤가 비친다.
     패널 배경도 버전마다 기본값이 달라(1.57 rgba(0,0,0,.5) / 1.61 rgb(13,13,13))
     기본값에 기대면 다음 버전에서 조용히 깨진다 — 우리 값으로 명시한다.
     위치 기반(> div > div)은 쓰지 않는다: 중첩 구조가 버전마다 다르다(1.57은
     스크림>패널, 1.61은 패널>section). 두 버전 모두 role="dialog"가 패널과 같은
     크기라 거기에만 배경을 주면 구조에 상관없이 맞는다. */
  div[data-testid="stDialog"] { background: rgba(0,0,0,0.72) !important; }
  div[data-testid="stDialog"] [role="dialog"] {
    background: #0e0e0e !important;
    border: 1px solid #2a2d33 !important;
    border-radius: 10px !important;
  }

  /* ── 입력 필드 ── */
  .stTextInput input, .stTextArea textarea, .stSelectbox div[data-baseweb="select"] {
    background: #0e0e0e !important; border: 1px solid #1a1a1a !important;
    border-radius: 3px !important; color: #c3c9d1 !important; font-size: 0.85rem !important; }

  /* ── 구분선 ── */
  hr { border-color: #14161a !important; margin: 20px 0 !important; }

  /* ── 요약 배지 칩 ── */
  .ticker-chip {
    background: #0e0e0e;
    border: 1px solid #1a1a1a;
    border-radius: 3px;
    padding: 10px 12px;
    text-align: center;
  }
  .ticker-chip .t  { font-size: 0.9rem; font-weight: 600; letter-spacing: 0.3px; }
  .ticker-chip .amt { font-size: 0.7rem; color: #828a94; margin-top: 3px; letter-spacing: 0.3px; }

  /* ── 스크롤바 ── */
  ::-webkit-scrollbar { width: 4px; }
  ::-webkit-scrollbar-track { background: #080808; }
  ::-webkit-scrollbar-thumb { background: #2a2d33; border-radius: 3px; }

  /* ── 포트폴리오 테이블 (데스크탑 그리드) ── */
  .ptable-header {
    display: grid;
    grid-template-columns: 2.8fr 1fr 1.1fr 1.1fr 1.1fr 0.8fr 1.4fr;
    padding: 0 4px 8px;
    border-bottom: 1px solid #1a1a1a;
    gap: 6px;
  }
  .ptable-header > span { color: #828a94; font-size: 0.8rem; font-weight: 500; }
  .ptable-row {
    display: grid;
    grid-template-columns: 2.8fr 1fr 1.1fr 1.1fr 1.1fr 0.8fr 1.4fr;
    align-items: center;
    padding: 10px 4px;
    border-bottom: 1px solid #14161a;
    gap: 6px;
  }
  .ptable-row:hover { background: #0e0e0e; border-radius: 3px; }

  /* detail 펼치기 버튼 */
  .pt-detail details > summary {
    color: #828a94; font-size: 0.68rem; letter-spacing: 0.8px;
    text-transform: uppercase; border: 1px solid #2a2d33;
    border-radius: 3px; padding: 2px 8px; cursor: pointer;
    list-style: none; display: inline-block; transition: all 0.15s; user-select: none;
  }
  .pt-detail details > summary::-webkit-details-marker { display: none; }
  .pt-detail details > summary::marker { display: none; }
  .pt-detail details > summary:hover { border-color: #76b900; color: #76b900; }
  .pt-detail details[open] > summary { border-color: #76b900; color: #76b900; }
  /* pt-detail-body: 기본 숨김 */
  .pt-detail-body {
    display: none;
    background: #0e0e0e; border: 1px solid #20242b;
    border-radius: 6px; padding: 16px 18px;
    min-width: 300px; max-width: 360px;
  }
  /* detail body 내부 구조 — 라운드 8(2026-08-19): 폭 660px까지 늘어난 채 340px 전용
     크기로 렌더되던 문제 수정. 크기 7종(9.28~16.8px) -> 5종(10/11/13/15/20, 타이포
     스케일 첫 적용). 강조 예산 예외: 이 패널 내부에 한해 섹션 라벨에 accent를 쓰는
     대신 티커가 accent를 내줌(패널 안 초록이 티커·구조 두 역할로 갈라지는 걸 방지,
     DESIGN.md 참고). */
  .ptd-header {
    display: flex; align-items: center; gap: 8px;
    margin-bottom: 12px;
  }
  .ptd-ticker { color: #f0f1ef; font-size: 0.9375rem; font-weight: 600; }
  .ptd-sector { color: #828a94; font-size: 0.6875rem; }
  .ptd-hero {
    background: #14161a; border: 1px solid #2a2d33;
    border-radius: 6px; padding: 12px; margin-bottom: 12px;
  }
  .ptd-hero .ptd-label { color: #828a94; }
  .ptd-block { margin-bottom: 12px; }
  .ptd-block:last-of-type { margin-bottom: 0; }
  .ptd-block .ptd-label { color: #76b900; }
  .ptd-label  { font-size: 0.625rem; font-weight: 600;
                letter-spacing: 0.8px; text-transform: uppercase; margin-bottom: 5px; }
  .ptd-amount { color: #c87f00; font-size: 1.25rem; font-weight: 600; }
  .ptd-fmv-note { color: #828a94; font-size: 0.6875rem; margin-top: 2px; }
  .ptd-thesis { color: #9aa3b0; font-size: 0.8125rem; line-height: 1.6; }
  .ptd-summary { color: #f0f1ef; font-size: 0.8125rem; font-weight: 500; line-height: 1.6; }
  .ptd-footer { display: flex; justify-content: space-between; align-items: flex-start;
                padding-top: 10px; margin-top: 12px; border-top: 1px solid #1a1a1a; gap: 8px; flex-wrap: wrap; }
  .ptd-date   { color: #828a94; font-size: 0.6875rem; white-space: nowrap; }
  .ptd-src    { color: #828a94; font-size: 0.6875rem; text-align: right; }

  /* ── 데스크탑 전용: hover 팝업 ───────────────────────────── */
  @media screen and (min-width: 769px) {
    .pt-detail { position: relative; }
    /* 클릭 토글 비활성화 */
    .pt-detail details > summary { pointer-events: none; cursor: default; }
    /* hover 시 절대위치 팝업 */
    .pt-detail:hover .pt-detail-body {
      display: block;
      position: absolute;
      z-index: 200;
      right: 0;
      bottom: calc(100% + 6px);
      min-width: 280px;
      max-width: 340px;
      box-shadow: 0 8px 24px rgba(0,0,0,0.7);
    }
    /* hover 시 summary 강조 */
    .pt-detail:hover details > summary { border-color: #76b900; color: #76b900; }
  }

  /* 청산 시점 — 데스크탑은 표 그리드가 고정이라 회사 셀에 덧붙인다.
     모바일은 지표 3칸이 진입·청산·보유로 바뀌므로 아래 미디어쿼리에서 숨김(중복 방지). */
  .pt-exitline { color: #828a94; font-size: 0.6875rem; }

  /* 모바일 전용 요소 — 데스크탑에서 숨김 */
  .pt-stats, .pt-meta { display: none; }
  .pt-stat-label {
    color: #828a94; font-size: 0.6rem; letter-spacing: 0.8px;
    text-transform: uppercase; display: block; margin-bottom: 3px;
  }

  /* ── 모바일 반응형 ─────────────────────────────────────── */
  @media screen and (max-width: 768px) {
    /* 모바일: 상단 툴바 액션 전부 숨김 (viewer의 Fork·GitHub·⋮ 포함).
       모바일에서 공유는 사이드바 '공유하기' 섹션으로. ☰ 토글은 별도라 유지됨 */
    [data-testid="stToolbarActions"] { display: none !important; }

    /* 전체 패딩 축소 */
    .main .block-container { padding: 1rem 0.8rem !important; }

    /* 헤더 — vw 비례(기종 무관 동일 비율로 채움, 한 줄 유지) */
    .nv-title  { font-size: 3.1vw !important; letter-spacing: 1px !important; }
    .nv-cursor { font-size: 3.1vw !important; }
    .nv-logo   { font-size: 4.3vw !important; top: -5px !important; }

    /* 알림 배너 — 더 촘촘하게 */
    .alert-banner { padding: 10px 12px; margin-bottom: 14px; }
    .alert-title  { font-size: 0.62rem; }
    .alert-item   { font-size: 0.76rem; gap: 8px; }
    .alert-date   { font-size: 0.65rem; min-width: 66px; }
    .yi-hero-title { font-size: 26px; }
    .yi-deck       { font-size: 13px; }
    .yi-card       { padding: 12px 16px 16px; }
    .yi-row        { grid-template-columns: 12px minmax(0, 1fr) 56px 40px; }
    .yi-row .yi-mem { display: none; }


    /* 메트릭 카드 4개 → 2×2 */
    [data-testid="stHorizontalBlock"]:has(.metric-box) {
      flex-wrap: wrap !important;
      gap: 6px !important;
    }
    [data-testid="stHorizontalBlock"]:has(.metric-box) > [data-testid="stColumn"] {
      flex: 0 0 calc(50% - 3px) !important;
      min-width: calc(50% - 3px) !important;
      width: calc(50% - 3px) !important;
    }

    /* 뉴스·공시 카드 패딩 축소 */
    .news-card  { padding: 10px 12px; }
    .filing-row { padding: 8px 12px; }

    /* ── 포트폴리오 카드 레이아웃 (모바일) ── */
    .ptable-header { display: none; }
    /* 좌측 색 바(그룹 accent)는 뺐다 — 카드 15개가 색 3가지뿐이라 정보량 0이었고,
       바로 위 섹션 헤더 바·카드 내 NEW/CORE 배지와 중복돼 장식으로만 소비되며
       탭바 대비 화면 잉크를 100배 넘게 차지해 정작 조작 요소인 탭이 묻혔음(375px 실측
       카드 바 합계 10,464px² vs 활성 탭 밑줄 105px²). 구분은 섹션 헤더+배지로 충분.
       (--accent 변수 자체는 데스크탑 표 다른 곳에서 참조 안 해 인라인 style도 무해하게 방치) */
    .ptable-row {
      display: block !important;
      background: #0e0e0e;
      border: 1px solid #1a1a1a;
      border-radius: 6px;
      padding: 12px 14px;
      margin-bottom: 8px;
    }
    /* 데스크탑 전용 셀 숨김 (.pt-exitline은 모바일 지표 3칸과 중복되므로 함께 숨김) */
    .pt-price, .pt-daily, .pt-ytd, .pt-cap, .pt-pe, .pt-exitline { display: none !important; }
    /* 모바일 통계 표시 */
    .pt-stats {
      display: grid !important;
      grid-template-columns: 1fr 1fr 1fr;
      gap: 10px;
      margin: 10px 0 8px;
    }
    .pt-meta {
      display: grid !important;
      grid-template-columns: 1fr 1fr 1fr;
      gap: 10px;
      padding-top: 8px;
      border-top: 1px solid #1a1a1a;
      margin-bottom: 10px;
    }
    /* detail 버튼 — 전체 너비 */
    .pt-detail { display: block !important; }
    .pt-detail details > summary {
      display: block;
      text-align: center;
      padding: 6px 8px;
      width: 100%;
      box-sizing: border-box;
      pointer-events: auto;
      cursor: pointer;
    }
    /* 클릭해서 <details open> 되면 형제 body 표시 */
    .pt-detail details[open] ~ .pt-detail-body {
      display: block;
      max-width: 520px;
      margin-top: 8px;
    }
  }

  @media screen and (max-width: 480px) {
    .nv-title, .nv-cursor { font-size: 3.1vw !important; }
    [data-testid="stHorizontalBlock"]:has(.metric-box) > [data-testid="stColumn"] {
      flex: 0 0 calc(50% - 3px) !important;
      min-width: calc(50% - 3px) !important;
    }
  }
</style>
""", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════════════
# 데이터 — 출처: SEC 13F, NVIDIA 공식 보도자료, Bloomberg/CNBC 교차검증
# 마지막 검증일: 2026-12-20 (Q3 2026 13F 원문과 13F 8종목 주식 수 전량 대조)
# ══════════════════════════════════════════════════════════════════════════════

# ── 2026년 신규 투자 (검증 완료) ─────────────────────────────────────────────
NEW_2026 = [
    {
        "ticker": "IREN",
        "name": "IREN Ltd",
        "sector": "AI 데이터센터",
        "invest_year": 2026,
        "invest_amt_m": 2100.0,
        "invest_date": "2026-05-07",
        "badge": "new",
        "alert_date": "2026-05-07",
        "alert_desc": "$2.1B 워런트 (최대)",
        "alert_desc_eng": "$2.1B warrants (max)",
        "nvidia_thesis": "AI 데이터센터 5GW 구축. 워런트 방식 최대 $2.1B (30M주 @$70), 5년 $3.4B GPU 클라우드 서비스 계약 병행",
        "nvidia_thesis_eng": "5GW AI Data Center buildout. Warrant-based up to $2.1B (30M shares @$70), paired with a 5-year $3.4B GPU cloud services agreement",
        "note": "최대 $2.1B 워런트 (2026.05.07) | 5GW AI 인프라 배포 | $3.4B 클라우드 서비스 계약",
        "note_eng": "Up to $2.1B warrants (2026.05.07) | 5GW AI infrastructure deployment | $3.4B cloud services contract",
        "source": "NVIDIA Newsroom, Bloomberg (2026.05.07)",
    },
    {
        "ticker": "GLW",
        "name": "Corning",
        "sector": "광학 소재/제조",
        "invest_year": 2026,
        "invest_amt_m": 3200.0,
        "invest_date": "2026-05-06",
        "badge": "new",
        "alert_date": "2026-05-06",
        "nvidia_thesis": "AI 광섬유·광학 소재 미국 내 제조. 신규 공장 3곳(NC·TX)으로 미국 광학 생산 10배 확대, $500M 선불 워런트 @$180, 최대 $3.2B",
        "nvidia_thesis_eng": "AI fiber optic & optical materials domestic manufacturing. 3 new factories (NC·TX) lift US optical production 10x, $500M upfront warrants @$180, up to $3.2B",
        "note": "최대 $3.2B 워런트 ($500M 선불, 2026.05.06) | 미국 내 광학 공장 3곳 신설 | 3,000개 일자리",
        "note_eng": "Up to $3.2B warrants ($500M upfront, 2026.05.06) | 3 new US optical factories | 3,000 jobs",
        "source": "NVIDIA Newsroom, CNBC (2026.05.06)",
    },
    {
        "ticker": "MRVL",
        "name": "Marvell Technology",
        "sector": "반도체/광연결",
        "invest_year": 2026,
        "invest_amt_m": 2000.0,
        "invest_date": "2026-03-31",
        "badge": "new",
        "alert_date": "2026-03-31",
        "nvidia_thesis": "NVLink Fusion: Marvell XPU를 NVIDIA Rubin GPU·Vera CPU와 동일 랙에서 1.8TB/s로 통합. 실리콘 포토닉스 공동 R&D",
        "nvidia_thesis_eng": "NVLink Fusion: integrates Marvell XPU with NVIDIA Rubin GPU & Vera CPU in the same rack at 1.8TB/s. Silicon photonics co-R&D",
        "note": "$2B 투자 (2026.03.31) | NVLink Fusion 파트너십 | 실리콘 포토닉스·5G/6G 공동 R&D | Marvell이 Lumentum 인수 합의(2026.11.02, Lumentum 1주당 Marvell 4.5주, 2028년 상반기 종결 예정)",
        "note_eng": "$2B investment (2026.03.31) | NVLink Fusion partnership | Silicon photonics & 5G/6G co-R&D | Marvell agreed to acquire Lumentum (2026.11.02, 4.5 Marvell shares per Lumentum share, expected to close 1H 2028)",
        "source": "NVIDIA Newsroom, CNBC (2026.03.31)",
    },
    {
        "ticker": "LITE",
        "name": "Lumentum Holdings",
        "sector": "광학 부품",
        "invest_year": 2026,
        "invest_amt_m": 2000.0,
        "invest_date": "2026-03-02",
        "badge": "new",
        "alert_date": "2026-03-02",
        "nvidia_thesis": "AI 광학 레이저·포토닉스. 미국 내 신규 fab 구축, 고급 레이저 부품 독점 공급권. 우선주 2,876,415주 @$695.31",
        "nvidia_thesis_eng": "AI optical lasers & photonics. New US fab construction, exclusive supply of advanced laser components. 2,876,415 preferred shares @$695.31",
        "note": "$2B 우선주 사모 (2026.03.02) | 2,876,415주 @$695.31 | 멀티빌리언 구매 약정 포함 | Marvell이 Lumentum 인수 합의(2026.11.02, Lumentum 1주당 Marvell 4.5주, 2028년 상반기 종결 예정)",
        "note_eng": "$2B preferred stock private placement (2026.03.02) | 2,876,415 shares @$695.31 | Multi-billion purchase commitment | Marvell agreed to acquire Lumentum (2026.11.02, 4.5 Marvell shares per Lumentum share, expected to close 1H 2028)",
        "source": "NVIDIA Newsroom, CNBC (2026.03.02)",
    },
    {
        "ticker": "COHR",
        "name": "Coherent Corp",
        "sector": "광학 트랜시버",
        "invest_year": 2026,
        "invest_amt_m": 2000.0,
        "fmv_m": 2241.5,  # SEC 13F Q3 2026 원문(acc. 0001045810-26-000084), 9/30 기준 평가액
        "invest_date": "2026-03-02",
        "badge": "new",
        "alert_date": "2026-03-02",
        "nvidia_thesis": "차세대 AI 데이터센터 광트랜시버(800G/1.6T 광연결 인프라). 미국 내 제조 확대, 멀티빌리언 구매 약정",
        "nvidia_thesis_eng": "Next-gen AI datacenter optical transceivers (800G/1.6T optical interconnect infrastructure). US manufacturing expansion, multi-billion purchase commitment",
        "note": "$2B 투자 (2026.03.02) | 광학 네트워킹 제품 구매 약정 포함",
        "note_eng": "$2B investment (2026.03.02) | Optical networking product purchase commitment included",
        "source": "NVIDIA Newsroom, CNBC (2026.03.02)",
    },
    {
        "ticker": "035420.KS",
        "name": "Naver",
        "sector": "AI 데이터센터",
        "invest_year": 2026,
        "invest_amt_m": 1000.0,
        "invest_date": "2026-07-27",
        "badge": "new",
        "alert_date": "2026-07-27",
        "alert_desc": "$1B 유상증자 (1.34조원)",
        "alert_desc_eng": "$1B share placement (₩1.34T)",
        "nvidia_thesis": "세종 GAK 데이터센터에 엔비디아 GPU 배치, 2028년까지 200MW AI 인프라 구축. 제3자배정 유상증자 참여로 지분 약 4.1% 확보",
        "nvidia_thesis_eng": "NVIDIA GPUs deployed at Naver's Sejong GAK data center, scaling to 200MW AI infrastructure by 2028. NVIDIA takes a ~4.1% stake via third-party share placement",
        "note": "1조 3,412억원($1B) 유상증자 (2026.07.27) | 6,558,435주 @204,500원 | 납입(11/6)·상장(11/27) 완료",
        "note_eng": "₩1.341T ($1B) share placement (2026.07.27) | 6,558,435 shares @₩204,500 | Paid 11/6, listed 11/27",
        "source": "Naver 주요사항보고서(유상증자결정) 2026.07.27 및 [기재정정] 10.30(납입·상장일)·11.03(납입 환율로 주식 수 확정), 발행결과 11.06(납입 완료), DART 원문. 지분율은 공시 주식 수로 계산(6,558,435 / 158,684,979 = 4.13%)",
    },
    {
        "ticker": "2454.TW",
        "name": "MediaTek",
        "sector": "팹리스 반도체",
        "invest_year": 2026,
        "invest_amt_m": 3500.0,
        "invest_date": "2026-08-31",
        "badge": "new",
        "alert_date": "2026-08-31",
        "alert_desc": "$3.5B 전환사채",
        "alert_desc_eng": "$3.5B convertible bonds",
        "nvidia_thesis": "NVLink Fusion 협력 확대: AI 인프라용 커스텀 실리콘, 로컬 AI, 자동차. 해외 전환사채 $3.9B 중 $3.5B(약 90%) 인수, 엔비디아의 첫 대만 상장사 투자",
        "nvidia_thesis_eng": "Expanded NVLink Fusion collaboration: custom silicon for AI infrastructure, local AI, automotive. Took $3.5B (~90%) of a $3.9B overseas convertible bond, NVIDIA's first investment in a Taiwan-listed company",
        "note": "$3.5B 해외 전환사채 (2026.08.31) | 무이자 5년, 전환가 NT$4,513.75 | 전량 전환 시 최대 약 1.67%",
        "note_eng": "$3.5B overseas convertible bonds (2026.08.31) | 0% coupon, 5-year, conversion NT$4,513.75 | up to ~1.67% if fully converted",
        "source": "MediaTek 공식 발표(2026.08.31), Taipei Times·Digitimes 교차확인, 전환 조건은 TrendForce, MOPS 원문 미열람",
    },
    {
        "ticker": "GENB",
        "name": "Generate Biomedicines",
        "sector": "AI 신약개발",
        "invest_year": 2026,
        "invest_amt_m": None,  # NVentures 실제 투자금 $10.4M은 보도치, SEC 원문엔 원가 없음 — 아래는 13F 평가액
        "fmv_m": 12.5,  # SEC 13F Q3 2026 원문, 9/30 기준 평가액
        "invest_date": "2026-05-15",
        "badge": "new",
        "alert_date": "2026-05-15",
        "alert_desc": "지분 가치 $12.5M",
        "alert_desc_eng": "Stake value $12.5M",
        "nvidia_thesis": "단백질 구조를 생성형 AI로 설계하는 AI 신약개발 바이오텍. NVentures(엔비디아 벤처투자) 참여, 833,325주(9/30 기준 $12.5M)",
        "nvidia_thesis_eng": "An AI drug-discovery biotech designing novel proteins with generative AI. NVentures (NVIDIA's venture arm) participation, 833,325 shares ($12.5M as of 9/30)",
        "note": "833,325주 · 9/30 기준 $12.5M | NVentures 투자 금액은 비공개 | 2026.02 나스닥 상장(GENB)",
        "note_eng": "833,325 shares · $12.5M as of 9/30 | NVentures investment amount not disclosed | 2026.02 Nasdaq listing (GENB)",
        "source": "SEC 13F-HR 원문(Q3 2026, acc. 0001045810-26-000084, 2026.11.16), Barchart·Dealroom 교차확인",
    },
    {
        "ticker": "SPCX",
        "name": "SpaceX",
        "sector": "우주·위성",
        "invest_year": 2026,
        "invest_amt_m": None,  # xAI 시리즈E 참여 원금 비공개 — 아래는 13F 평가액
        "fmv_m": 19683.1,  # SEC 13F Q3 2026 원문, 9/30 기준 평가액
        "invest_date": "2026-08-14",
        "badge": "new",
        "alert_date": "2026-08-14",
        "alert_desc": "지분 가치 $19.7B, xAI 투자분 전환",
        "alert_desc_eng": "Stake value $19.7B, converted from xAI",
        "nvidia_thesis": "2026.01 xAI 시리즈E($20B, 참여금액 비공개) 투자 → 2026.02 SpaceX·xAI 합병으로 지분이 SpaceX Class A주 1억 2,276만주로 전환, 2026 Q3에 1억 3,047만주로 늘림(+6.3%). 9/30 기준 엔비디아 최대 보유 종목($19.7B)",
        "nvidia_thesis_eng": "Invested in xAI's $20B Series E (2026.01, NVIDIA's exact amount undisclosed) → converted to 122.76M SpaceX Class A shares via the Feb 2026 SpaceX-xAI merger, raised to 130.47M shares in Q3 2026 (+6.3%). NVIDIA's largest holding at 9/30 ($19.7B)",
        "note": "$19.7B 지분 (xAI 투자분 전환) | 130,472,925주 · 9/30 기준 (Q3 +6.3%) | 첫 공시 10-Q·13F (2026.08.14) | xAI 투자 원금 비공개",
        "note_eng": "$19.7B stake (converted from xAI position) | 130,472,925 shares · as of 9/30 (Q3 +6.3%) | First disclosed via 10-Q + 13F (2026.08.14) | Original xAI investment amount undisclosed",
        "source": "SEC 13F-HR 원문(acc. 0001045810-26-000065, 2026.08.14 · Q3 acc. 0001045810-26-000084, 2026.11.16), Bloomberg·CNBC·Fortune 교차확인",
    },
    {
        "ticker": "IAM",
        "name": "Iambic Therapeutics",
        "sector": "AI 신약개발",
        "invest_year": 2026,
        # 424B4 관계자 거래 표: 시리즈 B 1,536,034주 $20.0M(2023.09~12) + B-4 291,658주 $5.0M(2026.04~05).
        # 주식 수는 2026.10.07 주식 병합(5.2587:1) 반영 — S-1의 약 960만주는 병합 전 숫자.
        "invest_amt_m": 25.0,
        "invest_date": "2026-10-15",
        "badge": "new",
        "alert_date": "2026-10-15",
        "alert_desc": "나스닥 상장, 투자 원금 $25M",
        "alert_desc_eng": "Nasdaq IPO, $25M invested",
        "nvidia_thesis": "AI로 항암제 후보 물질을 설계하는 바이오텍. 엔비디아가 시리즈 B·B-4에 $25M 투자(1,827,692주), 엔비디아 하드웨어 최적화 기술 협력과 특허 공동 소유",
        "nvidia_thesis_eng": "A biotech designing cancer drug candidates with AI. NVIDIA invested $25M in its Series B and B-4 (1,827,692 shares), with a technology collaboration on NVIDIA hardware and a co-owned patent family",
        "note": "1,827,692주 · 원금 $25M (시리즈 B $20M + B-4 $5M) | 2026.10.15 나스닥 상장(IAM), 공모가 $16 | 상장 후 5% 미만",
        "note_eng": "1,827,692 shares · $25M invested (Series B $20M + B-4 $5M) | 2026.10.15 Nasdaq IPO (IAM) at $16 | under 5% after IPO",
        "source": "SEC 424B4 원문(Iambic, 2026.10.15), Investing.com·IPOScoop 교차확인",
    },
    {
        "ticker": "META",
        "name": "Meta Platforms",
        "sector": "AI 소프트웨어",
        "invest_year": 2026,
        # NVIDIA 보도자료(2026.10.26)가 "$3B 투자"를 밝힘. Meta 424B5엔 NVIDIA·AMD·Broadcom이
        # 보통주 최대 합계 $5.0B 구속력 없는 의향(cornerstone)으로만 나오고 NVIDIA 몫·주식 수는 없음.
        # 주식 수는 공시가 아니라서 안 씀($3B ÷ $625 ≈ 480만주는 계산일 뿐).
        "invest_amt_m": 3000.0,
        "invest_date": "2026-10-26",
        "badge": "new",
        "alert_date": "2026-10-26",
        "alert_desc": "$3B 유상증자 참여",
        "alert_desc_eng": "$3B in equity offering",
        "nvidia_thesis": "Meta의 AI 모델 Muse 학습·추론 성능 협력 확대, Vera Rubin·Vera CPU·엔비디아 네트워킹 도입 확대. Meta 보통주 공모(주당 $625)에 $3B 참여",
        "nvidia_thesis_eng": "Expanded collaboration on training and inference for Meta's Muse models, with wider deployment of Vera Rubin, Vera CPUs and NVIDIA networking. $3B into Meta's common stock offering ($625 per share)",
        "note": "$3B 보통주 공모 참여 (2026.10.26) | 공모가 $625, 결제 10/29 | 주식 수 비공개",
        "note_eng": "$3B in common stock offering (2026.10.26) | Offer price $625, settled 10/29 | Share count not disclosed",
        "source": "NVIDIA 보도자료(2026.10.26), Meta 424B5 원문(acc. 0001193125-26-436410) — 공시엔 cornerstone 의향(구속력 없음)으로만 표기",
    },
]

# ── 현재 보유 중인 13F 상장 주식 (Q4 2025 기준 + 2026 신규) ──────────────────
CURRENT_HOLDINGS = [
    {
        "ticker": "INTC",
        "name": "Intel",
        "sector": "반도체/파운드리",
        "invest_year": 2025,
        "invest_amt_m": 5000.0,
        "fmv_m": 19366.9,  # SEC 13F Q3 2026 원문, 9/30 기준 평가액
        "invest_date": "2025-12-29",
        "badge": "core",
        "alert_date": "2025-12-29",
        "nvidia_thesis": "AI 인프라·PC 칩 공동 개발. x86 CPU+NVIDIA GPU 칩렛 통합 제품을 개발하며, $5B 직접 지분투자(매입 당시 4%, 214.7M주 @$23.28), 2026 Q3에 25% 매도해 161.1M주",
        "nvidia_thesis_eng": "AI infrastructure & PC chip co-development. Integrating x86 CPU + NVIDIA GPU chiplets, with a $5B direct equity investment (4% at purchase, 214.7M shares @$23.28), trimmed 25% in Q3 2026 to 161.1M shares",
        "note": "$5B 지분투자 (2025.09 계약 → 2025.12.29 완료) | 매입 당시 4% 지분 | 2026 Q3 25% 매도 → 161.1M주 | AI 데이터센터 및 PC 칩 공동개발",
        "note_eng": "$5B equity investment (2025.09 signed → 2025.12.29 closed) | 4% stake at purchase | Trimmed 25% in Q3 2026 → 161.1M shares | AI datacenter & PC chip co-development",
        "source": "CNBC, NVIDIA Newsroom (2025.12.29) · SEC 13F Q3 2026 원문(2026.11.16)",
    },
    {
        "ticker": "SNPS",
        "name": "Synopsys",
        "sector": "EDA/칩 설계",
        "invest_year": 2025,
        "invest_amt_m": 2000.0,
        "fmv_m": 1893.8,  # SEC 13F Q3 2026 원문, 9/30 기준 평가액
        "invest_date": "2025-12-01",
        "badge": "core",
        "alert_date": "2025-12-01",
        "nvidia_thesis": "EDA와 에이전틱 AI 엔지니어링으로 칩 설계 자동화·클라우드 가속. $2B 사모 발행 @$414.79/주",
        "nvidia_thesis_eng": "EDA + Agentic AI engineering for chip design automation & cloud acceleration. $2B private placement @$414.79/share",
        "note": "$2B 사모 투자 (2025.12.01) | 2026 Q3 9.7% 매도 → 435만주 | 칩 설계 AI 자동화 파트너십",
        "note_eng": "$2B private investment (2025.12.01) | Trimmed 9.7% in Q3 2026 → 4.35M shares | Chip design AI automation partnership",
        "source": "NVIDIA Newsroom, CNBC (2025.12.01)",
    },
    {
        "ticker": "NOK",
        "name": "Nokia",
        "sector": "통신 인프라",
        "invest_year": 2025,
        "invest_amt_m": 1000.0,
        "fmv_m": 738.8,  # SEC 13F Q3 2026 원문, 9/30 기준 평가액
        "invest_date": "2025-10-28",
        "badge": "core",
        "alert_date": "2025-10-28",
        "nvidia_thesis": "5G/6G AI 네트워크. Nokia RAN에 NVIDIA GPU를 통합해 AI 기반 이동통신 인프라를 개발. $1B, 매입 당시 2.9% 지분 @$6.01/주, 2026 Q3에 56% 매도",
        "nvidia_thesis_eng": "5G/6G AI network. Integrates NVIDIA GPUs into Nokia RAN for AI-driven mobile telecom infrastructure. $1B, 2.9% stake at purchase @$6.01/share, 56% sold in Q3 2026",
        "note": "$1B 투자 (2025.10.28) | 매입 당시 2.9% 지분 | 2026 Q3 56% 매도 → 72.9M주 | 5G RAN AI 통합 파트너십",
        "note_eng": "$1B investment (2025.10.28) | 2.9% stake at purchase | 56% sold in Q3 2026 → 72.9M shares | 5G RAN AI integration partnership",
        "source": "Bloomberg, CNBC (2025.10.28)",
    },
    {
        "ticker": "CRWV",
        "name": "CoreWeave",
        "sector": "클라우드 GPU",
        "invest_year": 2025,
        "invest_amt_m": None,  # 2026.01 $2B는 공개됐지만 2025.03 IPO 참여 금액이 미공개 — 부분합을 약정액으로 쓰면 과소표시라 13F 평가액 사용
        "fmv_m": 4113.2,  # SEC 13F Q3 2026 원문, 9/30 기준 평가액
        "invest_date": "2025-03-28",
        "badge": "core",
        "alert_date": "2026-05-15",
        "alert_desc": "지분 가치 $4.11B",
        "alert_desc_eng": "Stake value $4.11B",
        "nvidia_thesis": "NVIDIA GPU 특화 하이퍼스케일러, H100/B200 최대 보유 AI 클라우드. 47.2M주(Q1 대비 +95% 증가, 이후 변동 없음), 9/30 기준 $4.11B",
        "nvidia_thesis_eng": "NVIDIA GPU-specialized hyperscaler, the largest H100/B200 AI cloud. 47.2M shares (+95% vs Q1, unchanged since), $4.11B as of 9/30",
        "note": "47.2M주 · 9/30 기준 $4.11B | $2B 보통주 @$87.20 (2026.01.26) + 2025.03 IPO 참여(금액 비공개) | NVIDIA 전략적 주주·최대 고객",
        "note_eng": "47.2M shares · $4.11B as of 9/30 | $2B common @$87.20 (2026.01.26) + 2025.03 IPO participation (amount not disclosed) | NVIDIA strategic shareholder & top customer",
        "source": "SEC 13F-HR 원문(Q3 2026, acc. 0001045810-26-000084, 2026.11.16) · CoreWeave 8-K 보도자료(2026.01.26) · CoreWeave IPO Filing (2025.03)",
    },
    {
        "ticker": "NBIS",
        "name": "Nebius Group",
        "sector": "클라우드 GPU",
        "invest_year": 2024,
        "invest_amt_m": 2100.0,
        "fmv_m": 280.8,  # SEC 13F Q3 2026 원문 — 보통주 1,190,476주만. 워런트 포함 9.3% 지분은 13F 미반영이라 실제보다 작게 보임
        "invest_date": "2026-03-11",
        "badge": "core",
        "alert_date": "2026-03-11",
        "nvidia_thesis": "풀스택 AI 클라우드 파트너. NVIDIA 시스템 2030년까지 5GW 배포, $2B 추가 투자 (2026.03) + $100M (2024.12), 누적 $2.1B",
        "nvidia_thesis_eng": "Full-stack AI cloud partner. 5GW of NVIDIA systems by 2030, $2B follow-on (2026.03) + $100M (2024.12), $2.1B total",
        "note": "$2B 추가 투자 (2026.03.11) + $100M (2024.12) = 누적 $2.1B | 5GW AI 인프라 2030",
        "note_eng": "$2B follow-on (2026.03.11) + $100M (2024.12) = $2.1B total | 5GW AI infra by 2030",
        "source": "NVIDIA Newsroom (2026.03.11) · NVIDIA IR (2024.12.10)",
    },
]

# ── 전략 파트너십 (지분투자 아님) ────────────────────────────────────────────
PARTNERSHIPS = [
    {
        "ticker": "PLTR",
        "name": "Palantir",
        "sector": "AI 소프트웨어",
        "invest_year": 2025,
        "invest_amt_m": None,
        "invest_date": "2025-10-01",
        "badge": "partner",
        "alert_date": "2025-10-01",
        "nvidia_thesis": "Sovereign AI OS: NVIDIA Blackwell Ultra 하드웨어 + Palantir AIP·Ontology 풀스택. Jensen: \"세계에서 가장 중요한 엔터프라이즈 스택\"",
        "nvidia_thesis_eng": "Sovereign AI OS: NVIDIA Blackwell Ultra hardware + Palantir AIP·Ontology full-stack. Jensen: \"The single most important enterprise stack in the world\"",
        "note": "지분투자 아님 | Sovereign AI OS 공동 제품 (온프레미스·에어갭 AI 배포) | NVIDIA 모델 → AIP 제공",
        "note_eng": "No equity investment | Sovereign AI OS joint product (on-prem & air-gapped AI deployment) | NVIDIA models via AIP",
        "source": "NVIDIA Newsroom, Palantir IR",
    },
    {
        "ticker": "6954.T",
        "name": "FANUC",
        "sector": "산업 로봇",
        "invest_year": 2025,
        "invest_amt_m": None,
        "invest_date": "2025-12-01",
        "badge": "partner",
        "alert_date": "2025-12-01",
        "nvidia_thesis": "Physical AI 산업 로봇. Isaac Sim 디지털 트윈, Jetson 온로봇 컴퓨터 탑재. FANUC 주가 +9.4% 급등",
        "nvidia_thesis_eng": "Physical AI industrial robots. Isaac Sim digital twin, Jetson on-robot computer integration. FANUC stock +9.4% surge on announcement",
        "note": "지분투자 아님 | Physical AI 파트너십 (2025.12.01) | Isaac Sim + Jetson 통합",
        "note_eng": "No equity investment | Physical AI partnership (2025.12.01) | Isaac Sim + Jetson integration",
        "source": "NVIDIA Newsroom, Bloomberg (2025.12.01)",
    },
]

# ── 현재 13F 보유 (메트릭 카운트 + 툴팁 단일 소스) ────────────────────────────
# 분기 업데이트 시 이 목록만 수정하면 "N개 종목" 카운트와 13F 툴팁이 자동 반영됨.
# 주의: 워런트/우선주(IREN·GLW·MRVL·LITE)는 13F 미포함이라 제외.
# is_new는 "가장 최근 13F(현재 Q3 2026, 2026-11-16 공시, 신규 편입 없음)에서 신규 편입"만 True.
# 분기 갱신 시: 이전 is_new=True 종목들을 False로 내리고, 이번에 새로 잡힌 종목만 True로.
THIRTEEN_F = [
    {"ticker": "INTC", "name": "Intel",              "is_new": False},
    {"ticker": "CRWV", "name": "CoreWeave",          "is_new": False},
    {"ticker": "SNPS", "name": "Synopsys",           "is_new": False},
    {"ticker": "COHR", "name": "Coherent Corp",      "is_new": False},
    {"ticker": "NOK",  "name": "Nokia",              "is_new": False},
    {"ticker": "NBIS", "name": "Nebius Group",       "is_new": False},
    {"ticker": "GENB", "name": "Generate Bio",       "is_new": False},
    {"ticker": "SPCX", "name": "SpaceX",             "is_new": False},
]

# ── 청산 완료 (과거 13F 보유 후 매도) ────────────────────────────────────────
EXITED = [
    {"ticker":"RXRX","name":"Recursion Pharma",   "sector":"AI 신약개발",  "invest_date":"2023-07-01","exit_date":"2025-Q4","invest_amt_m":50.0,  "note":"$50M 전략투자 → 2025 Q4 13F 청산"},
    {"ticker":"ARM", "name":"Arm Holdings",        "sector":"반도체 IP",   "invest_date":"2023-09-14","exit_date":"2026-02","invest_amt_m":None,  "note":"2023 IPO 참여 → Q4 2025 지분 감소 → 2026.02 완전 청산 ($140M, 1.1M주)"},
    {"ticker":"APLD","name":"Applied Digital",     "sector":"AI 데이터센터","invest_date":"2024-01-01","exit_date":"2025-Q4","invest_amt_m":None,  "note":"GPU 클라우드 파트너 → 2025 Q4 청산"},
    {"ticker":"WRD", "name":"WeRide",              "sector":"자율주행",    "invest_date":"2024-Q4",  "exit_date":"2025-Q4","invest_amt_m":24.0,  "note":"Q4 2024 신규 매수 ($24M, 1.7M주) → 2025 Q4 청산"},
    {"ticker":"SOUN","name":"SoundHound AI",       "sector":"AI/음성인식", "invest_date":"2023-Q4",  "exit_date":"2024-Q4","invest_amt_m":3.99,  "note":"2023 Q4 13F 신규 → 2024 Q4 완전 청산"},
    {"ticker":"SERV","name":"Serve Robotics",      "sector":"자율주행 로봇","invest_date":"2024-Q1",  "exit_date":"2024-Q4","invest_amt_m":None,  "note":"2024 Q1 13F 신규 → 2024 Q4 완전 청산"},
    {"ticker":"NNOX","name":"Nano-X Imaging",      "sector":"AI 의료영상", "invest_date":"2023-Q4",  "exit_date":"2024-Q4","invest_amt_m":None,  "note":"2023 Q4 13F 신규 → 2024 Q4 완전 청산"},
]

# ── 포트폴리오 호버 설명(한국어) — 3섹션 구조: (한 줄 요약, 왜 투자했나, 투자 구조) ──
# 수치는 데이터(nvidia_thesis)와 동일, 표현만 쉽게 재작성. 없는 종목은 기존 thesis fallback.
THESIS_KO = {
    "IREN": (
        "엔비디아 GPU로 돌아가는 5GW급 AI 데이터센터를 짓는 회사",
        "늘어나는 AI 연산 수요를 감당할 대형 데이터센터 파트너가 필요했고, IREN이 그 인프라를 맡습니다. GPU 클라우드 서비스도 5년간 함께 제공합니다.",
        "최대 $2.1B 워런트 (3,000만주, 주당 $70) · 5년 $3.4B GPU 클라우드 계약",
    ),
    "GLW": (
        "엔비디아 AI 데이터센터에 들어가는 광섬유를 미국에서 생산하는 회사",
        "데이터센터 간 광연결 수요가 폭증하는데, 코닝이 미국 내 생산을 책임집니다. 새 공장 3곳(노스캐롤라이나·텍사스)으로 미국 광학 생산을 10배 늘립니다.",
        "$500M 선불 워런트 (행사가 $180) · 최대 $3.2B",
    ),
    "MRVL": (
        "엔비디아 GPU와 한 랙에서 초고속으로 연결되는 맞춤형 AI 칩을 만드는 회사",
        "엔비디아 차세대 GPU(Rubin)·CPU(Vera)와 마벨 칩을 같은 랙에서 1.8TB/s로 묶는 'NVLink Fusion' 기술을 함께 만듭니다. 빛으로 데이터를 나르는 실리콘 포토닉스도 공동 개발합니다.",
        "$2B 투자 · NVLink Fusion 파트너십 · 실리콘 포토닉스와 5G/6G 공동 R&D · 2026.11 Lumentum 인수 합의(주식 교환, 2028년 상반기 종결 예정)",
    ),
    "LITE": (
        "AI 데이터센터 광통신에 쓰는 레이저·포토닉스 부품을 만드는 회사",
        "광연결의 핵심인 고급 레이저 부품을 루멘텀이 독점 공급합니다. 미국 내 새 생산시설(fab)도 짓습니다.",
        "$2B 우선주 사모 (288만주, 주당 $695.31) · 수십억 달러 구매 약정 · 2026.11 Marvell이 인수 합의(1주당 Marvell 4.5주, 2028년 상반기 종결 예정)",
    ),
    "COHR": (
        "AI 데이터센터의 초고속 광신호 송수신 장치(트랜시버)를 만드는 회사",
        "데이터센터 광연결 속도가 800G·1.6T로 빨라지는데, 코히런트가 그 트랜시버를 공급합니다. 미국 내 제조도 늘립니다.",
        "$2B 투자 · 광학 네트워킹 제품 구매 약정",
    ),
    "INTC": (
        "엔비디아 GPU와 인텔 CPU를 한 칩에 합친 제품을 함께 만드는 회사",
        "인텔 x86 CPU와 엔비디아 GPU를 '칩렛'으로 묶어 AI 데이터센터·PC용 통합 칩을 개발합니다. 엔비디아가 직접 지분 4%를 사들인 몇 안 되는 사례인데, 2026년 3분기에 그중 25%를 팔았습니다.",
        "$5B 직접 지분투자 (2.1억주, 주당 $23.28) · 매입 당시 지분 4% · 2026 Q3 25% 매도, 1.6억주 보유",
    ),
    "SNPS": (
        "반도체 설계를 자동화하는 소프트웨어(EDA)를 만드는 회사",
        "칩 설계 과정을 AI로 자동화하고 클라우드로 가속합니다. 엔비디아 칩을 더 빠르게 설계하는 데 핵심입니다.",
        "$2B 사모 발행 (주당 $414.79) · 2026 Q3 9.7% 매도, 435만주 보유",
    ),
    "NOK": (
        "엔비디아 GPU를 통신 기지국에 넣어 AI 이동통신망을 만드는 회사",
        "노키아 5G/6G 기지국(RAN)에 엔비디아 GPU를 통합해, AI가 돌아가는 차세대 통신 인프라를 개발합니다.",
        "$1B 투자 (주당 $6.01) · 매입 당시 지분 2.9% · 2026 Q3 56% 매도, 7,286만주 보유",
    ),
    "CRWV": (
        "엔비디아 최신 GPU를 가장 많이 보유한 AI 전용 클라우드 회사",
        "엔비디아 H100·B200을 대규모로 굴리는 AI 클라우드로, 엔비디아의 전략적 주주이자 최대 고객입니다.",
        "4,720만주 보유 · 2026.01 $2B 추가 투자 (@$87.20) · 2025.03 IPO 참여",
    ),
    "NBIS": (
        "엔비디아 시스템을 대규모로 배포하는 풀스택 AI 클라우드 회사",
        "2030년까지 5GW 규모의 엔비디아 시스템을 깔기로 했습니다. 엔비디아가 2024년부터 두 차례 투자한 핵심 파트너입니다.",
        "누적 $2.1B 투자 (2024.12 $100M + 2026.03 $2B 추가)",
    ),
    "PLTR": (
        "기업·정부용 'Sovereign AI 운영체제'를 엔비디아와 함께 만드는 회사",
        "엔비디아 Blackwell Ultra 하드웨어 위에 팔란티어 AIP·온톨로지를 얹어, 외부망과 분리된(온프레미스·에어갭) AI를 통째로 제공합니다. 젠슨 황이 '세계에서 가장 중요한 엔터프라이즈 스택'이라 부른 협력입니다.",
        "지분투자 아님 · 공동 제품 파트너십 (엔비디아 모델 → AIP 제공)",
    ),
    "6954.T": (
        "엔비디아 AI를 산업용 로봇에 넣는 일본 로봇 회사",
        "엔비디아 Isaac Sim으로 로봇을 가상에서 훈련(디지털 트윈)하고, Jetson 컴퓨터를 로봇에 탑재해 'Physical AI'를 구현합니다. 발표 당일 주가가 +9.4% 뛰었습니다.",
        "지분투자 아님 · Physical AI 파트너십 · Isaac Sim + Jetson 통합",
    ),
    "2454.TW": (
        "스마트폰 칩으로 큰 대만 반도체 설계 회사, 이제 엔비디아와 AI 칩을 함께 만듦",
        "엔비디아의 칩 연결 기술(NVLink Fusion)로 데이터센터용 맞춤 칩을 만들고, 내 기기 안에서 돌아가는 AI와 자동차용 칩까지 협력을 넓힙니다. 엔비디아가 처음으로 대만 상장사에 투자한 건입니다.",
        "$3.5B 해외 전환사채 (전체 $3.9B의 약 90%) · 무이자 5년 · 전량 전환 시 지분 최대 약 1.67%",
    ),
    "035420.KS": (
        "세종시에 엔비디아 GPU로 AI 데이터센터를 함께 짓는 한국 인터넷 기업",
        "네이버 세종 GAK 데이터센터에 엔비디아 Vera Rubin·Blackwell 칩을 배치해, 2028년까지 200MW 규모 AI 인프라를 단계적으로 구축합니다. 엔비디아는 제3자배정 유상증자에 참여해 지분 약 4.1%를 확보합니다.",
        "1조 3,412억원 제3자배정 유상증자 (656만주, 주당 204,500원) · 지분 약 4.1% · 납입(11/6)·상장(11/27) 완료",
    ),
    "GENB": (
        "생성형 AI로 새 단백질 구조를 설계하는 AI 신약개발 바이오텍",
        "엔비디아 벤처투자 조직 NVentures가 초기 단계에 베팅했습니다. 2026년 2월 나스닥에 상장했고, 천식·항암 등 여러 파이프라인을 임상 진행 중입니다.",
        # 13F 원 주수 833,325 · 9/30 평가액 $12.5M · NVentures 투자 원금 비공개
        "83만주 보유 · 2026.02 나스닥 상장",
    ),
    "IAM": (
        "AI로 항암제 후보 물질을 설계하는 바이오텍",
        "단백질과 약물이 어떻게 결합하는지 AI 모델(NeuralPLexer)로 예측해 신약 후보를 설계합니다. 엔비디아와는 모델을 엔비디아 하드웨어에 최적화하는 기술 협력을 하고, 이 모델 특허 일부를 공동 소유합니다. 2026년 10월 나스닥에 상장했습니다.",
        # 424B4 관계자 거래 표 · 시리즈 B $20M(2023) + B-4 $5M(2026) · 주식 병합 반영
        "183만주 보유 · 원금 $25M · 2026.10 나스닥 상장",
    ),
    "META": (
        "페이스북·인스타그램 운영사, 자체 AI 모델 Muse를 엔비디아 칩으로 키우는 중",
        "엔비디아와 Muse 모델의 학습·추론 성능을 함께 끌어올리고, 데이터센터에 엔비디아 Vera Rubin 칩과 Vera CPU, 네트워킹을 더 넓게 씁니다. Meta는 엔비디아의 큰 고객이기도 합니다.",
        # NVIDIA 보도자료 $3B · Meta 424B5 공모가 $625 · 주식 수 비공개
        "$3B 보통주 공모 참여 · 공모가 $625 · 2026.10",
    ),
    "SPCX": (
        "일론 머스크의 우주 기업. 엔비디아 xAI 투자가 지분 전환으로 이어진 케이스",
        "2026년 1월 엔비디아가 참여한 xAI 시리즈E($20B) 투자가, 2월 SpaceX의 xAI 인수합병으로 SpaceX Class A 주식으로 전환됐습니다. 6월 나스닥 상장 뒤 3분기에 지분을 6.3% 늘려, 9/30 기준 엔비디아 최대 보유 종목이 됐습니다.",
        # 13F 원 주수 130,472,925(Q3, Q2는 122,764,805) · 9/30 평가액 $19.68B · 첫 공시 10-Q·13F 2026.08.14 · xAI 투자 원금 비공개
        "1.3억주 보유 (xAI 투자분 전환) · 2026 Q3 6.3% 추가 매수",
    ),
}

# 영어판 — 동일 3섹션 구조 (In a nutshell / Why NVIDIA invested / Deal structure)
THESIS_EN = {
    "IREN": (
        "A company building a 5GW AI data center powered by NVIDIA GPUs",
        "NVIDIA needed a large data-center partner to handle surging AI compute demand, and IREN provides that infrastructure, paired with a 5-year GPU cloud services agreement.",
        "Warrant-based up to $2.1B (30M shares @$70) · 5-yr $3.4B GPU cloud deal",
    ),
    "GLW": (
        "Makes the optical fiber for NVIDIA AI data centers, manufactured in the US",
        "Data-center optical interconnect demand is exploding, and Corning handles US production with 3 new factories (NC·TX) that lift US optical output 10x.",
        "$500M upfront warrants (strike $180) · up to $3.2B · 3,000 jobs",
    ),
    "MRVL": (
        "Makes custom AI chips that link to NVIDIA GPUs at ultra-high speed in the same rack",
        "Co-develops 'NVLink Fusion,' binding Marvell's XPU with NVIDIA's next-gen Rubin GPU & Vera CPU in one rack at 1.8TB/s. Also co-developing silicon photonics (moving data with light).",
        "$2B investment · NVLink Fusion partnership · silicon photonics & 5G/6G co-R&D · agreed to acquire Lumentum (Nov 2026, all-stock, expected to close 1H 2028)",
    ),
    "LITE": (
        "Makes the laser & photonics components used in AI data-center optical networking",
        "Lumentum is the exclusive supplier of the high-end laser components central to optical interconnects, and is building a new US fab.",
        "$2B preferred-stock placement (2,876,415 shares @$695.31) · multi-billion purchase commitment · Marvell agreed to acquire Lumentum (Nov 2026, 4.5 Marvell shares per share, expected to close 1H 2028)",
    ),
    "COHR": (
        "Makes the high-speed optical transceivers that send/receive signals in AI data centers",
        "As data-center optical links jump to 800G·1.6T, Coherent supplies those transceivers and is expanding US manufacturing.",
        "$2B investment · optical networking purchase commitment included",
    ),
    "INTC": (
        "Co-develops products that fuse NVIDIA GPUs with Intel CPUs on a single chip",
        "Pairs Intel x86 CPUs with NVIDIA GPUs as 'chiplets' for integrated AI data-center & PC chips. One of the rare cases where NVIDIA took a direct 4% stake; it sold a quarter of it in Q3 2026.",
        "$5B direct equity stake (4% at purchase, 214.7M shares @$23.28) · trimmed 25% in Q3 2026, 161.1M shares held",
    ),
    "SNPS": (
        "Makes the software (EDA) that automates chip design",
        "Automates chip design with AI and accelerates it on the cloud, key to designing NVIDIA's own chips faster.",
        "$2B private placement (@$414.79/share) · trimmed 9.7% in Q3 2026, 4.35M shares held",
    ),
    "NOK": (
        "Puts NVIDIA GPUs into telecom base stations to build AI mobile networks",
        "Integrates NVIDIA GPUs into Nokia's 5G/6G base stations (RAN) to develop AI-driven next-gen telecom infrastructure.",
        "$1B investment · 2.9% stake at purchase (@$6.01/share) · 56% sold in Q3 2026, 72.9M shares held",
    ),
    "CRWV": (
        "The AI-dedicated cloud holding the most of NVIDIA's latest GPUs",
        "An AI cloud running NVIDIA H100·B200 at massive scale, and NVIDIA's strategic shareholder and top customer.",
        "47.2M shares · $4.11B as of 9/30 · $2B follow-on in 2026.01 (@$87.20) · joined 2025.03 IPO",
    ),
    "NBIS": (
        "A full-stack AI cloud deploying NVIDIA systems at scale",
        "Committed to deploying 5GW of NVIDIA systems by 2030. A core partner NVIDIA has invested in twice since 2024.",
        "$2B follow-on (2026.03) + $100M (2024.12) = $2.1B total",
    ),
    "PLTR": (
        "Co-builds a 'Sovereign AI operating system' for enterprises & governments with NVIDIA",
        "Stacks Palantir AIP·Ontology on NVIDIA Blackwell Ultra hardware to deliver fully self-contained (on-prem & air-gapped) AI. Jensen Huang called it 'the single most important enterprise stack in the world.'",
        "Not an equity investment · joint product partnership (NVIDIA models via AIP)",
    ),
    "6954.T": (
        "A Japanese robotics company putting NVIDIA AI into industrial robots",
        "Trains robots virtually with NVIDIA Isaac Sim (digital twin) and embeds Jetson on-robot computers to realize 'Physical AI.' FANUC stock jumped +9.4% on the announcement.",
        "Not an equity investment · Physical AI partnership · Isaac Sim + Jetson integration",
    ),
    "2454.TW": (
        "A Taiwanese chip designer, big in smartphone chips, now building AI chips with NVIDIA",
        "Uses NVIDIA's chip-linking technology (NVLink Fusion) to build custom data center chips, and extends the partnership to on-device AI and automotive chips. NVIDIA's first investment in a Taiwan-listed company.",
        "$3.5B overseas convertible bonds (~90% of a $3.9B offering) · 0% coupon, 5-year · up to ~1.67% if fully converted",
    ),
    "035420.KS": (
        "A Korean internet company co-building an NVIDIA-powered AI data center in Sejong",
        "NVIDIA GPUs (Vera Rubin, Blackwell) go into Naver's GAK data center in Sejong, scaling to 200MW of AI infrastructure by 2028. NVIDIA takes a ~4.1% stake via a third-party share placement.",
        "₩1.341T ($1B) third-party placement · 6,558,435 shares @₩204,500 · ~4.1% stake · paid 11/6, listed 11/27",
    ),
    "GENB": (
        "An AI drug-discovery biotech designing novel proteins with generative AI",
        "NVIDIA's venture arm NVentures backed it at an early stage. Listed on Nasdaq in February 2026, with multiple pipelines (asthma, oncology) in clinical trials.",
        "833,325 shares · $12.5M as of 9/30 · NVentures investment amount not disclosed · 2026.02 Nasdaq listing",
    ),
    "IAM": (
        "A biotech designing cancer drug candidates with AI",
        "Its AI model (NeuralPLexer) predicts how proteins and drug molecules bind, to design new drug candidates. NVIDIA collaborates on optimizing the models for NVIDIA hardware and co-owns part of the model's patent portfolio. Listed on Nasdaq in October 2026.",
        "1,827,692 shares · $25M invested · 2026.10 Nasdaq listing",
    ),
    "META": (
        "The company behind Facebook and Instagram, scaling its own Muse AI models on NVIDIA chips",
        "NVIDIA and Meta work together on training and inference performance for Muse, and Meta deploys NVIDIA Vera Rubin chips, Vera CPUs and networking more widely in its data centers. Meta is also one of NVIDIA's biggest customers.",
        "$3B in common stock offering · $625 per share · 2026.10",
    ),
    "SPCX": (
        "Elon Musk's space company. NVIDIA's xAI bet that converted into an equity stake",
        "NVIDIA's January 2026 participation in xAI's $20B Series E converted into SpaceX Class A shares when SpaceX acquired xAI in February. After SpaceX's June Nasdaq listing NVIDIA added 6.3% in Q3, making it NVIDIA's largest holding at 9/30.",
        "First disclosed via 10-Q + 13F (2026.08.14) · 130,472,925 shares · $19.68B (as of 9/30) · original xAI investment amount undisclosed",
    ),
}

# ── 13F 공시 히스토리 (검증된 것만) ─────────────────────────────────────────
# "quarter"는 실제 13F 보고 기준 분기(quarter-end)일 때만 적는다. PIPE·워런트·우선주·
# IPO·SC 13G 등 13F가 아닌 이벤트는 quarter를 아예 생략 — filed(사건 발생일)만 표시.
# 두 종류를 섞어서 quarter를 채우면 "Q2인데 8월?" 식으로 독자가 오독함(2026-08-17 확인).
FILINGS_HISTORY = [
    # 2026 Q3 13F (2026-11-16 접수, acc. 0001045810-26-000084). SEC EDGAR 원문 information_table.xml
    # 직접 대조 — 신규·청산 없음, 아래 4종목 외 COHR·CRWV·GENB·NBIS는 주식 수 동일. value_m은 9/30 평가액.
    {"ticker":"SPCX", "company":"SpaceX",            "quarter":"Q3 2026","filed":"2026-11-16","change":"122.8M → 130.5M주 (+6.3%)", "change_eng":"122.8M → 130.5M shares (+6.3%)", "change_type":"increase","value_m":19683.1},
    {"ticker":"INTC", "company":"Intel",             "quarter":"Q3 2026","filed":"2026-11-16","change":"214.8M → 161.1M주 (−25%)", "change_eng":"214.8M → 161.1M shares (−25%)", "change_type":"decrease","value_m":19366.9},
    {"ticker":"SNPS", "company":"Synopsys",          "quarter":"Q3 2026","filed":"2026-11-16","change":"4.82M → 4.35M주 (−9.7%)", "change_eng":"4.82M → 4.35M shares (−9.7%)", "change_type":"decrease","value_m":1893.8},
    {"ticker":"NOK",  "company":"Nokia",             "quarter":"Q3 2026","filed":"2026-11-16","change":"166.4M → 72.9M주 (−56%)", "change_eng":"166.4M → 72.9M shares (−56%)", "change_type":"decrease","value_m":738.8},
    # Iambic 나스닥 상장(2026-10-15) — 13F 대상 아님(상장 전 사모 투자). 424B4 관계자 거래 표 원문:
    # 시리즈 B 1,536,034주 $20.0M + B-4 291,658주 $5.0M, 주식 병합 반영.
    # Meta 보통주 공모(424B5, 2026.10.26) — 13F 반영은 Q4분(2027.02). NVIDIA 몫 $3B는 NVIDIA 보도자료 기준.
    {"ticker":"META", "company":"Meta Platforms",    "filed":"2026-10-26","change":"보통주 공모 참여 · 공모가 $625", "change_eng":"Common stock offering · $625 per share", "change_type":"new","value_m":3000.0},
    {"ticker":"IAM", "company":"Iambic Therapeutics", "filed":"2026-10-15","change":"나스닥 상장 · 1,827,692주 (시리즈 B·B-4 $25M)", "change_eng":"Nasdaq IPO · 1,827,692 shares (Series B & B-4, $25M)", "change_type":"new","value_m":25.0},
    # MediaTek 해외 전환사채(2026-08-31 발표) — 13F 대상 아님(대만 상장, 사채 인수). 발표일은
    # MediaTek 공식 X 게시물 시각으로 확정. 전환 조건은 TrendForce 단독, MOPS 원문 미열람.
    {"ticker":"2454.TW", "company":"MediaTek",       "filed":"2026-08-31","change":"해외 전환사채 · 무이자 5년", "change_eng":"Overseas convertible bonds · 0% coupon, 5-year", "change_type":"new","value_m":3500.0},
    # 2026 Q2 13F (2026-08-14 접수, acc. 0001045810-26-000065). SEC EDGAR 원문
    # information_table.xml 직접 대조 완료 — SpaceX 신규 편입 외 기존 7종목 주식수 전량 동일.
    {"ticker":"SPCX", "company":"SpaceX",            "quarter":"Q2 2026","filed":"2026-08-14","change":"122,764,805주 (xAI 투자분, SpaceX·xAI 합병으로 전환)", "change_eng":"122,764,805 shares (converted from xAI stake via SpaceX-xAI merger)", "change_type":"new","value_m":20975.6},
    # Naver 공시(주요사항보고서·유상증자결정, 2026-07-27) — 13F 대상 아님(한국 상장, 직접 신주 인수).
    # 2026-11-03 [기재정정]으로 주식 수 6,558,435주·1조 3,412억원 확정, 납입 11/6·상장 11/27(DART API 원문). 11-06 발행결과 공시로 납입 완료 확인. 2026-12-27 KRX 상장주식수 158,687,629주로 신주 반영(상장) 확인.
    {"ticker":"035420.KS", "company":"Naver",        "filed":"2026-07-27","change":"제3자배정 유상증자 참여 · 약 4.1% 지분", "change_eng":"Third-party share placement · ~4.1% stake", "change_type":"new","value_m":1000.0},
    # SC 13G (2026-07-20, NVIDIA Corp 제출) — 13F 분기 공시 아님, 신규 매수 아니고 기존 워런트
    # 재분류(60일 내 행사가능 규정)로 지분율만 8.3%→9.3% 갱신. SEC EDGAR 원문 확인(acc 0001045810-26-000062).
    {"ticker":"NBIS", "company":"Nebius Group",      "filed":"2026-07-20","change":"SC 13G · 9.3% 지분(워런트 포함 2,226만주), 신규 매수 아님", "change_eng":"SC 13G · 9.3% stake (22.26M shares incl. warrant), not a new purchase", "change_type":"increase","value_m":None},
    # 2026 Q2 신규  —  change/change_eng = 상태어·중복금액 제거한 '상세'만 (배지·우측금액이 상태·총액 담당)
    {"ticker":"IREN", "company":"IREN Ltd",          "filed":"2026-05-07","change":"워런트 · 행사가 $70",                "change_eng":"Warrant · strike $70",                     "change_type":"new",      "value_m":2100.0},
    {"ticker":"GLW",  "company":"Corning",           "filed":"2026-05-06","change":"워런트 · 선불 $500M",                "change_eng":"Warrant · $500M upfront",                  "change_type":"new",      "value_m":3200.0},
    # 2026 Q1 — 13F 공시 (2026-05-15)
    {"ticker":"CRWV", "company":"CoreWeave",         "quarter":"Q1 2026","filed":"2026-05-15","change":"24.3M → 47.2M주 (+95%)",            "change_eng":"24.3M → 47.2M shares (+95%)",              "change_type":"increase", "value_m":3660.0},
    {"ticker":"COHR", "company":"Coherent Corp",     "quarter":"Q1 2026","filed":"2026-05-15","change":"보통주 13F · 7.8M주",               "change_eng":"13F common · 7.8M shares",                 "change_type":"new",      "value_m":1855.0},
    {"ticker":"GENB", "company":"Generate Biomedicines","quarter":"Q1 2026","filed":"2026-05-15","change":"보통주 13F · 833,325주 (2026.02 나스닥 상장)", "change_eng":"13F common · 833,325 shares (2026.02 Nasdaq listing)", "change_type":"new",      "value_m":10.4},
    {"ticker":"MRVL", "company":"Marvell Technology","filed":"2026-03-31","change":"전환우선주 · 전환 시 최대 21.78M주",  "change_eng":"Convertible preferred · up to 21.78M shares","change_type":"new",    "value_m":2000.0},
    {"ticker":"LITE", "company":"Lumentum",          "filed":"2026-03-02","change":"전환우선주 · 전환 시 2.88M주",        "change_eng":"Convertible preferred · 2.88M shares",     "change_type":"new",      "value_m":2000.0},
    # CoreWeave 8-K 보도자료(2026-01-26) 원문 확인. $2B / $87.20 ≈ 22.9M주 — Q1 13F 증가분(24.3M→47.2M)과 일치
    {"ticker":"CRWV", "company":"CoreWeave",         "filed":"2026-01-26","change":"보통주 · @$87.20",                  "change_eng":"Common · @$87.20",                         "change_type":"increase", "value_m":2000.0},
    # 2025 보유
    {"ticker":"INTC", "company":"Intel",             "filed":"2025-09-18","change":"사모(PIPE) · @$23.28",              "change_eng":"PIPE · @$23.28",                           "change_type":"new",      "value_m":5000.0},
    {"ticker":"INTC", "company":"Intel",             "filed":"2025-12-29","change":"214.7M주 취득 완료 (~4%)",           "change_eng":"214.7M shares acquired (~4%)",             "change_type":"increase", "value_m":5000.0},
    {"ticker":"SNPS", "company":"Synopsys",          "filed":"2025-12-01","change":"사모(PIPE)",                        "change_eng":"PIPE",                                     "change_type":"new",      "value_m":2000.0},
    {"ticker":"NOK",  "company":"Nokia",             "filed":"2025-10-28","change":"보통주 · 2.9% 지분",                "change_eng":"Common · 2.9% stake",                      "change_type":"new",      "value_m":1000.0},
    {"ticker":"NBIS", "company":"Nebius Group",      "filed":"2026-03-11","change":"사모(PIPE) · 추가 투자",            "change_eng":"PIPE · follow-on",                         "change_type":"increase","value_m":2000.0},
    {"ticker":"NBIS", "company":"Nebius Group",      "filed":"2024-12-10","change":"사모(PIPE)",                        "change_eng":"PIPE",                                     "change_type":"new",      "value_m":100.0},
    {"ticker":"CRWV", "company":"CoreWeave",         "filed":"2025-03-28","change":"IPO 참여",                          "change_eng":"IPO participation",                        "change_type":"new",      "value_m":None},
    # 청산
    {"ticker":"RXRX", "company":"Recursion Pharma", "filed":"2023-07-12","change":"사모(PIPE)",                         "change_eng":"PIPE",                                     "change_type":"new",      "value_m":50.0},
    {"ticker":"RXRX", "company":"Recursion Pharma", "quarter":"Q4 2025","filed":"2026-02-17","change":"전량 청산",                          "change_eng":"Full exit",                                "change_type":"exit",     "value_m":None},
    {"ticker":"ARM",  "company":"Arm Holdings",     "filed":"2023-09-14","change":"IPO 참여",                            "change_eng":"IPO participation",                        "change_type":"new",      "value_m":None},
    {"ticker":"ARM",  "company":"Arm Holdings",     "quarter":"Q4 2025","filed":"2026-02-17","change":"전량 청산 · 1.1M주",                "change_eng":"Full exit · 1.1M shares",                  "change_type":"exit",     "value_m":140.0},
    {"ticker":"WRD",  "company":"WeRide",           "quarter":"Q4 2024","filed":"2025-02-14","change":"보통주 13F · 1.7M주",               "change_eng":"13F common · 1.7M shares",                 "change_type":"new",      "value_m":24.0},
    {"ticker":"WRD",  "company":"WeRide",           "quarter":"Q4 2025","filed":"2026-02-17","change":"전량 청산",                          "change_eng":"Full exit",                                "change_type":"exit",     "value_m":None},
    {"ticker":"SOUN", "company":"SoundHound AI",    "quarter":"Q4 2023","filed":"2024-02-14","change":"보통주 13F · 1.73M주",              "change_eng":"13F common · 1.73M shares",                "change_type":"new",      "value_m":3.99},
    {"ticker":"SOUN", "company":"SoundHound AI",    "quarter":"Q4 2024","filed":"2025-02-14","change":"전량 청산",                          "change_eng":"Full exit",                                "change_type":"exit",     "value_m":None},
    {"ticker":"SERV", "company":"Serve Robotics",   "quarter":"Q2 2024","filed":"2024-08-14","change":"보통주 13F · 3.73M주",              "change_eng":"13F common · 3.73M shares",                "change_type":"new",      "value_m":None},
    {"ticker":"SERV", "company":"Serve Robotics",   "quarter":"Q4 2024","filed":"2025-02-14","change":"전량 청산",                          "change_eng":"Full exit",                                "change_type":"exit",     "value_m":None},
    {"ticker":"APLD", "company":"Applied Digital",  "quarter":"Q3 2024","filed":"2024-11-14","change":"보통주 13F · 7.72M주 (3.6%)",        "change_eng":"13F common · 7.72M shares (3.6%)",         "change_type":"new",      "value_m":None},
    {"ticker":"APLD", "company":"Applied Digital",  "quarter":"Q4 2025","filed":"2026-02-17","change":"전량 청산",                          "change_eng":"Full exit",                                "change_type":"exit",     "value_m":None},
    {"ticker":"NNOX", "company":"Nano-X Imaging",   "quarter":"Q4 2023","filed":"2024-02-14","change":"보통주 13F · 59.6K주 (0.16%)",       "change_eng":"13F common · 59.6K shares (0.16%)",        "change_type":"new",      "value_m":None},
    {"ticker":"NNOX", "company":"Nano-X Imaging",   "quarter":"Q4 2024","filed":"2025-02-14","change":"전량 청산",                          "change_eng":"Full exit",                                "change_type":"exit",     "value_m":None},
]

# 최신 13F 공시일 — FILINGS_HISTORY에서 파생 (quarter가 있는 항목만; PIPE·워런트·SC 13G 등
# 13F가 아닌 이벤트는 quarter를 안 채우므로 자동 제외됨). 상수를 따로 안 두는 이유:
# scripts/check_13f.py의 알림 조건과 여기 표시값이 서로 다른 상수를 보다가 어긋나
# 반영 완료된 공시에 알림이 계속 온 사고(2026-08-23) 재발 방지. 새 13F를 이 리스트에
# quarter와 함께 추가하는 순간 알림도, 사이드바 표시도 자동으로 같이 갱신됨.
_LATEST_13F = max((f for f in FILINGS_HISTORY if f.get("quarter")), key=lambda f: f["filed"])
LAST_13F_FILED = _LATEST_13F["filed"]
LAST_13F_QUARTER = _LATEST_13F["quarter"]

BADGE_MAP = {
    "core":    '<span class="badge-core">CORE</span>',
    "new":     '<span class="badge-new">NEW</span>',
    "seed":    '<span class="badge-seed">SEED</span>',
    "watch":   '<span class="badge-watch">WATCH</span>',
    "partner": '<span class="badge-partner">PARTNER</span>',
    "exited":  '<span class="badge-exited">EXITED</span>',
}

SECTOR_NAMES = {
    "반도체/파운드리":  {"KOR": "반도체/파운드리",   "ENG": "Semiconductor/Foundry"},
    "EDA/칩 설계":     {"KOR": "EDA/칩 설계",       "ENG": "EDA/Chip Design"},
    "통신 인프라":      {"KOR": "통신 인프라",        "ENG": "Telecom Infrastructure"},
    "클라우드 GPU":    {"KOR": "클라우드 GPU",       "ENG": "Cloud GPU"},
    "산업 로봇":        {"KOR": "산업 로봇",          "ENG": "Industrial Robot"},
    "광학 트랜시버":    {"KOR": "광학 트랜시버",      "ENG": "Optical Transceiver"},
    "광학 부품":        {"KOR": "광학 부품",          "ENG": "Optical Components"},
    "광학 소재/제조":   {"KOR": "광학 소재/제조",     "ENG": "Optical Materials/Mfg"},
    "반도체/광연결":    {"KOR": "반도체/광연결",      "ENG": "Semi/Optical Interconnect"},
    "AI 신약개발":      {"KOR": "AI 신약개발",        "ENG": "AI Drug Discovery"},
    "반도체 IP":        {"KOR": "반도체 IP",          "ENG": "Semiconductor IP"},
    "팹리스 반도체":    {"KOR": "팹리스 반도체",      "ENG": "Fabless Semiconductor"},
    "AI 데이터센터":    {"KOR": "AI 데이터센터",      "ENG": "AI Data Center"},
    "자율주행":         {"KOR": "자율주행",           "ENG": "Autonomous Driving"},
    "자율주행 로봇":    {"KOR": "자율주행 로봇",      "ENG": "Autonomous Robot"},
    "AI/음성인식":      {"KOR": "AI/음성인식",        "ENG": "AI/Speech Recognition"},
    "AI 의료영상":      {"KOR": "AI 의료영상",        "ENG": "AI Medical Imaging"},
    "우주·위성":        {"KOR": "우주·위성",          "ENG": "Space·Satellite"},
}

def sector_name(s):
    lang = st.session_state.get("lang", "KOR")
    return SECTOR_NAMES.get(s, {}).get(lang, s)

# ── 섹터 → 상위 카테고리 통합 (파이 그래프용; 세부 섹터는 카드 호버에 그대로 유지) ──
SECTOR_GROUP = {
    "클라우드 GPU": "AI 인프라·클라우드", "AI 데이터센터": "AI 인프라·클라우드",
    "광학 소재/제조": "광학·광연결", "광학 부품": "광학·광연결",
    "광학 트랜시버": "광학·광연결", "반도체/광연결": "광학·광연결",
    "반도체/파운드리": "반도체·설계", "EDA/칩 설계": "반도체·설계", "반도체 IP": "반도체·설계", "팹리스 반도체": "반도체·설계",
    "통신 인프라": "통신", "AI 소프트웨어": "AI 소프트웨어",
    "산업 로봇": "로봇·피지컬AI", "자율주행": "로봇·피지컬AI", "자율주행 로봇": "로봇·피지컬AI",
    "AI 신약개발": "헬스·바이오 AI", "AI 의료영상": "헬스·바이오 AI", "AI/음성인식": "기타 AI",
    "우주·위성": "우주·위성",
}
CAT_COLORS = {
    "AI 인프라·클라우드": "#a3e635", "광학·광연결": "#f59e0b", "반도체·설계": "#8b5cf6",
    "통신": "#06b6d4", "AI 소프트웨어": "#ec4899", "로봇·피지컬AI": "#22c55e",
    "헬스·바이오 AI": "#14b8a6", "기타 AI": "#a855f7", "우주·위성": "#60a5fa",
}
CAT_NAMES = {
    "AI 인프라·클라우드": {"KOR": "AI 인프라·클라우드", "ENG": "AI Infra·Cloud"},
    "광학·광연결":       {"KOR": "광학·광연결",        "ENG": "Optics·Interconnect"},
    "반도체·설계":       {"KOR": "반도체·설계",        "ENG": "Semiconductor·Design"},
    "통신":             {"KOR": "통신",              "ENG": "Telecom"},
    "AI 소프트웨어":     {"KOR": "AI 소프트웨어",      "ENG": "AI Software"},
    "로봇·피지컬AI":     {"KOR": "로봇·피지컬AI",      "ENG": "Robotics·Physical AI"},
    "헬스·바이오 AI":    {"KOR": "헬스·바이오 AI",     "ENG": "Health·Bio AI"},
    "기타 AI":          {"KOR": "기타 AI",           "ENG": "Other AI"},
    "우주·위성":        {"KOR": "우주·위성",         "ENG": "Space·Satellite"},
}
def cat_name(g):
    lang = st.session_state.get("lang", "KOR")
    return CAT_NAMES.get(g, {}).get(lang, g)

def disp_ticker(tk, name=None):
    """화면 표시용 티커 — 거래소 접미사(.T·.KS·.KQ·.TW) 제거. 숫자 코드만 남으면(예: 035420)
    알아보기 힘드니 종목명으로 대체. 데이터 조회 키(stock_data 등)는 원본 티커 그대로 사용할 것."""
    disp = re.sub(r"\.(T|KS|KQ|TW)$", "", tk)
    if disp.isdigit() and name:
        return name.upper()
    return disp

# 데이터센터 밸류체인 단계 — 카테고리는 SECTOR_GROUP 값을 그대로 참조(SSOT), 라벨/설명은 t() 키
VC_STAGES = [
    ("반도체·설계",       "vc_stage_supply", "vc_desc_supply"),
    ("AI 인프라·클라우드", "vc_stage_core",   "vc_desc_core"),
    ("광학·광연결",       "vc_stage_intra",  "vc_desc_intra"),
    ("통신",             "vc_stage_ext",    "vc_desc_ext"),
]

def _valuechain_html(current_only, amt_key="invest_amt_m"):
    """밸류체인 흐름도 — 종목/금액은 런타임 집계(하드코딩 금지), 빈 단계는 회색 점선 처리.
    파트너십(지분 없음)은 제외 — current_only에 이미 안 들어있음.
    amt_key: "invest_amt_m"(투자 약정액) 또는 "fmv_m"(13F 평가액) — 두 기준은 서로 다른
    부분집합의 종목만 커버하므로(각주 금지, [[project-nvda-tracker-invest-amt-mixed-basis]]) 섞지 않는다."""
    agg = {}
    for c in current_only:
        if not c.get(amt_key):
            continue
        grp = SECTOR_GROUP.get(c["sector"], c["sector"])
        agg.setdefault(grp, []).append((c["ticker"], c["name"], c[amt_key]))
    boxes = []
    for i, (cat, stage_key, desc_key) in enumerate(VC_STAGES):
        items = agg.get(cat, [])
        color = CAT_COLORS.get(cat, "#828a94")
        if items:
            total = sum(a for _, _, a in items)
            tickers = " · ".join(disp_ticker(tk, nm) for tk, nm, _ in items)
            amt_html = f'<div class="vc-amt" style="color:{color}">${total/1000:.2f}B</div>'
            tk_html = f'<div class="vc-tickers">{tickers}</div>'
            empty_cls = ""
        else:
            amt_html = f'<div class="vc-amt vc-empty">{t("vc_empty")}</div>'
            tk_html = ""
            empty_cls = " vc-box-empty"
        boxes.append(
            f'<div class="vc-box{empty_cls}" style="border-color:{color if items else "#2a2d33"}">'
            f'<div class="vc-stage-lbl">{t(stage_key)}</div>'
            f'<div class="vc-name" style="color:{color if items else "#828a94"}">{cat_name(cat)}</div>'
            f'{amt_html}{tk_html}'
            f'<div class="vc-desc">{t(desc_key)}</div>'
            f'</div>'
        )
    flow = '<div class="vc-arrow" aria-hidden="true"></div>'.join(boxes)
    return (
        f'<div class="vc-wrap" role="img" aria-label="{html.escape(t("vc_aria"))}">'
        f'<div class="vc-flow">{flow}</div>'
        f'</div>'
    )

def get_change_style():
    # (좌측 컬러바 class, 배지 배경, 배지 글자) — 색은 타임라인 color_map과 일치
    return {
        "new":      ("filing-new",      "rgba(34,197,94,.16)",   "#4ade80", t("change_new")),
        "increase": ("filing-increase", "rgba(74,144,217,.18)",  "#7ab8f5", t("change_increase")),
        "decrease": ("filing-decrease", "rgba(224,86,86,.18)",   "#f08a8a", t("change_decrease")),
        "exit":     ("filing-exit",     "rgba(139,148,158,.18)", "#b0b8c2", t("change_exit")),
        "hold":     ("filing-hold",     "rgba(99,102,241,.18)",  "#a5a8f5", t("change_hold")),
    }

# ── fetch ────────────────────────────────────────────────────────────────────
# 해외 상장 종목의 시총을 달러로 환산할 환율 — 통화: (Yahoo 심볼, 조회 실패 시 기본값).
# 새 해외 시장 종목을 넣을 때는 여기 한 줄과 scripts/fetch_market_data.py 의 같은 표만 고치면 됨.
FX_PAIRS = {"JPY": ("USDJPY=X", 150.0), "KRW": ("USDKRW=X", 1400.0), "TWD": ("USDTWD=X", 32.0)}

@st.cache_data(ttl=300)
def fetch_fx():
    out = {}
    for cur, (sym, fallback) in FX_PAIRS.items():
        try:
            info = yf.Ticker(sym).info
            rate = info.get("regularMarketPrice") or info.get("currentPrice")
            out[cur] = rate if rate else fallback
        except Exception:
            out[cur] = fallback
    return out

def _snapshot_fx(raw):
    """스냅샷의 환율 — 기본값 위에 옛 형식(usdjpy·usdkrw 키)과 새 형식(fx 표)을 차례로 덮음."""
    fx = {cur: fallback for cur, (_, fallback) in FX_PAIRS.items()}
    if raw.get("usdjpy"): fx["JPY"] = raw["usdjpy"]
    if raw.get("usdkrw"): fx["KRW"] = raw["usdkrw"]
    fx.update(raw.get("fx") or {})
    return fx

def _fetch_one(ticker):
    # Yahoo rate-limit(특히 클라우드 IP) 대응 — 실패 시 백오프 후 재시도
    last_err = "unknown"
    for attempt in range(3):
        try:
            t = yf.Ticker(ticker)
            info = t.info
            hist = t.history(period="1y")
            price = (info.get("currentPrice") or info.get("regularMarketPrice")
                     or (hist["Close"].iloc[-1] if not hist.empty else None))
            if price is None and (hist is None or hist.empty):
                raise ValueError("empty response (rate-limit?)")
            prev  = info.get("regularMarketPreviousClose") or (
                hist["Close"].iloc[-2] if len(hist) > 1 else price)
            change_pct = ((price - prev) / prev * 100) if price and prev else None
            ytd_h = hist[hist.index >= f"{date.today().year}-01-01"]["Close"]
            ytd_pct = ((price - ytd_h.iloc[0]) / ytd_h.iloc[0] * 100
                       if not ytd_h.empty and price else None)
            return {
                "price": price, "change_pct": change_pct,
                "market_cap": info.get("marketCap"),
                "pe_ratio": info.get("trailingPE"),
                "ps_ratio": info.get("priceToSalesTrailing12Months"),
                "week52_high": info.get("fiftyTwoWeekHigh"),
                "week52_low":  info.get("fiftyTwoWeekLow"),
                "ytd_pct": ytd_pct, "hist": hist,
                "currency": info.get("currency","USD"),
            }
        except Exception as e:
            last_err = str(e)
            if attempt < 2:
                time.sleep(1.2 * (attempt + 1))  # 1.2s, 2.4s 백오프
    return {"error": last_err}

@st.cache_data(ttl=300)
def fetch_stock_data(tickers):
    # 종목별 yfinance 호출을 병렬화 — 콜드 로드 20~40s → ~6s
    # max_workers는 Yahoo rate-limit(클라우드 IP burst 차단) 완화를 위해 3으로 제한
    tickers = list(tickers)
    with ThreadPoolExecutor(max_workers=3) as ex:
        results = list(ex.map(_fetch_one, tickers))
    return dict(zip(tickers, results))

def _revive_hist(closes):
    # JSON 의 [["YYYY-MM-DD", close], ...] → 기존 코드가 기대하는 DataFrame 으로 복원
    # (hist.index / hist["Close"] / hist.empty 그대로 동작)
    if not closes:
        return pd.DataFrame()
    idx = pd.to_datetime([d for d, _ in closes])
    return pd.DataFrame({"Close": [c for _, c in closes]}, index=idx)

@st.cache_data(ttl=300)
def load_market_data():
    # data/market_data.json 스냅샷을 읽음 (GitHub Actions 가 매일 갱신 — 전일 종가 기준).
    # Streamlit Cloud 공유 IP 의 Yahoo rate-limit("Too Many Requests") 회피:
    # 앱은 Yahoo 를 직접 호출하지 않고 이 파일만 읽음.
    # 파일이 없거나 깨졌으면 None 반환 → 호출부에서 live fetch 로 fallback.
    import json, os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "market_data.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return None
    def _revive_dict(d):
        out = {}
        for tk, q in d.items():
            if "error" in q:
                out[tk] = q
                continue
            q = dict(q)
            q["hist"] = _revive_hist(q.get("hist") or [])
            out[tk] = q
        return out
    return {
        "quotes": _revive_dict(raw.get("quotes", {})),
        "benchmarks": _revive_dict(raw.get("benchmarks", {})),
        "fx": _snapshot_fx(raw),
        "generated_at": raw.get("generated_at", ""),
    }

def _finnhub_key():
    """secrets 어디에 있든 FINNHUB_API_KEY 탐색 — 최상위 우선, 없으면 [admin]/[telegram] 등
    섹션 안까지 뒤지고, 마지막으로 환경변수. TOML에서 섹션 헤더 아래에 키를 넣어 nested되는
    배치 footgun을 코드 레벨에서 무력화(Cloud Secrets에 [admin] 등 기존 섹션이 있을 때 흔함)."""
    try:
        if "FINNHUB_API_KEY" in st.secrets:
            return st.secrets["FINNHUB_API_KEY"]
        for _sec in st.secrets:
            try:
                _v = st.secrets[_sec]
                if hasattr(_v, "get") and _v.get("FINNHUB_API_KEY"):
                    return _v["FINNHUB_API_KEY"]
            except Exception:
                pass
    except Exception:
        pass
    import os
    return os.environ.get("FINNHUB_API_KEY")

@st.cache_data(ttl=90, show_spinner=False)
def fetch_live_quotes(symbols):
    """Finnhub /quote 로 실시간 시세(현재가 c·등락% dp·체결시각 t)를 받음.
    키 기반 인증이라 Streamlit Cloud 공유 IP rate-limit 무관(yfinance IP밴 회피). ttl 캐시로
    세션 수와 무관하게 90초당 1회만 호출 → 60콜/분 한도 대비 여유. 키 없거나 실패 시 {} (스냅샷 폴백).
    무료 미커버(예: 도쿄 6954.T → c=0/403)는 자동 제외하고 일일 스냅샷이 담당."""
    key = _finnhub_key()
    if not key:
        return {}
    import json as _json, urllib.request, urllib.parse
    def _one(sym):
        try:
            url = "https://finnhub.io/api/v1/quote?symbol=%s&token=%s" % (urllib.parse.quote(sym), key)
            with urllib.request.urlopen(url, timeout=6) as r:
                q = _json.load(r)
            c = q.get("c")
            if c:  # 0/None = 미커버 → 제외
                return sym, {"price": float(c), "change_pct": q.get("dp"), "ts": q.get("t") or 0}
        except Exception:
            pass
        return sym, None
    out = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        for sym, res in ex.map(_one, symbols):
            if res:
                out[sym] = res
    return out

def overlay_live_quotes(stock_data, tickers):
    """스냅샷(히스토리·시총·PER·52주는 그대로) 위에 Finnhub 실시간 시세를 덮어씀:
    US 종목의 price·change_pct·ytd_pct만 갱신. YTD는 스냅샷 price·ytd에서 역산한 '연초가'로
    실시간가 기준 재계산(히스토리 재파싱 불필요). 키/호출 실패 시 무변경(스냅샷 유지).
    반환: {'live': bool, 'ts': 최신체결epoch, 'n': 갱신 종목수}."""
    us = tuple(tk for tk in tickers if not tk.endswith(".T"))
    live = fetch_live_quotes(us)
    if not live:
        return {"live": False}
    newest, n = 0, 0
    for tk, q in live.items():
        sd = stock_data.get(tk)
        if not sd or "error" in sd:
            continue
        p_snap, ytd_snap = sd.get("price"), sd.get("ytd_pct")
        sd["price"] = q["price"]
        if q.get("change_pct") is not None:
            sd["change_pct"] = q["change_pct"]
        if ytd_snap is not None and p_snap:
            ys = p_snap / (1 + ytd_snap / 100.0)  # 연초가 역산
            if ys:
                sd["ytd_pct"] = (q["price"] / ys - 1) * 100.0
        newest = max(newest, q.get("ts") or 0)
        n += 1
    return {"live": n > 0, "ts": newest, "n": n}

def _fmt_count(n):
    """방문자 수 포맷 — 만 단위부터 K(소수 1자리 절사, 30.0K→30K), 미만은 콤마."""
    if n is None:
        return None
    return f"{int(n / 100) / 10:g}K" if n >= 10_000 else f"{n:,}"

def _active_sessions():
    """현재 동시 접속 수 = 런타임 활성 웹소켓 세션 수.
    공개 API가 없어 내부 API 사용 — 버전업으로 깨지면 1(본인)로 폴백,
    배지는 VIS_MIN_ONLINE 미만을 숨기므로 폴백 시 접속 표기가 자연 비활성화됨."""
    try:
        from streamlit.runtime import get_instance
        return max(1, len(get_instance()._session_mgr.list_active_sessions()))
    except Exception:
        return 1

def _ga4_conf():
    """Secrets에서 GA4 property id·서비스계정을 배치에 관대하게 탐색.
    _finnhub_key와 같은 원칙 — Cloud Secrets에서 최상위 키가 기존 섹션 아래로
    nested되는 footgun(FINNHUB 사고)을 코드에서 무력화. property id는 최상위 →
    모든 섹션 순으로, 서비스계정은 섹션명과 무관하게 필드(private_key+client_email)로 식별."""
    prop, sa = None, None
    try:
        prop = st.secrets.get("GA4_PROPERTY_ID")
        for name in st.secrets:
            sec = st.secrets.get(name)
            if not hasattr(sec, "get"):
                continue
            prop = prop or sec.get("GA4_PROPERTY_ID") or sec.get("ga4_property_id")
            if sec.get("private_key") and sec.get("client_email"):
                sa = dict(sec)
    except Exception:
        pass
    return (str(prop) if prop else None), sa

@st.cache_data(ttl=3600, show_spinner=False)
def fetch_ga_total_users():
    """GA4 Data API로 누적 사용자(totalUsers) 실제값. 시간당 1회만 호출(캐시).
    Secrets 필요: GA4_PROPERTY_ID + 서비스계정 JSON 섹션(배치 관대 — _ga4_conf).
    미설정/실패 시 None → 배지에서 누적만 생략(가짜 숫자 폴백 없음)."""
    try:
        prop, sa = _ga4_conf()
        if not prop or not sa:
            return None
        from google.oauth2 import service_account
        from google.auth.transport.requests import AuthorizedSession
        creds = service_account.Credentials.from_service_account_info(
            sa, scopes=["https://www.googleapis.com/auth/analytics.readonly"])
        r = AuthorizedSession(creds).post(
            f"https://analyticsdata.googleapis.com/v1beta/properties/{prop}:runReport",
            json={"dateRanges": [{"startDate": "2020-01-01", "endDate": "today"}],
                  "metrics": [{"name": "totalUsers"}]},
            timeout=10)
        r.raise_for_status()
        rows = r.json().get("rows") or []
        return int(rows[0]["metricValues"][0]["value"]) if rows else 0
    except Exception:
        return None

def _parse_ga_report(js):
    """runReport 응답을 {dateRange 이름: {metric: int}}로. 행 순서를 믿지 않는다.

    dateRanges를 2개 이상 보내면 GA4가 응답에 dateRange 차원을 자동으로 끼워
    넣는다. 행 순서는 보장이 없으므로 요청에서 준 이름표로 매핑한다.
    """
    dims = [d.get("name") for d in (js.get("dimensionHeaders") or [])]
    mets = [m.get("name") for m in (js.get("metricHeaders") or [])]
    di = dims.index("dateRange") if "dateRange" in dims else None
    out = {}
    for row in (js.get("rows") or []):
        dv = row.get("dimensionValues") or []
        key = dv[di]["value"] if (di is not None and di < len(dv)) else "all"
        mv = row.get("metricValues") or []
        vals = {}
        for i, m in enumerate(mets):
            try:
                vals[m] = int(mv[i]["value"])
            except Exception:
                vals[m] = None
        out[key] = vals
    return out


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_ga_usage():
    """관리자 패널용 이용 지표. DAU/WAU/MAU + 누적을 runReport 1회로 받는다.

    GA4는 dateRanges를 4개까지 받는데 필요한 게 정확히 4개다. 상대 날짜 표기
    (yesterday/NdaysAgo)를 쓰면 타임존 계산을 우리가 안 해도 된다.
    실패 시 (None, 사유) — 배지와 같은 원칙으로 가짜 숫자 폴백은 두지 않는다.
    """
    prop, sa = _ga4_conf()
    if not prop or not sa:
        return None, "GA4 설정 없음 (property id 또는 서비스계정 미발견)"
    try:
        from google.oauth2 import service_account
        from google.auth.transport.requests import AuthorizedSession
        creds = service_account.Credentials.from_service_account_info(
            sa, scopes=["https://www.googleapis.com/auth/analytics.readonly"])
        r = AuthorizedSession(creds).post(
            f"https://analyticsdata.googleapis.com/v1beta/properties/{prop}:runReport",
            json={
                "dateRanges": [
                    {"name": "dau", "startDate": "yesterday",  "endDate": "yesterday"},
                    {"name": "wau", "startDate": "7daysAgo",   "endDate": "yesterday"},
                    {"name": "mau", "startDate": "30daysAgo",  "endDate": "yesterday"},
                    {"name": "all", "startDate": "2020-01-01", "endDate": "today"},
                ],
                "metrics": [{"name": n} for n in
                            ("activeUsers", "totalUsers", "newUsers",
                             "sessions", "screenPageViews")],
            },
            timeout=15)
        if r.status_code != 200:
            err = r.json().get("error", {})
            return None, f"API {r.status_code}: {err.get('status','')} {err.get('message','')[:200]}"
        return _parse_ga_report(r.json()), None
    except Exception as e:
        return None, f"{type(e).__name__}: {str(e)[:200]}"


@st.cache_data(ttl=600)
def fetch_news(ticker):
    try:
        return yf.Ticker(ticker).news or []
    except Exception:
        return []

def fmt_cap(v, currency="USD", fx=None):
    if v is None: return "—"
    if currency != "USD" and fx and fx.get(currency):
        v = v / fx[currency]
    if v >= 1e12: return f"${v/1e12:.2f}T"
    if v >= 1e9:  return f"${v/1e9:.1f}B"
    if v >= 1e6:  return f"${v/1e6:.0f}M"
    return f"${v:,.0f}"

def fmt_price(v, currency="USD"):
    if v is None: return "—"
    symbol = {"JPY": "¥", "KRW": "₩", "TWD": "NT$"}.get(currency, "$")
    return f"{symbol}{v:,.2f}"

def fmt_usd_hint(v, currency="USD", fx=None):
    """해외 종목 현재가 아래 줄에 붙일 달러 환산값(~$154). 달러 종목이거나 환율이 없으면 빈 문자열.
    현지 가격 줄보다 항상 짧아서 표 칸 넓이를 바꾸지 않는다 — 한 줄로 붙이면 행마다 칸이 어긋남."""
    if v is None or currency == "USD" or not fx or not fx.get(currency):
        return ""
    return (f'<span style="display:block;font-size:0.7rem;color:#828a94;font-weight:400;margin-top:2px">'
            f'~${v / fx[currency]:,.0f}</span>')

def fmt_pct(v):
    if v is None: return "—"
    c = "positive" if v >= 0 else "negative"
    a = "▲" if v >= 0 else "▼"
    return f'<span class="{c}">{a} {abs(v):.2f}%</span>'

def fmt_ratio(v): return f"{v:.1f}x" if v else "—"

def _parse_period(s):
    """'2023-07-01' / '2023-07' / '2023-Q4' 를 (연, 월)로. 분기는 그 분기 중간 월로 근사."""
    if not s: return None
    m = re.match(r"(\d{4})-Q([1-4])", s)
    if m: return int(m.group(1)), int(m.group(2)) * 3 - 1   # Q4 -> 11월
    m = re.match(r"(\d{4})-(\d{2})", s)
    if m: return int(m.group(1)), int(m.group(2))
    m = re.match(r"(\d{4})", s)
    return (int(m.group(1)), 6) if m else None

def fmt_hold_period(entry, exit_):
    """보유 기간 근사. 진입일 형식이 일자·분기로 섞여 있어 정확 계산이 불가능하므로
    '약'을 붙여 근사치임을 명시한다(예: 2023-07-01 -> 2025-Q4 = 약 2년 4개월)."""
    a, b = _parse_period(entry), _parse_period(exit_)
    if not a or not b: return "—"
    months = (b[0] - a[0]) * 12 + (b[1] - a[1])
    if months < 0: return "—"
    y, mo = divmod(months, 12)
    kor = st.session_state.lang == "KOR"
    if y and mo:  return f"약 {y}년 {mo}개월" if kor else f"~{y}y {mo}m"
    if y:         return f"약 {y}년" if kor else f"~{y}y"
    return f"약 {mo}개월" if kor else f"~{mo}m"

def ts_to_str(ts):
    try: return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
    except Exception: return ""

def _quote_badge(is_live):
    """시세 행 값 — LIVE(초록)/CLOSED(회색) 배지 + Finnhub."""
    _css = ("background:rgba(118,185,0,.16);color:#9ee23a" if is_live
            else "background:#20242b;color:#8b949e")
    return (f"<span style='font-size:10px;font-weight:600;letter-spacing:0.3px;"
            f"padding:1px 6px;border-radius:3px;margin-right:7px;{_css}'>"
            f"{'LIVE' if is_live else 'CLOSED'}</span>Finnhub")

def _sidebar_data_html(quote_v, asof_date):
    """사이드바 '데이터' 섹션 = 출처+실시간 통합 블록. 폰트는 네이티브 위젯과 통일(Source Sans 상속,
    별도 font-family 지정 안 함). 헤더=보이는 '정렬 기준'과 동일(14px·#828a94·weight400). 행은
    13.6px(네이티브 값 '투자금액'과 동일; 값 칸 ~200px라 최장 'SEC EDGAR 13F · NVIDIA IR' 172px로
    한 줄 OK)+nowrap. 라벨 #828a94 / 값 #f0f1ef. 면책=섹션 마지막 줄, 그 아래 구분선으로 버튼과 분리.
    quote_v = 시세 행 값(HTML)."""
    _k = "flex:0 0 56px;font-size:13.6px;color:#828a94"
    _v = ("flex:1;font-size:13.6px;color:#f0f1ef;line-height:1.4;"
          "white-space:nowrap;overflow:hidden;text-overflow:ellipsis")
    def _row(k, v):
        return (f"<div style='display:flex;align-items:baseline;gap:8px;margin:8px 0'>"
                f"<div style='{_k}'>{k}</div><div style='{_v}'>{v}</div></div>")
    return (
        "<div>"
        "<div style='font-size:14px;font-weight:400;color:#828a94;margin:2px 0 10px'>"
        f"{t('sb_data_title')}</div>"
        + _row(t('sb_row_quote'), quote_v)
        + _row(t('sb_row_filing'), "SEC EDGAR 13F · NVIDIA IR")
        + _row(t('sb_row_asof'), f"{LAST_13F_FILED} ({LAST_13F_QUARTER})")
        + _row(t('sb_row_fund'), f"{t('sb_fund_snap_v')}{asof_date}")
        + f"<div style='font-size:13.6px;color:#c87f00;margin-top:10px'>{t('sb_disclaimer')}</div>"
        + "<hr style='border:0;border-top:0.5px solid #20242b;margin:13px 0 2px'>"
        + "</div>"
    )

# ── 사이드바 ──────────────────────────────────────────────────────────────────
with st.sidebar:
    # KOR/ENG 토글 — st.pills (Streamlit 1.36+)
    _lang_pick = st.pills(
        "language", ["KOR", "ENG"],
        default=st.session_state.lang,
        key="lang_pills",
        label_visibility="collapsed",
    )
    if _lang_pick and _lang_pick != st.session_state.lang:
        st.session_state.lang = _lang_pick
        st.rerun()

    st.markdown("## NVIDIA Portfolio Tracker")
    # 보기 필터와 정렬은 본문 칩 줄로 옮겼다(2026-10-27) — 요약 카드와 표를 같이 바꾸는 컨트롤이라
    # 바뀌는 대상 바로 위에 둔다. 사이드바엔 언어, 데이터, 도구만 남긴다.
    st.markdown("---")

    with st.expander(t("sb_tag_guide")):
        st.markdown(f"""
<style>
.tag-guide-row {{ margin: 10px 0; }}
.tag-guide-name {{ font-size: 0.72rem; font-weight: 600; letter-spacing: 0; margin-bottom: 3px; }}
.tag-guide-desc {{ font-size: 0.75rem; color: #9aa3b0 !important; line-height: 1.5; }}
</style>
<div class="tag-guide-row">
  <div class="tag-guide-name" style="color:#4a90d9">CORE</div>
  <div class="tag-guide-desc">{t("tag_core_desc")}</div>
</div>
<div class="tag-guide-row">
  <div class="tag-guide-name" style="color:#c87f00">NEW</div>
  <div class="tag-guide-desc">{t("tag_new_desc")}</div>
</div>
<div class="tag-guide-row">
  <div class="tag-guide-name" style="color:#76b900">SEED</div>
  <div class="tag-guide-desc">{t("tag_seed_desc")}</div>
</div>
<div class="tag-guide-row">
  <div class="tag-guide-name" style="color:#9370d8">PARTNER</div>
  <div class="tag-guide-desc">{t("tag_partner_desc")}</div>
</div>
<div class="tag-guide-row">
  <div class="tag-guide-name" style="color:#828a94">EXITED</div>
  <div class="tag-guide-desc">{t("tag_exited_desc")}</div>
</div>
""", unsafe_allow_html=True)

    st.markdown("---")
    _md_meta = load_market_data()
    _asof_date = f" · {_md_meta['generated_at'][5:10]}" if _md_meta and _md_meta.get("generated_at") else ""
    # '데이터' 섹션(출처+실시간 통합, 통일 타이포). 시세 행(LIVE/CLOSED 배지)은 실시간
    # 오버레이 후 채우므로 placeholder; 기본값은 폴백(Yahoo 전일 종가).
    _data_slot = st.empty()
    _data_slot.markdown(_sidebar_data_html(t("sb_quote_fallback"), _asof_date), unsafe_allow_html=True)
    if st.button(t("sb_refresh"), use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    # CSV 내보내기 placeholder — 데이터 로드 후 채움 (공유하기 섹션 위)
    _csv_slot = st.container()

    st.markdown(f"### {t('sb_share')}")
    _url = "https%3A%2F%2Fnvidiascreener.streamlit.app%2F"
    _text = "엔비디아가+직접+투자한+기업을+실시간으로+트래킹하는+포트폴리오+트래커"
    st.markdown(
        f'<div style="display:flex;gap:8px;margin-top:8px">'
        f'<a href="https://twitter.com/intent/tweet?url={_url}&text={_text}" target="_blank" '
        f'style="flex:1;display:flex;align-items:center;justify-content:center;gap:6px;'
        f'background:#0e0e0e;border:1px solid #2a2d33;border-radius: 6px;padding:8px;'
        f'color:#828a94;font-size:0.72rem;font-weight:600;letter-spacing:0;text-decoration:none;'
        f'transition:all 0.15s" onmouseover="this.style.borderColor=\'#f0f1ef\';this.style.color=\'#f0f1ef\'" '
        f'onmouseout="this.style.borderColor=\'#2a2d33\';this.style.color=\'#828a94\'">'
        f'𝕏 &nbsp;SHARE</a>'
        f'<a href="https://t.me/share/url?url={_url}&text={_text}" target="_blank" '
        f'style="flex:1;display:flex;align-items:center;justify-content:center;gap:6px;'
        f'background:#0e0e0e;border:1px solid #2a2d33;border-radius: 6px;padding:8px;'
        f'color:#828a94;font-size:0.72rem;font-weight:600;letter-spacing:0;text-decoration:none;'
        f'transition:all 0.15s" onmouseover="this.style.borderColor=\'#2aabee\';this.style.color=\'#2aabee\'" '
        f'onmouseout="this.style.borderColor=\'#2a2d33\';this.style.color=\'#828a94\'">'
        f'✈ &nbsp;TELEGRAM</a>'
        f'</div>',
        unsafe_allow_html=True)

def render_feedback_form():
    """피드백 폼 본문. 예전엔 사이드바에 인라인으로 있었는데, 모바일에서 사이드바가
    기본 접힘이라 햄버거→스크롤→폼까지 3단계였고 실제 제출이 0건이었다. FAB→모달
    한 곳에서만 부르도록 함수로 뺐다(같은 폼을 두 번 렌더하면 st.form 키가 충돌)."""
    with st.form("feedback_form", clear_on_submit=True):
        fb_category = st.selectbox(t("fb_type"), [
            t("fb_cat_data"), t("fb_cat_new"), t("fb_cat_feat"), t("fb_cat_bug"), t("fb_cat_etc"),
        ])
        fb_rating = st.select_slider(t("fb_rating"), ["⭐","⭐⭐","⭐⭐⭐","⭐⭐⭐⭐","⭐⭐⭐⭐⭐"],
                                     value="⭐⭐⭐⭐⭐")
        fb_text = st.text_area(t("fb_content"), placeholder=t("fb_content_ph"), height=80)
        fb_name = st.text_input(t("fb_name"), placeholder=t("fb_name_ph"))
        submitted = st.form_submit_button(t("fb_submit"), use_container_width=True)

        if submitted:
            if fb_text.strip():
                import json, os
                entry = {
                    "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "category": fb_category,
                    "rating": len(fb_rating),
                    "text": fb_text.strip(),
                    "name": fb_name.strip() or "익명",
                }
                # 1) 로컬 파일 저장 (best-effort — 어드민 뷰 호환용, Cloud 재부팅 시 휘발)
                try:
                    path = "feedback.json"
                    data = []
                    if os.path.exists(path):
                        with open(path, "r", encoding="utf-8") as f:
                            data = json.load(f)
                    data.append(entry)
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(data, f, ensure_ascii=False, indent=2)
                except Exception:
                    pass
                # 2) Telegram 전송 (durable — 유실 방지). 토큰 미설정 시 조용히 스킵.
                try:
                    import requests, html
                    _tg = st.secrets.get("telegram", {})
                    _tok, _chat = _tg.get("bot_token"), _tg.get("chat_id")
                    if _tok and _chat:
                        _stars = "⭐" * entry["rating"]
                        _msg = (
                            "📮 <b>트래커 피드백</b>\n\n"
                            f"<b>유형</b>: {html.escape(entry['category'])}\n"
                            f"<b>만족도</b>: {_stars}\n"
                            f"<b>작성자</b>: {html.escape(entry['name'])}\n"
                            f"<b>시각</b>: {entry['time']}\n\n"
                            f"{html.escape(entry['text'])}"
                        )
                        requests.post(
                            f"https://api.telegram.org/bot{_tok}/sendMessage",
                            data={"chat_id": _chat, "text": _msg, "parse_mode": "HTML"},
                            timeout=8,
                        )
                except Exception:
                    pass
                st.success(t("fb_ok"))
            else:
                st.warning(t("fb_empty"))


@st.dialog(t("sb_feedback"))
def feedback_dialog():
    render_feedback_form()


# 피드백 FAB — 우하단 고정. 사이드바 안에 있던 폼은 모바일에서 3단계(햄버거→스크롤→폼)
# 라 실제 제출이 0건이었다. key를 줘야 .st-key-* 래퍼가 생겨 CSS로 잡을 수 있다(key 없는
# 버튼은 래퍼가 안 생기는 걸 확인함). 44px는 터치 하한이자, 52px 대비 카드 겹침이
# 9/11 → 7/11로 줄어드는 크기(375px 실측).
if st.button("", key="feedback_fab", icon=":material/feedback:"):
    feedback_dialog()

# ── 보기 필터 상태 ─────────────────────────────────────────────────────────────
# 칩 위젯(view_chips)은 헤드라인 아래에서 그려지지만 값은 여기서 먼저 읽는다 — 칩을 누르면
# 재실행되며 새 값이 세션에 먼저 들어오므로 체크박스 때와 동작이 같다.
# 값은 언어와 무관한 고정 키 — 표시 문자열을 값으로 쓰면 언어 전환 때 선택이 풀린다.
VIEW_KEYS = ["current", "partner", "exited"]
VIEW_DEFAULT = ["current", "partner"]
SORT_KEYS = ["invest", "ytd", "cap", "daily", "date"]
# 선택값은 위젯 키가 아닌 별도 키(view_sel·sort_sel)에 둔다. 언어 토글이 사이드바 맨 위에서
# st.rerun()으로 실행을 끊으면 그 실행엔 칩 위젯이 없어 Streamlit이 위젯 상태를 지운다
# (실측: 언어를 바꾸자 '청산 완료' 선택이 풀리고 정렬 표시가 이전 언어로 남음).
st.session_state.setdefault("view_sel", list(VIEW_DEFAULT))
st.session_state.setdefault("sort_sel", "invest")
_view = st.session_state.view_sel
show_current = "current" in _view
show_partner = "partner" in _view
show_exited  = "exited" in _view

# ── 데이터 로드 ───────────────────────────────────────────────────────────────
# 두 범위 (2026-10-28): BASE = 요약 카드·Performance·News가 보는 고정 범위(보유 + 파트너십).
# all_display = Portfolio 표가 보는 칩 결과. 칩은 Portfolio 탭 안에만 있으므로, 칩이 안 보이는
# 화면까지 바꾸면 숨은 상태가 된다 — 그래서 나머지는 고정.
BASE = NEW_2026 + CURRENT_HOLDINGS + PARTNERSHIPS
all_display = []
if show_current: all_display += NEW_2026 + CURRENT_HOLDINGS
if show_partner: all_display += PARTNERSHIPS
if show_exited:  all_display += [
    {**e, "badge":"exited", "nvidia_thesis":e["note"],
     "invest_year":int(e["invest_date"][:4]) if len(e["invest_date"])>=4 else 0}
    for e in EXITED
]

# 시세는 두 범위의 합집합만 — 청산 종목은 칩을 켰을 때만 더 부른다(Finnhub 호출 수)
tickers = list(dict.fromkeys(c["ticker"] for c in BASE + all_display))
with st.spinner(t("loading")):
    # 1순위: 일일 스냅샷(JSON) — Yahoo rate-limit 회피. 없으면 live fetch 로 fallback.
    _snapshot = load_market_data()
    if _snapshot and _snapshot.get("quotes"):
        stock_data = {tk: _snapshot["quotes"].get(tk, {"error": "no data"}) for tk in tickers}
        fx = _snapshot["fx"]
        benchmarks = _snapshot.get("benchmarks", {})
    else:
        stock_data = fetch_stock_data(tickers)
        fx = fetch_fx()
        benchmarks = {}
    # Finnhub 실시간 시세 오버레이 (US 종목 가격·등락%·YTD) — 키 있을 때만, 실패 시 스냅샷 유지.
    _live_meta = overlay_live_quotes(stock_data, tickers)
    if _live_meta.get("live"):
        # 체결 경과 <5분이면 장중(LIVE), 아니면 장 마감(CLOSED) → 시세 행 배지로. 데이터 블록 재채움.
        _is_live = (time.time() - (_live_meta.get("ts") or 0)) < 300
        _data_slot.markdown(_sidebar_data_html(_quote_badge(_is_live), _asof_date), unsafe_allow_html=True)

# ── CSV 내보내기 (사이드바 placeholder 채우기 — 공유하기 섹션 위) ──────────────
_csv_rows = []
for c in all_display:
    sd = stock_data.get(c["ticker"], {})
    _csv_rows.append({
        "name": c["name"], "ticker": c["ticker"],
        "sector": sector_name(c["sector"]), "badge": c["badge"],
        "price": sd.get("price"), "currency": sd.get("currency", "USD"),
        "daily_pct": sd.get("change_pct"), "ytd_pct": sd.get("ytd_pct"),
        "market_cap": sd.get("market_cap"), "pe_ratio": sd.get("pe_ratio"),
        "invest_amt_m": c.get("invest_amt_m"), "fmv_m": c.get("fmv_m"), "invest_date": c.get("invest_date", ""),
    })
if _csv_rows:
    _csv = pd.DataFrame(_csv_rows).to_csv(index=False).encode("utf-8-sig")
    _csv_asof = (_snapshot.get("generated_at", "")[:10] if _snapshot else "") or date.today().isoformat()
    with _csv_slot:
        st.download_button(t("csv_export"), _csv,
                           file_name=f"nvidia_portfolio_{_csv_asof}.csv",
                           mime="text/csv", use_container_width=True)
        st.markdown("---")

# ── 헤더 ─────────────────────────────────────────────────────────────────────
if True:
    st.markdown("""
<link href="https://fonts.googleapis.com/css2?family=Press+Start+2P&display=swap" rel="stylesheet">
<style>
@keyframes nvlogo-spin {
  0%   { transform: perspective(400px) rotateY(0deg);   opacity:1; }
  40%  { transform: perspective(400px) rotateY(160deg); opacity:0.3; }
  50%  { transform: perspective(400px) rotateY(180deg); opacity:0.3; }
  90%  { transform: perspective(400px) rotateY(340deg); opacity:1; }
  100% { transform: perspective(400px) rotateY(360deg); opacity:1; }
}
@keyframes cursor-blink {
  0%, 100% { opacity: 1; }
  50%       { opacity: 0; }
}
@keyframes typewriter {
  from { width: 0; }
  to   { width: 100%; }
}
.nv-header {
  display: flex;
  align-items: center;
  gap: 14px;
  margin: 4px 0 18px;
}
.nv-logo-wrap {
  display: flex;
  align-items: center;
  animation: nvlogo-spin 3.2s ease-in-out infinite;
  transform-style: preserve-3d;
}
.nv-header {
  max-width: 100%;
}
.nv-logo {  /* 브랜드 워드마크 예외 — 굵기 규칙(최대 600) 적용 안 함, DESIGN.md 참고 */
  font-size: 1.3rem;
  font-weight: 900;
  font-family: 'Inter', system-ui, sans-serif;
  color: #76b900;
  text-shadow: 0 0 24px rgba(118,185,0,0.5), 0 0 8px rgba(118,185,0,0.3);
  user-select: none;
  line-height: 1;
  position: relative;
  top: -7px;
}
.nv-title-wrap {
  overflow: hidden;
  display: inline-block;
  max-width: 100%;
}
/* 데스크탑 고정 크기. 모바일은 아래 @media에서 vw 비례로 키움(한 줄 유지하며 화면 채움) */
.nv-title {
  font-family: 'Press Start 2P', monospace;
  font-size: 1.05rem;
  color: #76b900;
  letter-spacing: 1px;
  line-height: 1.3;
  text-shadow: 0 0 18px rgba(118,185,0,0.35);
  white-space: nowrap;
  display: inline;
}
/* 인트로 FOUC 방지 + 타이핑 캐럿: scramble 시작(nv-head) 전엔 타이틀을 레이아웃에서
   빼서(display:none) ① 완성 텍스트 번뜩임(FOUC) 차단 ② 폭 0이라 커서 _ 가 ◆ 바로
   옆에 옴(◆_). nv-head는 run() 시작·4초 failsafe에서 부여 → 타이핑 시작/재런 시 노출.
   재런(스크램블 가드로 run 미실행)에도 nv-head 영속이라 정적 타이틀 'NVIDIA Portfolio
   Tracker_' 정상 표시. */
body:not(.nv-head) #nv-title { display: none; }
.nv-cursor {
  font-family: 'Press Start 2P', monospace;
  font-size: 1.05rem;
  color: #76b900;
  animation: cursor-blink 1s step-end infinite;
  margin-left: 2px;
}
</style>
<div class="nv-header">
  <div class="nv-logo-wrap">
    <span class="nv-logo">&#9670;</span>
  </div>
  <div>
    <div class="nv-title-wrap">
      <span class="nv-title" id="nv-title">NVIDIA Portfolio Tracker</span><span class="nv-cursor">_</span>
    </div>
  </div>
</div>
""", unsafe_allow_html=True)

# ── 인트로 콘텐츠 게이트(A안) ─────────────────────────────────────────────────
#   헤더가 먼저 등장(scramble) → 헤더 아래 콘텐츠 전체를 opacity:0 + 살짝 아래(8px)로
#   숨겨 두었다가 scramble 정착 직후 fade-in(+떠오름)으로 드러냄 → Streamlit 초기
#   reflow(출렁임)를 페이드로 가림. transform/opacity만 써서 GPU 컴포지트(추가 reflow 0).
#   • 롤백: 아래 INTRO_GATE = False 한 줄이면 즉시 무력화(기존 동작 복귀).
#   • CSS는 헤더 직후 정적 <style>로 주입 → 콘텐츠보다 먼저 적용돼 "보였다 숨는" 플래시 차단.
#   • 드러내기/안전판은 아래 scramble 스크립트의 revealContent()(nv-ready 클래스 토글)가 담당.
#   • 셀렉터는 selenium 실측: 헤더(stElementContainer:has(.nv-header)) 이후 형제 div 30개
#     = 콘텐츠 전체와 정확히 일치. :has() 미지원 브라우저는 규칙이 무시돼 콘텐츠 그대로 노출.
INTRO_GATE = True
if INTRO_GATE:
    # FOUC(잔상) 방지 핵심:
    #  ① 첫 페인트부터 visibility:hidden 으로 메인 전체 숨김 — :has() 비의존, 콘텐츠보다 먼저
    #     존재하는 stMainBlockContainer에 걸어 "삽입 프레임 지각" 없이 즉시 적용(reflow 0).
    #     (이전 opacity+:has 방식은 새 요소가 한 프레임 opacity:1로 그려진 뒤 규칙이 먹어,
    #      숨김에 걸린 transition이 그 1→0을 0.5s 페이드아웃 잔상으로 노출시켰음 — selenium 곡선 확인)
    #  ② 헤더(로고+scramble)만 visibility:visible 로 예외 노출.
    #  ③ transition 은 reveal(nv-ready) 방향에만 → 숨김은 즉시(스냅), 등장만 부드럽게 fade-in.
    st.markdown("""
<style id="nv-intro-gate">
/* ① 부팅 전: 메인 전체 숨김 (즉시·reflow 없음) */
body:not(.nv-ready) [data-testid="stMainBlockContainer"] {
  visibility: hidden;
}
/* ② 헤더만 예외 노출 (로고 + scramble 타이틀) */
body:not(.nv-ready) [data-testid="stMainBlockContainer"] [data-testid="stElementContainer"]:has(.nv-header) {
  visibility: visible;
}
/* ③ 콘텐츠(헤더 이후 형제) 숨김 상태값 — transition 없음(스냅), reveal 대비 opacity/translateY */
body:not(.nv-ready) [data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(.nv-header) ~ div {
  opacity: 0;
  transform: translateY(8px);
}
/* ④ reveal: 메인 visible 복귀 + 콘텐츠만 부드럽게 fade-in (transition은 여기서만).
   transform은 translateY(0)이 아니라 none 으로 끝냄 — translateY(0)도 transform이라
   stacking context/containing block을 영구 생성해 카드 툴팁(z-index)이 뒤 형제 블록에
   가려지는 버그가 났음. none 으로 끝내면 8px→0 lift는 애니메이트되고 잔여 컨텍스트는 없음. */
body.nv-ready [data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(.nv-header) ~ div {
  transition: opacity 0.5s ease, transform 0.5s ease;
  opacity: 1;
  transform: none;
}
@media (prefers-reduced-motion: reduce) {
  body:not(.nv-ready) [data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(.nv-header) ~ div,
  body.nv-ready [data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(.nv-header) ~ div {
    transform: none;
  }
}
</style>
""", unsafe_allow_html=True)

# 헤더 타이틀 인트로 효과 — 타이핑+순차 언스크램블 (왼쪽→오른쪽, 약 1.3초).
# 커서 _ 가 타이핑 캐럿처럼 프런티어를 따라가며 한 글자씩 찍히고, 각 글자는 찍힌 직후 잠깐
# 코드기호로 스크램블됐다가 정착. 부팅엔 ◆_ (커서만 깜빡) → 타이핑 → 완성 'Tracker_'.
# st.markdown은 <script> 미실행 + components.html(srcdoc)은 null-origin이라
# window.parent(앱 iframe, same-origin)의 #nv-title에 직접 주입 (GA4와 동일 패턴).
# __nvScrambled 가드 → Streamlit 재렌더 시 재실행 안 함(세션 1회만).
# 로딩 출렁임에 안 섞이도록: 로딩 중엔 타이틀 숨김 → 페이지 완료+폰트+텀 후 등장.
# 인트로 게이트(위 nv-intro-gate <style>) 연동: scramble 정착 직후 revealContent()로
# body에 nv-ready 부여 → 콘텐츠 fade-in. scramble 실패 대비 4초 failsafe 동시 가동.
components.html("""
<script>
(function() {
  var p = window.parent;

  // 인트로 콘텐츠 게이트 드러내기: body.nv-ready 부여 → CSS가 콘텐츠 fade-in (세션 1회)
  function revealContent() {
    if (!p || p.__nvRevealed) return;
    p.__nvRevealed = true;
    p.document.body.classList.add('nv-head');   // 타이틀 노출(스크램블 실패해도 텍스트는 보이게)
    p.document.body.classList.add('nv-ready');
  }
  if (p) p.setTimeout(revealContent, 4000);  // failsafe: scramble 실패해도 4초 뒤 무조건 노출

  if (!p || p.__nvScrambled) return;
  var TEXT = 'NVIDIA Portfolio Tracker';
  var GLYPHS = '<>/{}[]()=+*#%&|;:!?';  // 코드 기호 글리치 (Press Start 2P 지원 글리프)
  var INTRO_DELAY = 800;  // 페이지 로딩 완료 후 텀 (사람이 화면 인지할 시간)
  function rand() { return GLYPHS[Math.floor(Math.random() * GLYPHS.length)]; }
  var tries = 0;
  function waitEl() {
    var el = p.document.getElementById('nv-title');
    if (!el) { if (tries++ < 40) p.setTimeout(waitEl, 50); return; }  // DOM 미생성 시 재시도
    if (p.__nvScrambled) return;
    p.__nvScrambled = true;
    el.style.opacity = '0';  // 로딩 중 숨김(폭/레이아웃은 유지) → 출렁임에 안 끼어듦
    whenReady(function(){ p.setTimeout(function(){ run(el); }, INTRO_DELAY); });
  }
  // 페이지 load 완료 + 폰트 로드 완료를 모두 기다림
  function whenReady(cb) {
    var d = p.document;
    var fontsReady = (d.fonts && d.fonts.ready) ? d.fonts.ready : Promise.resolve();
    function afterLoad() { fontsReady.then(cb); }
    if (d.readyState === 'complete') afterLoad();
    else p.addEventListener('load', afterLoad, { once: true });
  }
  function run(el) {
    p.document.body.classList.add('nv-head');  // 타이틀 노출 게이트 해제(재런에도 영속) → 타이핑 시작
    el.style.opacity = '1';  // 깨끗한 화면에서 등장
    // 타이핑 중엔 glow(text-shadow blur) 끔 → 모바일 GPU의 매 프레임 재페인트 부담 제거.
    // 정착 후 transition으로 부드럽게 켬.
    el.style.transition = 'text-shadow 0.35s ease';
    el.style.textShadow = 'none';
    var chars = TEXT.split('');
    el.textContent = '';
    // 타이핑+순차 언스크램블: 안 찍힌 글자는 폭 0 → 커서(.nv-cursor)가 타이핑 프런티어를 따라옴.
    // 찍힌 글자는 width:1em 고정(폰트크기 상대) → 글자 교체 시 폭 변동 reflow 차단(모바일 축소도 추종).
    var spans = chars.map(function() {
      var s = p.document.createElement('span');
      s.style.display = 'inline-block';
      s.style.width = '0';
      s.style.overflow = 'hidden';
      s.style.textAlign = 'center';
      el.appendChild(s);
      return s;
    });
    var isMobile = (p.innerWidth <= 640);
    var TYPE_MS = 45;               // 글자당 타이핑 간격 (B안 — 총 ~1.3초)
    var SCRAMBLE_MS = TYPE_MS * 3;  // 찍힌 직후 스크램블 지속(~135ms, 동시에 ~3글자가 풀림)
    var settled = new Array(chars.length).fill(false);  // 정착 글자 재기록 방지
    var start = p.performance.now();
    // 랜덤 교체 throttle → 모바일은 늘려 교체(=페인트) 횟수 ↓ (동시 스크램블 글자 적어 부담은 작음)
    var lastSwap = 0, SWAP_MS = isMobile ? 90 : 40;
    function tick(now) {
      var t = now - start, done = true;
      var swap = (now - lastSwap) >= SWAP_MS;
      for (var i = 0; i < chars.length; i++) {
        if (settled[i]) continue;
        var rt = i * TYPE_MS;                       // 이 글자가 '찍히는' 시각
        if (t < rt) { done = false; continue; }     // 아직 안 찍힘 → 폭 0 유지(커서 왼쪽)
        spans[i].style.width = '1em';               // 찍힘 → 폭 확보(커서 오른쪽으로 이동)
        if (chars[i] === ' ') { spans[i].textContent = '\\u00A0'; settled[i] = true; continue; }
        if (t < rt + SCRAMBLE_MS) { if (swap) spans[i].textContent = rand(); done = false; }  // 찍힌 직후 스크램블
        else { spans[i].textContent = chars[i]; settled[i] = true; }  // 정착
      }
      if (swap) lastSwap = now;
      if (!done) { p.requestAnimationFrame(tick); }
      else {
        el.style.textShadow = '';  // 정착 완료 → CSS glow 복원(transition으로 페이드인)
        p.setTimeout(revealContent, 250);  // 헤더 완성 직후 콘텐츠 fade-in(+떠오름)
      }
    }
    p.requestAnimationFrame(tick);
  }
  waitEl();
})();
</script>
""", height=0)

# ── 헤더 방문자 배지 ──────────────────────────────────────────────────────────
# 상단 헤더 바(stToolbar, Share 왼쪽)에 '● 접속 N명 · 누적 X' 주입(A안).
# 접속=활성 세션 실측(VIS_MIN_ONLINE 미만 숨김 — 썰렁 방지), 누적=GA4 실제값(미설정 시 생략).
# 둘 다 없으면 배지 자체를 안 그림. 모바일(≤640px)은 라벨 뺀 축약형(275 · 27.5K).
# st.markdown은 <script> 미실행 → components.html로 window.parent에 주입(GA4와 동일 패턴).
# 매 재런마다 실행되는 idempotent 갱신(있으면 innerHTML만 교체). 롤백: VISITOR_BADGE=False.
VISITOR_BADGE = True
if VISITOR_BADGE:
    import os as _os, json as _json
    VIS_MIN_ONLINE = int(_os.environ.get("NV_VIS_MIN", "5"))  # 이 수 이상 동시접속일 때만 '접속 N명' 표시. env는 로컬 검증 훅
    _vis_on, _vis_tot = _active_sessions(), fetch_ga_total_users()
    _vf, _vm = [], []  # full(데스크톱) / mini(모바일 축약)
    if _vis_on >= VIS_MIN_ONLINE:
        _vf.append(t("vis_online").format(n=f"{_vis_on:,}"))
        _vm.append(f"{_vis_on:,}")
    if _vis_tot:
        _vf.append(t("vis_total").format(x=_fmt_count(_vis_tot)))
        _vm.append(_fmt_count(_vis_tot))
    if _vf:
        components.html("""
<script>
(function(){
  var p = window.parent; if (!p) return;
  var d = p.document;
  // 최신 값을 parent 전역에 보관 — 재런마다 이 스크립트가 갱신하고,
  // 관찰자(아래)가 재삽입할 때도 항상 최신 숫자를 쓰게 함.
  p.__nvVisHTML = '<span class="nv-vis-dot"></span>' + HTML_FULL + HTML_MINI;
  var tries = 0;
  function findAnchor() {
    // 우측 액션 버튼(Share/⋮) 앞에 삽입. 툴바 자체는 헤더 전폭이라 firstChild는 좌측 끝에
    // 붙고(계측), 모바일은 첫 button이 좌측 사이드바 화살표라 '우측 절반의 첫 버튼'을 앵커로.
    var tb = d.querySelector('[data-testid="stToolbar"]');
    if (!tb) return null;
    var btns = tb.querySelectorAll('button');
    for (var i = 0; i < btns.length; i++) {
      if (btns[i].getBoundingClientRect().left > p.innerWidth * 0.5) return btns[i];
    }
    return btns.length ? btns[btns.length - 1] : null;
  }
  function place() {
    var anchor = findAnchor();
    if (!anchor) return false;
    var host = anchor.parentElement;
    if (!d.getElementById('nv-vis-style')) {
      var s = d.createElement('style'); s.id = 'nv-vis-style';
      s.textContent =
        '@keyframes nvVisPulse{0%,100%{opacity:1}50%{opacity:.25}}' +
        '#nv-vis{display:inline-flex;align-items:center;gap:6px;margin-right:12px;' +
          'font-size:12px;white-space:nowrap;pointer-events:none}' +
        '#nv-vis .nv-vis-dot{width:7px;height:7px;border-radius:50%;background:#76b900;' +
          'animation:nvVisPulse 1.6s ease-in-out infinite;flex:0 0 auto}' +
        '#nv-vis .nv-vis-on{color:#9ee23a}' +
        '#nv-vis .nv-vis-tot{color:#8b949e}' +
        '#nv-vis .nv-vis-mini{display:none}' +
        '@media (max-width:640px){#nv-vis .nv-vis-full{display:none}' +
          '#nv-vis .nv-vis-mini{display:inline-flex;align-items:center;gap:6px}}';
      d.head.appendChild(s);
    }
    var el = d.getElementById('nv-vis');
    if (!el) {
      el = d.createElement('span'); el.id = 'nv-vis';
      host.insertBefore(el, anchor);
    }
    el.innerHTML = p.__nvVisHTML;
    return true;
  }
  function inject() {
    if (!place() && tries++ < 40) p.setTimeout(inject, 250);  // 콜드스타트: 툴바 늦게 마운트
  }
  inject();
  // 로딩 중 React가 툴바 서브트리를 비결정적으로 재렌더하며 주입 노드를 날림(계측으로 확인)
  // → 헤더를 관찰해 사라지면 즉시 재삽입. 관찰자는 세션당 1개(가드).
  if (!p.__nvVisMO) {
    var hdr = d.querySelector('header') || d.body;
    p.__nvVisMO = new p.MutationObserver(function(){
      if (!d.getElementById('nv-vis')) place();
    });
    p.__nvVisMO.observe(hdr, { childList: true, subtree: true });
  }
})();
</script>
""".replace("HTML_FULL", _json.dumps(
        '<span class="nv-vis-full">'
        + '<span style="color:#828a94"> · </span>'.join(
            f'<span class="{"nv-vis-on" if i == 0 and _vis_on >= VIS_MIN_ONLINE else "nv-vis-tot"}">{v}</span>'
            for i, v in enumerate(_vf))
        + '</span>')
).replace("HTML_MINI", _json.dumps(
        '<span class="nv-vis-mini">'
        + '<span style="color:#828a94"> · </span>'.join(
            f'<span class="{"nv-vis-on" if i == 0 and _vis_on >= VIS_MIN_ONLINE else "nv-vis-tot"}">{v}</span>'
            for i, v in enumerate(_vm))
        + '</span>')
), height=0)

# 모바일/데스크톱 분기(서버측 user-agent → 깜빡임 없음). 범례 위치, 올해 투자 카드 모양 등에 사용.
try:
    _ua = st.context.headers.get("User-Agent", "")
except Exception:
    _ua = ""
is_mobile = any(k in _ua for k in ["Mobile", "Android", "iPhone", "iPad"])

# ── 첫 화면 헤드라인 + 올해 투자 카드 (HERO_V2) ─────────────────────────────────
# 첫 화면이 "어느 대시보드에나 있는 틀"로 보이던 문제(2026-10-27 리뷰) — 올해 무엇에 걸었나를
# 한 문장과 그림으로 먼저 보여 준다. 숫자는 전부 실행 시점 집계(하드코딩 금지).
#   • 약정액(invest_amt_m)만 쓴다. 13F 평가액(fmv_m)과 섞지 않는다(원금 비공개 건은 각주로).
#   • 분야는 SECTOR_GROUP·CAT_COLORS 그대로(SSOT) — Sectors 탭과 같은 분야는 같은 색.
#   • 사이드바 필터와 무관하게 보유 종목 전체(NEW_2026 + CURRENT_HOLDINGS) 기준.
#   • 롤백: HERO_V2 = False 한 줄이면 이전 화면.
HERO_V2 = True

_NAME_SUFFIX = re.compile(r"\s+(Holdings|Corp\.?|Corporation|Technology|Technologies|Inc\.?|Ltd\.?|Group|Therapeutics)$")


def _short_name(name):
    return _NAME_SUFFIX.sub("", name)


def _fmt_amt(m):
    return f"${m/1000:.1f}B" if m >= 1000 else f"${m:.0f}M"


def _year_invest(today=None):
    """올해(없으면 작년) 공개 약정 집계. 반환: dict 또는 None."""
    today = today or date.today()
    held = NEW_2026 + CURRENT_HOLDINGS
    for year in (today.year, today.year - 1):
        items, hidden = [], []
        for c in held:
            d = c.get("invest_date", "")
            if not d.startswith(str(year)):
                continue
            try:
                dt = datetime.strptime(d, "%Y-%m-%d").date()
            except ValueError:
                continue
            if c.get("invest_amt_m"):
                items.append((dt, c))
            else:
                hidden.append(c)
        if items:
            break
    else:
        return None
    total = sum(c["invest_amt_m"] for _, c in items)
    cats = {}
    for _, c in items:
        g = SECTOR_GROUP.get(c["sector"], c["sector"])
        cats.setdefault(g, []).append(c)
    cats = sorted(cats.items(), key=lambda kv: -sum(c["invest_amt_m"] for c in kv[1]))
    # 같은 날 들어간 투자는 점 하나로 — 이름표가 정확히 겹친다
    by_day = {}
    for dt, c in sorted(items, key=lambda x: x[0]):
        by_day.setdefault(dt, []).append(c)
    events = [(dt, cs) for dt, cs in by_day.items()]
    # 축 끝 = 작년이면 12-31, 올해면 이번 달 말일
    nxt = date(year + (today.month == 12), today.month % 12 + 1, 1)
    end = date(year, 12, 31) if year < today.year else nxt - timedelta(days=1)
    end = max(end, max(dt for dt, _ in events))
    return {"year": year, "total": total, "n": len(items), "cats": cats, "events": events,
            "hidden": hidden, "start": date(year, 1, 1), "end": end}


def _hero_html(yi):
    top_cat, top_cs = yi["cats"][0]
    top_cs = sorted(top_cs, key=lambda c: -c["invest_amt_m"])
    names = ", ".join(_short_name(c["name"]) for c in top_cs)
    title = t("yi_title").format(year=yi["year"], total=f'<span class="yi-amt">{_fmt_amt(yi["total"])}</span>')
    top_amt = sum(c["invest_amt_m"] for c in top_cs)
    deck = t("yi_deck").format(n=yi["n"], amt=_fmt_amt(top_amt), pct=f"{top_amt / yi['total'] * 100:.0f}%",
                               cat=cat_name(top_cat), names=names, k=len(top_cs))
    return (f'<div class="yi-hero"><div class="yi-kicker">{t("yi_kicker")}</div>'
            # h1/h2 태그는 전역 h1 규칙(1.7rem !important)과 Streamlit 앵커 링크가 붙어서 div + role로
            f'<div class="yi-hero-title" role="heading" aria-level="1">{title}</div><p class="yi-deck">{deck}</p></div>')


def _timeline_desktop(yi):
    span = (yi["end"] - yi["start"]).days or 1
    pos = lambda dt: (dt - yi["start"]).days / span * 100
    # 이름표 겹침: 위·아래를 번갈아 쓰고, 같은 쪽에서 앞 이름표와 겹치면 한 줄 올린다.
    # 폭은 1000px 기준 추정(13px 이름 한 글자 약 7px) — 좁은 데스크톱에선 살짝 붙을 수 있음.
    last = {"up": [-99, -99], "down": [-99, -99]}
    ups, downs, dots = [], [], []
    for i, (dt, cs) in enumerate(yi["events"]):
        side = "up" if i % 2 == 0 else "down"
        x = pos(dt)
        name = ", ".join(_short_name(c["name"]) for c in cs)
        amts = {c["invest_amt_m"] for c in cs}
        amt = (t("yi_each").format(amt=_fmt_amt(cs[0]["invest_amt_m"])) if len(cs) > 1 and len(amts) == 1
               else _fmt_amt(sum(c["invest_amt_m"] for c in cs)))
        half = (max(len(name), len(amt) + 6) * 7 + 8) / 2 / 10   # % 단위
        lane = 0 if x - half > last[side][0] else 1 if x - half > last[side][1] else 0
        last[side][lane] = x + half
        mode = "s" if x < half else "e" if x > 100 - half else "c"
        h = (56 if lane == 0 else 108) if side == "up" else (48 if lane == 0 else 96)
        lab = f'<div class="yi-lab"><b>{name}</b><span>{amt} <i>{dt:%m-%d}</i></span></div>'
        stem = f'<div class="yi-stem" style="margin-{"top" if side == "up" else "bottom"}:4px"></div>'
        body = lab + stem if side == "up" else stem + lab
        (ups if side == "up" else downs).append(
            f'<div class="yi-ev {side} {mode}" style="left:{x:.1f}%;height:{h}px">{body}</div>')
        fill = CAT_COLORS.get(SECTOR_GROUP.get(cs[0]["sector"], cs[0]["sector"]), "#828a94")
        b = sum(c["invest_amt_m"] for c in cs) / 1000
        dots.append((b, f'<div class="yi-dot" style="left:{x:.1f}%;width:{round(8+b*4)}px;'
                        f'height:{round(8+b*4)}px;background:{fill}"></div>'))
    dots = "".join(d for _, d in sorted(dots, key=lambda x: -x[0]))   # 큰 점부터 깔고 작은 점을 위에
    months, ticks = [], []
    m = date(yi["start"].year, 1, 1)
    while m <= yi["end"]:
        x = pos(m)
        label = f"{m.month}월" if st.session_state.lang == "KOR" else m.strftime("%b")
        months.append(f'<div class="yi-month" style="left:{x:.1f}%">{label}</div>')
        ticks.append(f'<div class="yi-tick" style="left:{x:.1f}%"></div>')
        m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
    up_h = 168 if ups else 8
    down_h = 144 if any("height:96px" in d for d in downs) else 92 if downs else 8
    return (f'<div class="yi-zone" style="height:{up_h}px">{"".join(ups)}</div>'
            f'<div class="yi-axis">{"".join(ticks)}{dots}</div>'
            f'<div class="yi-zone" style="height:{down_h}px">{"".join(downs)}</div>'
            f'<div class="yi-zone" style="height:16px">{"".join(months)}</div>')


def _timeline_mobile(yi):
    rows = []
    for dt, cs in yi["events"]:
        for c in cs:
            fill = CAT_COLORS.get(SECTOR_GROUP.get(c["sector"], c["sector"]), "#828a94")
            rows.append(f'<div class="yi-li"><span class="yi-d">{dt:%m-%d}</span>'
                        f'<span class="yi-sw" style="background:{fill}"></span>'
                        f'<span class="yi-n">{_short_name(c["name"])}</span>'
                        f'<span class="yi-num">{_fmt_amt(c["invest_amt_m"])}</span></div>')
    return f'<div class="yi-list">{"".join(rows)}</div>'


def _year_card_html(yi):
    bar, rows = [], []
    for g, cs in yi["cats"]:
        amt = sum(c["invest_amt_m"] for c in cs)
        share = amt / yi["total"] * 100
        fill = CAT_COLORS.get(g, "#828a94")
        pct = f"{share:.0f}%" if share >= 1 else f"{share:.1f}%"
        bar.append(f'<div style="width:{share:.2f}%;background:{fill}"></div>')
        members = ", ".join(_short_name(c["name"]) for c in sorted(cs, key=lambda c: -c["invest_amt_m"]))
        rows.append(f'<div class="yi-row"><span class="yi-sw" style="background:{fill}"></span>'
                    f'<span class="yi-cat">{cat_name(g)}</span><span class="yi-num">{_fmt_amt(amt)}</span>'
                    f'<span class="yi-pct">{pct}</span><span class="yi-mem">{members}</span></div>')
    tl = _timeline_mobile(yi) if is_mobile else _timeline_desktop(yi)
    # 13F 평가액이 큰 순(SpaceX 먼저) — 금액은 섞지 않고 순서에만 쓴다
    hidden = sorted(yi["hidden"], key=lambda c: -(c.get("fmv_m") or 0))
    note = (f'<div class="yi-note">{t("yi_note").format(names=", ".join(_short_name(c["name"]) for c in hidden), k=len(hidden))}</div>'
            if hidden else "")
    return (f'<div class="yi-card">'
            f'<div class="yi-head"><div class="yi-h" role="heading" aria-level="2">{t("yi_by_cat")}</div>'
            f'<span class="yi-sub">{t("yi_by_cat_sub").format(year=yi["year"], n=yi["n"])}</span></div>'
            f'<div class="yi-bar">{"".join(bar)}</div><div>{"".join(rows)}</div>'
            f'<div class="yi-tl"><div class="yi-head"><div class="yi-h" role="heading" aria-level="2">{t("yi_timeline")}</div>'
            f'<span class="yi-sub">{t("yi_timeline_sub_m" if is_mobile else "yi_timeline_sub")}</span></div>{tl}{note}</div>'
            f'</div>')


_yi = _year_invest() if HERO_V2 else None
if _yi:
    st.markdown(_hero_html(_yi), unsafe_allow_html=True)

# ── 보기 칩 + 정렬 (사이드바에서 옮김, 2026-10-27 → Portfolio 탭 안으로 2026-10-28) ────────
# 둘 다 Portfolio 표만 바꾸므로 그 표 바로 위에서 그린다(_view_bar, 아래 Portfolio 분기).
# 요약 카드 위에 뒀을 땐 칩이 보이지 않는 탭(Performance·News)까지 바꿔 숨은 상태가 됐다.
_view_counts = {"current": len(NEW_2026) + len(CURRENT_HOLDINGS),
                "partner": len(PARTNERSHIPS), "exited": len(EXITED)}
_view_names = {"current": t("chip_current"), "partner": t("sb_partner"), "exited": t("sb_exited")}
def _keep_view(k):
    st.session_state.view_sel = list(st.session_state[k] or [])


def _keep_sort(k):
    st.session_state.sort_sel = st.session_state[k]


# 위젯 키에 언어를 붙인다 — 같은 키로 표시 문자열만 바뀌면 화면이 이전 언어 표시와 이전 선택을
# 그대로 들고 있었다(실측). 언어마다 새 위젯을 만들고 값은 view_sel·sort_sel에서 이어받는다.
def _view_bar():
    # 탭을 바꾸면 이 위젯은 안 그려져 Streamlit이 상태를 지운다 — 값은 view_sel·sort_sel에서 이어받음
    _lk = st.session_state.lang
    with st.container(key="view_bar"):
        _vc1, _vc2 = st.columns([5, 2])
        with _vc1:
            st.pills(t("chip_view"), VIEW_KEYS, selection_mode="multi", default=st.session_state.view_sel,
                     format_func=lambda k: f"{_view_names[k]}  {_view_counts[k]}",
                     key=f"view_chips_{_lk}", label_visibility="collapsed",
                     on_change=_keep_view, args=(f"view_chips_{_lk}",))
        with _vc2:
            st.selectbox(t("sb_sort"), SORT_KEYS, index=SORT_KEYS.index(st.session_state.sort_sel),
                         key=f"sort_by_{_lk}", label_visibility="collapsed",
                         on_change=_keep_sort, args=(f"sort_by_{_lk}",),
                         format_func=lambda k: t("sb_sort_" + k))


# 표 정렬 코드는 번역된 라벨과 비교한다 — 그 계약을 유지
sort_by = t("sb_sort_" + st.session_state.sort_sel)

# ── 요약 지표 ─────────────────────────────────────────────────────────────────
# 파트너십(지분 없음)은 수익률 집계에서 제외 — NVIDIA 실제 보유분 성과만 반영
ytd_vals = [stock_data[c["ticker"]].get("ytd_pct")
            for c in BASE
            if c["badge"] != "partner"
            and stock_data.get(c["ticker"],{}).get("ytd_pct") is not None]
avg_ytd = sum(ytd_vals)/len(ytd_vals) if ytd_vals else None
total_invest = sum(c["invest_amt_m"] for c in BASE if c.get("invest_amt_m"))

avg_ytd_str   = f"{avg_ytd:+.1f}%" if avg_ytd else "—"
invest_str    = f"${total_invest/1000:.1f}B+"

# 카드 부제 — 네 카드가 모두 같은 높이를 유지하도록 항상 채운다(빈 값이면 &nbsp;).
# Streamlit 래퍼 중첩 때문에 height:100%로는 정렬이 안 잡혀서, 슬롯 자체를 상시 렌더링한다.
_kor = st.session_state.lang == "KOR"
_held = [c for c in BASE if c["badge"] not in ("partner", "exited")]
_disc = sum(1 for c in _held if c.get("invest_amt_m"))
holdings_sub = (f"파트너십 {len(PARTNERSHIPS)} · 청산 {len(EXITED)}" if _kor
                else f"{len(PARTNERSHIPS)} partners · {len(EXITED)} exited")
invest_sub   = (f"{len(_held)}종 중 {_disc}종 공시" if _kor
                else f"{_disc} of {len(_held)} disclosed")   # '+' 가 왜 붙는지 설명
if ytd_vals:
    avg_ytd_sub = (f"최고 {max(ytd_vals):+.0f}% · 최저 {min(ytd_vals):+.0f}%" if _kor
                   else f"best {max(ytd_vals):+.0f}% · worst {min(ytd_vals):+.0f}%")
else:
    avg_ytd_sub = ""

# 52주 고가 대비 — 보유분 낙폭 (파트너·청산 제외, gap = 고가 대비 하락폭 %)
# 이전엔 "5% 이내 N개"를 셌는데 실측 갭이 -16.6~-52.9%라 항상 0/13으로 고정돼
# 지표가 상수였다(임계값을 15%로 올려도 0, 20%까지 올려야 2). 평균 낙폭으로 바꾸면
# 매일 변하는 실수치가 되고, 옆 카드 '평균 YTD'와 수익률↔낙폭으로 짝을 이룬다.
_near_high = []
for c in BASE:
    if c["badge"] in ("partner", "exited"):
        continue
    _sd = stock_data.get(c["ticker"], {})
    _price, _hi = _sd.get("price"), _sd.get("week52_high")
    if _price and _hi and _hi > 0:
        _near_high.append((c, (_hi - _price) / _hi * 100))
_near_high.sort(key=lambda x: x[1])  # 고가에 가까운 순
if _near_high:
    _gaps = [g for _, g in _near_high]
    _avg_gap = sum(_gaps) / len(_gaps)
    _med_gap = sorted(_gaps)[len(_gaps) // 2]
    near_high_str = f"-{_avg_gap:.1f}%"
    near_high_sub = (f"중앙값 -{_med_gap:.1f}% · 최소 -{_gaps[0]:.1f}%"
                     if st.session_state.lang == "KOR"
                     else f"median -{_med_gap:.1f}% · best -{_gaps[0]:.1f}%")
else:
    near_high_str, near_high_sub = "—", ""

m1,m2,m3,m4 = st.columns(4)

# 13F 호버 툴팁용 CSS
st.markdown("""
<style>
/* 컬럼은 stretch로 이미 같은 높이인데 박스가 안 채워서, 부제가 붙은 카드만 26px 높았다
   (91 vs 117px 실측). height:100%로 행 안에서 항상 같은 높이를 유지시킨다. */
.metric-box { position: relative; height: 100%; }
.metric-tooltip {
  display: none;
  position: absolute;
  top: calc(100% + 8px);
  left: 0;
  z-index: 999;
  background: #14161a;
  border: 1px solid #2a2d33;
  border-top: 2px solid #76b900;
  border-radius: 6px;
  padding: 12px 16px;
  min-width: 200px;
  max-width: calc(100vw - 24px);  /* 모바일 viewport 초과 방지 안전판 */
  box-sizing: border-box;
  box-shadow: 0 8px 24px rgba(0,0,0,0.6);
}
.metric-box.active .metric-tooltip { display: block; }  /* 모바일·공통: 탭 토글 */
@media (hover: hover) {  /* 데스크톱(마우스)만 hover — 모바일 iOS sticky hover 방지 */
  .metric-box:hover .metric-tooltip { display: block; }
}
.tooltip-title {
  color: #8b949e;
  font-size: 0.65rem;
  font-weight: 600;
  letter-spacing: 0.8px;
  text-transform: uppercase;
  margin-bottom: 10px;
}
.tooltip-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 4px 0;
  border-bottom: 1px solid #1a1a1a;
}
.tooltip-row:last-child { border-bottom: none; }
.tooltip-ticker { color: #76b900; font-size: 0.8rem; font-weight: 600; letter-spacing: 0.3px; }
.tooltip-name   { color: #9aa3b0; font-size: 0.75rem; }
</style>
""", unsafe_allow_html=True)

# 모바일: metric 카드 탭 토글 — 같은 카드 다시 탭하면 툴팁 닫힘. 다른 카드/바깥 탭하면 닫힘.
# 이벤트 위임(parent document)이라 Streamlit 재렌더에도 한 번만 바인딩.
components.html("""
<script>
(function(){
  var p = window.parent;
  if (p.__metricTapBound) return;
  p.__metricTapBound = true;
  p.document.addEventListener('click', function(e){
    var box = e.target.closest('.metric-box');
    p.document.querySelectorAll('.metric-box.active').forEach(function(b){
      if (b !== box) b.classList.remove('active');
    });
    if (box) box.classList.toggle('active');
  });
})();
</script>
""", height=0)

# 피드백 FAB 스크롤 연동 — 아래로 스크롤(읽는 중)엔 숨기고, 멈추거나 위로 올리면 복귀.
# 스크롤 컨테이너는 window가 아니라 [data-testid="stMain"](실측: window scroll 이벤트 0건).
# stMain 요소는 Streamlit 재실행에도 교체되지 않는 걸 확인해서 1회 바인딩으로 충분하다.
# 실패해도 body에 클래스가 안 붙을 뿐이라 FAB은 CSS 기본값대로 계속 보인다.
components.html("""
<script>
(function(){
  var p = window.parent;
  if (!p || p.__fabScrollBound) return;

  var THRESHOLD = 12;    // 손떨림 수준의 미세 스크롤로 깜빡이지 않게
  var IDLE_MS  = 260;    // 멈춘 뒤 다시 나타나기까지

  function bind() {
    var main = p.document.querySelector('[data-testid="stMain"]');
    if (!main) { p.setTimeout(bind, 200); return; }   // DOM 미생성 시 재시도
    if (p.__fabScrollBound) return;
    p.__fabScrollBound = true;

    var last = main.scrollTop, idleTimer = null;
    main.addEventListener('scroll', function(){
      var cur = main.scrollTop;
      var d = cur - last;
      if (Math.abs(d) < THRESHOLD) return;
      last = cur;
      // 아래로 내릴 때만 숨긴다. 위로 올리는 건 "다 읽었다"는 신호로 보고 즉시 복귀.
      if (d > 0 && cur > 120) p.document.body.classList.add('nv-fab-hide');
      else p.document.body.classList.remove('nv-fab-hide');
      if (idleTimer) p.clearTimeout(idleTimer);
      idleTimer = p.setTimeout(function(){
        p.document.body.classList.remove('nv-fab-hide');
      }, IDLE_MS);
    }, { passive: true });
  }
  bind();
})();
</script>
""", height=0)

# Streamlit Cloud 뷰어 배지·프로필 아바타 숨김 — 우하단에 밀착(여백 0, 46px 높이)해서
# 피드백 FAB(right:16/bottom:16)과 정면으로 겹친다. 앱 CSS로는 못 잡지만 same-origin이라
# 스크립트로는 닿는다.
#
# 대상은 window.parent가 아니라 window.top이다. 프레임이 3단이기 때문:
#   Cloud 셸(배지가 여기) > 앱 iframe(streamlitApp) > components.html iframe(이 스크립트)
# 그래서 window.parent는 '앱 프레임'이다 — GA4·탭 토글 스크립트는 앱 프레임이 대상이라
# parent가 맞지만, 배지는 한 단계 더 위라 parent로 찾으면 조용히 0건이 된다(2026-09-01 확인).
#
# 클래스명이 _viewerBadge_aycw8_23처럼 해시가 붙어 Cloud 배포마다 바뀌므로 접두사로 매칭.
# 부모(_stateContainer_)를 숨기면 앱 iframe까지 같이 사라지니 두 요소만 지정한다.
# 실패하면 배지가 다시 보일 뿐 앱은 멀쩡하다(대안: FAB을 bottom:62px로 올리기).
components.html("""
<script>
(function(){
  var top = window.top;                 // Cloud 셸. 로컬 실행 땐 앱 프레임이 곧 top.
  if (!top || top.__nvBadgeHidden) return;
  try { top.__nvBadgeHidden = true; } catch (e) { return; }

  var SELECTORS = '[class*="_viewerBadge_"], [class*="_profileContainer_"]';
  function hide() {
    try {
      top.document.querySelectorAll(SELECTORS).forEach(function(el){
        el.style.display = 'none';
      });
    } catch (e) { /* 접근 불가 환경에서는 조용히 넘어감 */ }
  }
  hide();

  // Cloud 셸이 나중에 붙이거나 다시 그리는 경우 대비
  try {
    new top.MutationObserver(hide).observe(top.document.body, { childList: true, subtree: true });
  } catch (e) { /* observer 실패해도 위 1회 실행분은 유효 */ }
})();
</script>
""", height=0)

for col, label, value, color, sub, extra_html in [
    (m1, t("metric_holdings"),
     (f"{len(THIRTEEN_F)}개 종목" if st.session_state.lang=="KOR" else f"{len(THIRTEEN_F)} stocks"), "#76b900",
     holdings_sub,
     '<div class="metric-tooltip">'
     f'<div class="tooltip-title">{t("tooltip_13f")}</div>'
     + "".join(
         f'<div class="tooltip-row"><span class="tooltip-ticker">{disp_ticker(h["ticker"], h["name"])}</span>'
         f'<span class="tooltip-name">'
         + ('<span style="color:#c87f00;font-size:0.6rem;font-weight:600;margin-right:5px">NEW</span>' if h["is_new"] else '')
         + f'{h["name"]}</span></div>'
         for h in THIRTEEN_F
       )
     + '</div>'),
    (m2, t("metric_invested"), invest_str,   "#c87f00",
     invest_sub,
     '<div class="metric-tooltip" style="border-top-color:#c87f00;min-width:220px;left:auto;right:0">'
     f'<div class="tooltip-title" style="color:#c87f00">{t("tooltip_invest_rank")}</div>'
     + "".join(
         f'<div class="tooltip-row">'
         f'<span class="tooltip-ticker">{disp_ticker(c["ticker"], c["name"])}</span>'
         f'<span class="tooltip-name">'
         f'{"$%.1fB" % (c["invest_amt_m"]/1000) if c["invest_amt_m"]>=1000 else "$%.0fM" % c["invest_amt_m"]}'
         f'</span></div>'
         for c in sorted(
             [c for c in BASE if c.get("invest_amt_m") and c["badge"] != "exited"],
             key=lambda x: x["invest_amt_m"], reverse=True
         )
     )
     + (lambda _excl: (
         f'<div class="tooltip-row" style="opacity:0.6;font-size:0.68rem;margin-top:4px;border-top:1px solid #2a2d33;padding-top:6px">'
         f'{t("metric_invested_excl").format(n=len(_excl))}'
         f'</div>' if _excl else ''
       ))([c for c in BASE if c["badge"] != "exited" and not c.get("invest_amt_m") and c.get("fmv_m")])
     + '</div>'),
    (m3, t("metric_avg_ytd"), avg_ytd_str,  "#76b900",
     avg_ytd_sub,
     '<div class="metric-tooltip" style="min-width:220px">'
     f'<div class="tooltip-title">{t("tooltip_ytd_rank")}</div>'
     + "".join(
         f'<div class="tooltip-row">'
         f'<span class="tooltip-ticker">{disp_ticker(c["ticker"], c["name"])}</span>'
         f'<span class="tooltip-name" style="color:{"#76b900" if ytd>=0 else "#e05656"}">'
         f'{"▲" if ytd>=0 else "▼"}{abs(ytd):.1f}%</span></div>'
         for c, ytd in sorted(
             [(c, stock_data[c["ticker"]].get("ytd_pct"))
              for c in BASE
              if stock_data.get(c["ticker"],{}).get("ytd_pct") is not None
              and c["badge"] not in ("exited", "partner")],
             key=lambda x: x[1], reverse=True
         )
     )
     + '</div>'),
    # 낙폭이라 accent(상승)를 쓰면 뜻이 어긋난다 — 이미 m2가 쓰는 gold로(강조 예산 참고)
    (m4, t("metric_near_high"), near_high_str, "#c87f00",
     near_high_sub,
     '<div class="metric-tooltip" style="min-width:230px;left:auto;right:0">'
     f'<div class="tooltip-title">{t("tooltip_near_high")}</div>'
     + "".join(
         f'<div class="tooltip-row">'
         f'<span class="tooltip-ticker">{disp_ticker(c["ticker"], c["name"])}</span>'
         f'<span class="tooltip-name" style="color:#9aa3b0">'
         f'{"신고가" if gap<0.05 else f"-{gap:.1f}%"}</span></div>'
         for c, gap in _near_high
       )
     + '</div>'),
]:
    col.markdown(
        f'<div class="metric-box" style="background:#0e0e0e;border:1px solid #2a2d33;border-top:2px solid {color};'
        f'border-radius: 6px;padding:18px 20px;margin-bottom:4px">'
        f'<div style="color:#8b949e;font-size:0.72rem;font-weight:500;letter-spacing:0.8px;'
        f'text-transform:uppercase;margin-bottom:8px">{label}</div>'
        f'<div style="color:{color};font-size:1.6rem;font-weight:600;letter-spacing:-0.5px;line-height:1">'
        f'{value}</div>'
        # 부제 슬롯은 값이 없어도 항상 렌더링한다 — 네 카드 높이를 맞추는 장치
        f'<div style="color:#828a94;font-size:0.6875rem;margin-top:8px">{sub or "&nbsp;"}</div>'
        f'{extra_html}'
        f'</div>',
        unsafe_allow_html=True)

# 지표 카드도, 알림 배너도 이미 자체 테두리 박스라 사이 구분선은 과했음(위 탭바 건과 동일 원인).
st.markdown('<div style="height:26px"></div>', unsafe_allow_html=True)

# 올해 투자 카드 — 요약 카드와 알림 배너 사이(2026-10-27 결정: 배너는 유지하고 이 아래로).
# 타임라인은 원금 공개 건만, 배너는 원금 비공개 건(SpaceX 등)까지 최근 5건이라 역할이 겹치지 않는다.
if _yi:
    st.markdown(_year_card_html(_yi), unsafe_allow_html=True)

# ── 🚨 신규 투자 알림 배너 — 최근 5건 (첫 화면 위계: 헤더→요약 카드→올해 투자→알림 순으로 배치) ──
all_investments = NEW_2026 + CURRENT_HOLDINGS + PARTNERSHIPS
recent_5 = sorted(
    [c for c in all_investments if c.get("alert_date")],
    key=lambda x: x.get("alert_date",""), reverse=True
)[:5]
_cur_lang = st.session_state.lang
if recent_5:
    _alert_items = []
    for c in recent_5:
        # 배너 전용 문구가 있으면 그것을 쓰고, 없으면 note 첫 조각으로 폴백
        _desc = (c.get("alert_desc_eng") or c.get("alert_desc")) if _cur_lang == "ENG" else c.get("alert_desc")
        if not _desc:
            _raw = (c.get("note_eng") or c["note"]) if _cur_lang == "ENG" else c["note"]
            # note 첫 조각에서 날짜 든 괄호 통째 제거 (비날짜 괄호 '(+95% 증가)'는 유지)
            _desc = re.sub(r'\s*\([^)]*20\d{2}[.\-]\d[^)]*\)', '', _raw.split("|")[0].strip()).strip()
        _alert_items.append(
            f'<div class="alert-item">'
            f'<span class="alert-date">{c.get("alert_date","")}</span>'
            f'<span><b class="alert-co">{c["name"]} ({disp_ticker(c["ticker"], c["name"])})</b>&nbsp; '
            f'<span class="alert-desc">{_desc}</span></span>'
            f'</div>')
    items_html = "".join(_alert_items)
    st.markdown(
        f'<div class="alert-banner">'
        f'<div class="alert-title">{"Recent Investments" if _cur_lang=="ENG" else "최신 투자 알림"}</div>'
        f'{items_html}'
        f'</div>',
        unsafe_allow_html=True)

# 여기 있던 구분선(---)은 제거했다. 탭바 21px 위에 놓여 탭바 자신의 하단 헤어라인과
# 근접 헤어라인 2개를 만들어, 탭바가 '조작 요소'가 아니라 '또 하나의 구분선'으로 읽혔음.
# 배너와의 분리는 여백만으로 충분하다(탭바 하단 헤어라인이 콘텐츠 경계 역할).
st.markdown('<div style="height:26px"></div>', unsafe_allow_html=True)

# ── 탭 ───────────────────────────────────────────────────────────────────────
# st.tabs는 모든 탭을 한 번에 렌더(차트 5개 동시) → 모바일 로딩 출렁임.
# segmented_control + 조건부 렌더(lazy)로 선택 탭만 그림(초기 차트 5→0개).
TAB_LABELS = ["Portfolio", "Performance", "Sectors", "News", "13F History"]
active_tab = st.segmented_control(
    "탭", TAB_LABELS, default="Portfolio", label_visibility="collapsed", key="main_tabs"
) or "Portfolio"  # None(선택 해제) 가드 → 항상 한 탭 활성

PLOTLY_CFG = {"displayModeBar": False, "scrollZoom": False, "doubleClick": False}  # 툴바·줌 비활성(터치 시 의도치 않은 zoom 방지)

# ══ Tab 1 ════════════════════════════════════════════════════════════════════
# 탭 본문을 active_tab-keyed 컨테이너로 감싸 매 전환마다 강제 remount →
# 제목·표·차트가 일제히 페이드(CSS [class*="st-key-tabbody"]). React가 같은 타입
# 요소를 재사용해 개별 요소엔 애니가 안 걸리던 문제(차트만 페이드)를 해결.
_tab_body = st.container(key=f"tabbody{TAB_LABELS.index(active_tab)}")
with _tab_body:
    if active_tab == "Portfolio":
        _view_bar()

        def sort_key(c):
            sd = stock_data.get(c["ticker"],{})
            # 카드에 표시되는 값(약정액, 없으면 13F 평가액)과 정렬 기준을 일치시킴
            if sort_by == t("sb_sort_invest"): return c.get("invest_amt_m") or c.get("fmv_m") or 0
            if sort_by == t("sb_sort_ytd"):    return sd.get("ytd_pct") or -9999
            if sort_by == t("sb_sort_cap"):    return sd.get("market_cap") or 0
            if sort_by == t("sb_sort_daily"):  return sd.get("change_pct") or -9999
            if sort_by == t("sb_sort_date"):   return c.get("invest_date","")
            return 0

        groups = [
            (t("group_new"),    [c for c in all_display if c.get("invest_year")==2026],            True),
            (f'{t("group_hold")}  ·  {LAST_13F_QUARTER}', [c for c in all_display if c["badge"] not in ["partner","exited"] and c.get("invest_year")!=2026], True),
            (t("group_partner"), [c for c in all_display if c["badge"] == "partner"],               True),
            (t("group_exited"),  [c for c in all_display if c["badge"] == "exited"],                False),
        ]

        for group_title, group_items, reverse in groups:
            if not group_items: continue
            if group_title == t("group_new"):     accent = "#76b900"
            elif group_title == t("group_partner"): accent = "#c87f00"
            elif group_title == t("group_exited"):  accent = "#2a2d33"
            else:                                   accent = "#4a90d9"
            st.markdown(
                f'<div style="display:flex;align-items:center;gap:14px;margin:32px 0 18px">'
                f'<div style="width:3px;height:22px;background:{accent};border-radius: 3px;flex-shrink:0"></div>'
                f'<span style="color:#c3c9d1;font-size:0.95rem;font-weight:600;letter-spacing:0">{group_title}</span>'
                f'<div style="flex:1;height:1px;background:#1a1a1a"></div>'
                f'</div>',
                unsafe_allow_html=True)
            sorted_items = sorted(group_items, key=sort_key, reverse=reverse)

            lang       = st.session_state.lang
            detail_lbl = "Details"

            # 테이블 헤더 (데스크탑 전용 — 모바일에서는 CSS로 숨김)
            st.markdown(
                f'<div class="ptable-header">'
                f'<span>{t("col_company")}</span><span>{t("col_price")}</span>'
                f'<span>{t("col_daily")}</span><span>YTD</span>'
                f'<span>{t("col_cap")}</span><span>P/E</span><span></span>'
                f'</div>',
                unsafe_allow_html=True)

            for c in sorted_items:
                ticker   = c["ticker"]
                sd       = stock_data.get(ticker, {})
                if "error" in sd:
                    _err = str(sd.get("error", ""))[:70]
                    st.warning(f"{ticker}: 데이터 로드 실패  ({_err})")
                    continue

                price    = sd.get("price")
                currency = sd.get("currency", "USD")
                # 약정액(invest_amt_m) 우선 표시, 없으면 13F 평가액(fmv_m)으로 대체 — 대체 시 각주 표시
                _amt_val = c.get("invest_amt_m")
                _amt_is_fmv = not _amt_val and bool(c.get("fmv_m"))
                if _amt_is_fmv:
                    _amt_val = c["fmv_m"]
                amt      = (f"${_amt_val/1000:.1f}B" if (_amt_val or 0) >= 1000
                            else f"${_amt_val:.0f}M" if _amt_val else "")

                # 52W 바 (데스크탑용 전체 / 모바일용 축약)
                w52h = sd.get("week52_high"); w52l = sd.get("week52_low")
                if w52h and w52l and price:
                    pp = max(0, min(100, (price - w52l) / (w52h - w52l) * 100))
                    bar52_desk = (
                        f'<div style="font-size:0.68rem;color:#9aa3b0">'
                        f'{fmt_price(w52l,currency)}'
                        f'<span style="color:#2a2d33"> – </span>'
                        f'{fmt_price(w52h,currency)}<br>'
                        f'<div style="background:#1a1a1a;border-radius: 3px;height:3px;margin-top:3px">'
                        f'<div style="background:#76b900;width:{pp:.0f}%;height:3px;border-radius: 3px"></div>'
                        f'</div></div>'
                    )
                    bar52_mob = (f'<span style="color:#76b900;font-size:0.82rem;font-weight:500">'
                                 f'{pp:.0f}%</span>'
                                 )
                else:
                    bar52_desk = bar52_mob = '<span style="color:#2a2d33">—</span>'

                _thesis  = ((c.get("nvidia_thesis_eng") or c["nvidia_thesis"])
                            if lang == "ENG" else c["nvidia_thesis"])
                # 한국어 + 재작성된 종목이면 3섹션 구조, 아니면 기존 한 덩어리 fallback
                _tk3 = (THESIS_EN.get(ticker) if lang == "ENG" else THESIS_KO.get(ticker))
                if _tk3:
                    _L = (("In a nutshell", "Why NVIDIA invested", "Deal structure") if lang == "ENG"
                          else ("한 줄 요약", "왜 NVIDIA가 투자했나", "투자 구조"))
                    _thesis_html = (
                        f'<div class="ptd-block"><div class="ptd-label">{_L[0]}</div>'
                        f'<div class="ptd-summary">{_tk3[0]}</div></div>'
                        f'<div class="ptd-block"><div class="ptd-label">{_L[1]}</div>'
                        f'<div class="ptd-thesis">{_tk3[1]}</div></div>'
                        f'<div class="ptd-block"><div class="ptd-label">{_L[2]}</div>'
                        f'<div class="ptd-thesis">{_tk3[2]}</div></div>'
                    )
                else:
                    _thesis_html = ('<div class="ptd-block"><div class="ptd-label">WHY NVIDIA</div>'
                                    f'<div class="ptd-thesis">{_thesis}</div></div>')
                price_h  = f'<span style="color:#c3c9d1;font-weight:500">{fmt_price(price,currency)}{fmt_usd_hint(price,currency,fx)}</span>'
                daily_h  = fmt_pct(sd.get("change_pct"))
                ytd_h    = fmt_pct(sd.get("ytd_pct"))
                cap_h    = f'<span style="color:#9aa3b0">{fmt_cap(sd.get("market_cap"),currency,fx)}</span>'
                pe_h     = f'<span style="color:#9aa3b0">{fmt_ratio(sd.get("pe_ratio"))}</span>'
                amt_h    = (f'<span style="color:#c87f00;font-size:0.75rem;font-weight:600">{amt}</span>'
                            if amt else "")
                amt_big  = (f'<div style="color:#c87f00;font-size:1rem;font-weight:600;margin-bottom:10px">{amt}</div>'
                            if amt else "")

                _src = re.sub(r'\s*\(\d{4}\.\d{2}(?:\.\d{2})?\)', '', c.get("source", "—")).strip()
                _date = c.get("invest_date", "—")
                _badge = BADGE_MAP[c["badge"]]
                _sector = sector_name(c["sector"])
                _col_price = t("col_price"); _col_daily = t("col_daily"); _col_cap = t("col_cap")

                # 청산 종목은 닫힌 포지션이라 현재가·일간등락·YTD가 판단에 안 쓰인다.
                # 모바일 지표 3칸을 진입·청산·보유기간으로 교체하고, 현재가는 아래 메타로 내린다.
                # (데스크탑은 표 그리드가 고정이라 회사 셀에 한 줄로 덧붙인다 — .pt-exitline)
                _is_exited = c["badge"] == "exited"
                _exit_d = c.get("exit_date")
                if _is_exited and _exit_d:
                    _hold = fmt_hold_period(c.get("invest_date"), _exit_d)
                    _exitline = (f'<span class="pt-exitline">· {_exit_d} {t("col_exit")}'
                                 + (f' · {_hold}' if _hold != "—" else '') + '</span>')
                    _stats_html = (
                        f'<div><span class="pt-stat-label">{t("col_entry")}</span>'
                        f'<span style="color:#c3c9d1">{c.get("invest_date","—")}</span></div>'
                        f'<div><span class="pt-stat-label">{t("col_exit")}</span>'
                        f'<span style="color:#c3c9d1">{_exit_d}</span></div>'
                        f'<div><span class="pt-stat-label">{t("col_hold")}</span>'
                        f'<span style="color:#c3c9d1">{_hold}</span></div>'
                    )
                    _meta_html = (
                        f'<div><span class="pt-stat-label">{_col_price}</span>{price_h}</div>'
                        f'<div><span class="pt-stat-label">{_col_cap}</span>{cap_h}</div>'
                        f'<div><span class="pt-stat-label">52W</span>{bar52_mob}</div>'
                    )
                else:
                    _exitline = ''
                    _stats_html = (
                        f'<div><span class="pt-stat-label">{_col_price}</span>{price_h}</div>'
                        f'<div><span class="pt-stat-label">{_col_daily}</span>{daily_h}</div>'
                        f'<div><span class="pt-stat-label">YTD</span>{ytd_h}</div>'
                    )
                    _meta_html = (
                        f'<div><span class="pt-stat-label">{_col_cap}</span>{cap_h}</div>'
                        f'<div><span class="pt-stat-label">P/E</span>{pe_h}</div>'
                        f'<div><span class="pt-stat-label">52W</span>{bar52_mob}</div>'
                    )
                row_html = (
                    f'<div class="ptable-row" style="--accent:{accent}">'
                    f'<div class="pt-company">'
                    f'<div><span style="color:#f0f1ef;font-weight:500">{c["name"]}</span>'
                    f'<span style="color:#9aa3b0;font-size:0.75rem;margin-left:6px">{disp_ticker(ticker, c["name"])}</span></div>'
                    f'<div style="display:flex;align-items:center;flex-wrap:wrap;gap:5px;margin-top:4px">'
                    f'{_badge}<span style="color:#9aa3b0;font-size:0.7rem">{_sector}</span>{amt_h}{_exitline}</div>'
                    f'<div class="pt-stats">{_stats_html}</div>'
                    f'<div class="pt-meta">{_meta_html}</div></div>'
                    f'<div class="pt-price">{price_h}</div>'
                    f'<div class="pt-daily">{daily_h}</div>'
                    f'<div class="pt-ytd">{ytd_h}</div>'
                    f'<div class="pt-cap">{cap_h}</div>'
                    f'<div class="pt-pe">{pe_h}</div>'
                    f'<div class="pt-detail">'
                    f'<details><summary>{detail_lbl}</summary></details>'
                    f'<div class="pt-detail-body">'
                    f'<div class="ptd-header"><span class="ptd-ticker">{disp_ticker(ticker, c["name"])}</span><span class="ptd-sector">{_sector}</span></div>'
                    + (f'<div class="ptd-hero"><div class="ptd-label">NVIDIA INVEST</div><div class="ptd-amount">{amt}</div>'
                       + (f'<div class="ptd-fmv-note">{t("ptd_fmv_note")}</div>' if _amt_is_fmv else '')
                       + '</div>'
                       if amt else '')
                    + _thesis_html
                    + f'<div class="ptd-footer"><span class="ptd-date">{_date}</span><span class="ptd-src">{_src}</span></div>'
                    + f'</div></div>'
                    f'</div>'
                )
                st.markdown(row_html, unsafe_allow_html=True)

    # ══ Tab 2 ════════════════════════════════════════════════════════════════════
    elif active_tab == "Performance":
        st.markdown(f"### {t('perf_title')}")
        if st.session_state.lang == "KOR":
            _hint = ("주요 종목만 표시 중이에요. 범례에서 종목을 탭해 추가/제거, 더블탭하면 그 종목만 볼 수 있어요." if is_mobile
                     else "범례에서 종목을 탭하면 켜고 끌 수 있고, 더블클릭하면 그 종목만 볼 수 있어요.")
        else:
            _hint = ("Showing key holdings. Tap a legend item to add/remove; double-tap to isolate one." if is_mobile
                     else "Tap a legend item to show/hide it; double-click to view only that one.")
        st.markdown(
            f'<div style="color:#f0f1ef;font-size:0.85rem;margin:-6px 0 10px">{_hint}</div>',
            unsafe_allow_html=True)
        # 파트너십(지분 없음)은 수익률 차트에서 제외 — NVIDIA 실제 보유분만
        chart_items = [c for c in BASE
                       if c["badge"] != "partner"
                       and "error" not in stock_data.get(c["ticker"],{})]
        fig = go.Figure()
        _palette = px.colors.qualitative.Light24  # 종목별 고유색 → 라인 구분성 ↑(섹터색 중복 해소)
        # 모바일: 14개 스파게티 완화 — 기본은 YTD 상위 3종목만 표시, 나머지는 legendonly(범례 탭하면 추가)
        _top_tk = set()
        if is_mobile:
            _ranked = sorted(chart_items,
                             key=lambda c: stock_data.get(c["ticker"], {}).get("ytd_pct") or -9999,
                             reverse=True)
            _top_tk = {c["ticker"] for c in _ranked[:3]}
        _ci = 0
        for c in chart_items:
            hist = stock_data[c["ticker"]].get("hist")
            if hist is None or hist.empty: continue
            ytd_h = hist[hist.index >= f"{date.today().year}-01-01"]["Close"]
            if ytd_h.empty: continue
            pct = ((ytd_h / ytd_h.iloc[0] - 1) * 100).round(0)
            fig.add_trace(go.Scatter(
                x=pct.index, y=pct.values,
                name=disp_ticker(c["ticker"], c["name"]),  # 범례는 티커만(컴팩트) — 풀네임은 hover로
                line=dict(color=_palette[_ci % len(_palette)], width=2),
                visible=(True if (not is_mobile or c["ticker"] in _top_tk) else "legendonly"),
                hovertemplate=f"<b>{c['name']}</b><br>%{{y:+.0f}}%<extra></extra>",
            ))
            _ci += 1
        # 벤치마크 비교선 (NVDA 본주 · SOXX 반도체 ETF) — 점선으로 구분
        _bench_style = {
            "NVDA": ("NVDA", "#76b900"),
            "SOXX": ("SOXX 반도체 ETF" if st.session_state.lang=="KOR" else "SOXX (Semis ETF)", "#828a94"),
        }
        for _btk, (_blabel, _bcolor) in _bench_style.items():
            _bq = benchmarks.get(_btk)
            if not _bq or "error" in _bq:
                continue
            _bhist = _bq.get("hist")
            if _bhist is None or _bhist.empty:
                continue
            _bytd = _bhist[_bhist.index >= f"{date.today().year}-01-01"]["Close"]
            if _bytd.empty:
                continue
            _bpct = ((_bytd / _bytd.iloc[0] - 1) * 100).round(0)
            fig.add_trace(go.Scatter(
                x=_bpct.index, y=_bpct.values, name=_blabel,
                line=dict(color=_bcolor, width=2, dash="dot"),
                hovertemplate=f"<b>{_blabel}</b><br>%{{y:+.0f}}%<extra></extra>",
            ))
        fig.add_hline(y=0, line_dash="dash", line_color="#828a94", annotation_text="0%")
        # 범례: 데스크톱=우측 세로 / 모바일=하단 가로(티커라 자동 여러 열)
        _legend = (dict(bgcolor="rgba(31,41,55,0.5)", orientation="h", yanchor="top", y=-0.12, x=0, font=dict(size=10))
                   if is_mobile else
                   dict(bgcolor="rgba(31,41,55,0.3)", orientation="v", yanchor="top", y=1, xanchor="left", x=1.01, font=dict(size=11)))
        fig.update_layout(template="plotly_dark", paper_bgcolor="#1a1a1a", plot_bgcolor="#1a1a1a",
                          height=520, yaxis_title="YTD Return (%)" if st.session_state.lang=="ENG" else "YTD 수익률 (%)",
                          yaxis_ticksuffix="%", yaxis_hoverformat="+.0f",
                          legend=_legend, dragmode=False,
                          margin=dict(l=0, r=(16 if is_mobile else 12), t=20, b=0))
        st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CFG)

        ytd_data = [{"ticker":disp_ticker(c["ticker"], c["name"]),"name":c["name"],"ytd":stock_data.get(c["ticker"],{}).get("ytd_pct")}
                    for c in BASE
                    if c["badge"] != "partner"
                    and stock_data.get(c["ticker"],{}).get("ytd_pct") is not None]
        if ytd_data:
            df_ytd = pd.DataFrame(ytd_data).sort_values("ytd", ascending=True)
            fig2 = go.Figure(go.Bar(
                x=df_ytd["ytd"], y=df_ytd["ticker"], orientation="h",
                marker_color=["#22c55e" if v>=0 else "#e05656" for v in df_ytd["ytd"]],
                text=[f"{v:+.0f}%" for v in df_ytd["ytd"]], textposition="outside", cliponaxis=False,
                textfont=dict(color="#f0f1ef"),
                hoverinfo="skip",  # 막대 끝 라벨로 값이 이미 보임 → 호버 제거(소수점 버그도 해소)
            ))
            fig2.update_layout(template="plotly_dark", paper_bgcolor="#1a1a1a", plot_bgcolor="#1a1a1a",
                                height=max(300,len(df_ytd)*38), xaxis_title="YTD (%)",
                                xaxis_hoverformat="+.0f", dragmode=False,
                                margin=dict(l=0,r=60,t=10,b=0))
            st.plotly_chart(fig2, use_container_width=True, config=PLOTLY_CFG)

    # ══ Tab 3 ════════════════════════════════════════════════════════════════════
    elif active_tab == "Sectors":
        current_only = NEW_2026 + CURRENT_HOLDINGS
        # 투자 약정액과 13F 평가액은 서로 다른 종목 부분집합을 커버하는 별개 기준이라 섞지 않는다
        # (원인: [[project-nvda-tracker-invest-amt-mixed-basis]]). 토글 하나가 밸류체인+파이 2개를 함께 제어.
        _basis_label = st.segmented_control(
            t("basis_toggle_label"), [t("basis_committed"), t("basis_fmv")],
            default=t("basis_committed"), key="sector_basis"
        ) or t("basis_committed")
        amt_key = "fmv_m" if _basis_label == t("basis_fmv") else "invest_amt_m"
        _other_key = "invest_amt_m" if amt_key == "fmv_m" else "fmv_m"
        _excluded = [c for c in current_only if not c.get(amt_key) and c.get(_other_key)]
        if _excluded:
            _excl_names = ", ".join(disp_ticker(c["ticker"], c["name"]) for c in _excluded)
            _excl_key = "basis_excl_fmv" if amt_key == "fmv_m" else "basis_excl_committed"
            st.caption(t(_excl_key) + _excl_names)
        if amt_key == "fmv_m" and any(c["ticker"] == "NBIS" for c in current_only if c.get("fmv_m")):
            st.caption(t("basis_fmv_nbis_note"))

        with st.expander(t("vc_toggle")):
            st.markdown(_valuechain_html(current_only, amt_key), unsafe_allow_html=True)
        # $ 단위 표기 — B는 소수 2자리, M은 정수(또는 필요시 소수). FILINGS_HISTORY 금액 포맷과 동일 규칙.
        def _fmt_amt(v_m):
            if v_m >= 1000:      return f"${round(v_m/10)/100:.2f}B"
            elif v_m == int(v_m):return f"${v_m:,.0f}M"
            else:                return f"${v_m:g}M"
        _holdings_word = "개 종목" if st.session_state.lang == "KOR" else " holdings"
        ca, cb = st.columns(2)
        with ca:
            sc_raw = {}; sc_cnt = {}  # 카테고리별 투자액 합 + 종목 수
            for c in current_only:
                if not c.get(amt_key): continue
                grp = SECTOR_GROUP.get(c["sector"], c["sector"])
                sc_raw[grp] = sc_raw.get(grp, 0) + c[amt_key]
                sc_cnt[grp] = sc_cnt.get(grp, 0) + 1
            grps = list(sc_raw.keys())
            sc_labels = [cat_name(g) for g in grps]
            # customdata는 pie trace에서 중첩 배열 인덱싱(%{customdata[0]})이 해석 안 되는 Plotly 3.x
            # 버그가 있어 평면 배열만 사용 — 금액은 text에 미리 포맷해 넣음.
            fig3 = go.Figure(go.Pie(labels=sc_labels, values=[sc_raw[g] for g in grps],
                marker_colors=[CAT_COLORS.get(g,"#828a94") for g in grps], hole=0.4,
                textposition="inside", textinfo="percent",
                text=[_fmt_amt(sc_raw[g]) for g in grps],
                customdata=[sc_cnt[g] for g in grps],
                hovertemplate=f"%{{label}}<br>%{{text}} · %{{customdata}}{_holdings_word}<extra></extra>"))
            fig3.update_layout(template="plotly_dark",paper_bgcolor="#1a1a1a",
                title=t("sector_count"),title_font_color="#f0f1ef",height=420, dragmode=False,
                legend=dict(orientation="h",y=-0.05,x=0.5,xanchor="center",font=dict(size=10)),
                margin=dict(l=0,r=0,t=40,b=0))
            st.plotly_chart(fig3, use_container_width=True, config=PLOTLY_CFG)
        with cb:
            invest_data = [(c["name"], c[amt_key]) for c in current_only if c.get(amt_key)]
            if invest_data:
                names, amts = zip(*invest_data)
                fig4 = go.Figure(go.Pie(labels=list(names), values=list(amts),
                    marker_colors=px.colors.qualitative.Light24,  # 종목별 고유색(ⓑ) — 조각마다 구분
                    hole=0.4, textposition="inside", textinfo="percent",
                    text=[_fmt_amt(a) for a in amts],
                    hovertemplate="%{label}<br>%{text}<extra></extra>"))
                fig4.update_layout(template="plotly_dark",paper_bgcolor="#1a1a1a",
                    title=t("sector_invest"),title_font_color="#f0f1ef",height=420, dragmode=False,
                    legend=dict(orientation="h",y=-0.05,x=0.5,xanchor="center",font=dict(size=10)),
                    margin=dict(l=0,r=0,t=40,b=0))
                st.plotly_chart(fig4, use_container_width=True, config=PLOTLY_CFG)

    # ══ Tab 4: 뉴스 ══════════════════════════════════════════════════════════════
    elif active_tab == "News":
        st.markdown(f"### {t('news_title')}")
        st.caption(t("news_caption_live") if _live_meta.get("live") else t("news_caption"))
        news_map = {c["ticker"]: f"{c['name']} ({disp_ticker(c['ticker'], c['name'])})" for c in BASE
                    if "error" not in stock_data.get(c["ticker"],{})}
        sel_t = st.selectbox(t("news_stock"), list(news_map.keys()), format_func=lambda x: news_map[x])
        sel_c = next((c for c in BASE if c["ticker"]==sel_t), None)
        if sel_c:
            sd = stock_data.get(sel_t,{})
            _chg = sd.get("change_pct"); _ytd = sd.get("ytd_pct")
            _chg_c = "#22c55e" if (_chg or 0) >= 0 else "#e05656"
            _ytd_c = "#22c55e" if (_ytd or 0) >= 0 else "#e05656"
            def _metric_card(label, value_html, top_color):
                return (f'<div style="background:#0e0e0e;border:1px solid #2a2d33;border-top:2px solid {top_color};'
                        f'border-radius: 6px;padding:16px 20px;height:100%">'
                        f'<div style="color:#8b949e;font-size:0.7rem;font-weight:600;letter-spacing:0.8px;'
                        f'text-transform:uppercase;margin-bottom:8px">{label}</div>'
                        f'<div style="font-size:1.7rem;font-weight:600;letter-spacing:-0.5px;line-height:1">{value_html}</div>'
                        f'</div>')
            n1,n2,n3 = st.columns(3)
            with n1:
                st.markdown(_metric_card(t("news_price"),
                    f'<span style="color:#f0f1ef">{fmt_price(sd.get("price"), sd.get("currency","USD"))}</span>'
                    f'{fmt_usd_hint(sd.get("price"), sd.get("currency","USD"), fx)}',
                    "#76b900"), unsafe_allow_html=True)
            with n2:
                st.markdown(_metric_card(t("news_daily"), fmt_pct(_chg), _chg_c), unsafe_allow_html=True)
            with n3:
                st.markdown(_metric_card("YTD", fmt_pct(_ytd), _ytd_c), unsafe_allow_html=True)
            st.markdown("---")
            with st.spinner(t("news_loading")):
                news_items = fetch_news(sel_t)
            shown = 0
            for item in news_items[:15]:
                content = item.get("content",{})
                title   = content.get("title") or item.get("title","")
                summary = content.get("summary","")
                pub_ts  = content.get("pubDate") or item.get("providerPublishTime") or ""
                pub_str = ts_to_str(pub_ts) if isinstance(pub_ts,(int,float)) else (pub_ts[:10] if pub_ts else "")
                url     = content.get("canonicalUrl",{}).get("url","") or item.get("link","")
                provider= content.get("provider",{}).get("displayName","") or item.get("publisher","")
                if not title: continue
                shown += 1
                lk = f'<a href="{url}" target="_blank" style="text-decoration:none;color:inherit">' if url else ""
                lke = "</a>" if url else ""
                st.markdown(f"""<div class="news-card">
                  <div class="news-title">{lk}{title}{lke}</div>
                  <div class="news-meta">{pub_str} · {provider}</div>
                  {"<div style='color:#9aa3b0;font-size:0.8rem;margin-top:4px'>" + summary[:160] + "…</div>" if summary else ""}
                </div>""", unsafe_allow_html=True)
            if shown == 0: st.info(t("no_news"))

    # ══ Tab 5: 13F 히스토리 ══════════════════════════════════════════════════════
    elif active_tab == "13F History":
        st.markdown(f"### {t('filings_title')}")
        st.caption(t("filings_caption"))
        # 필터 강조 + (데스크톱) 좌측 필터 열 sticky + 카드 폭 캡
        st.markdown("""<style>
          /* 모바일 필터 expander 강조 */
          [data-testid="stExpander"] details {
            border: 1px solid rgba(118,185,0,0.28) !important;
            border-radius: 10px !important;
            background: rgba(255,255,255,0.025) !important;
          }
          [data-testid="stExpander"] [data-testid="stWidgetLabel"] p { color: #f0f1ef !important; font-weight: 500 !important; }
          [data-testid="stExpander"] button[data-testid="stBaseButton-secondary"] p { color: #f0f1ef !important; font-weight: 500 !important; }
          .f13-filter-title { color:#f0f1ef; font-weight:600; font-size:0.95rem; margin:0 0 8px; }
          [data-testid="stWidgetLabel"] p { color:#c3c9d1 !important; }
          @media (min-width: 769px) {
            /* 필터 열(=제목 칩 보유 열)만 sticky — 긴 카드 리스트 스크롤 시 따라옴. 다른 컬럼 비영향 */
            div[data-testid="stColumn"]:has(.f13-filter-title) {
              position: sticky; top: 0.75rem; align-self: flex-start;
              background: rgba(255,255,255,0.025);
              border: 1px solid rgba(118,185,0,0.22);
              border-radius: 10px; padding: 12px 14px;
            }
            /* 카드 폭 캡 — 회사↔금액 간격 축소(휑한 전폭 방지) */
            .filing-row { max-width: 860px; }
          }
        </style>""", unsafe_allow_html=True)

        all_cos = sorted({f["company"] for f in FILINGS_HISTORY})
        if "f13_cos" not in st.session_state:
            st.session_state.f13_cos = all_cos
        _kor = st.session_state.lang == "KOR"
        _tk_map = {f["company"]: f["ticker"] for f in FILINGS_HISTORY}
        ct_map = {
            "new":      t("change_new"),
            "increase": t("change_increase"),
            "decrease": t("change_decrease"),
            "exit":     t("change_exit"),
            "hold":     t("change_hold"),
        }
        # 변동 유형 토글 색(켜짐) — 카드 배지와 매칭. 데이터에 있는 유형만 노출(감소/유지는 자동)
        _CT_PILL = {
            "new":      ("rgba(34,197,94,.16)",   "#4ade80", "rgba(34,197,94,.55)"),
            "increase": ("rgba(74,144,217,.18)",  "#7ab8f5", "rgba(74,144,217,.55)"),
            "decrease": ("rgba(224,86,86,.18)",   "#f08a8a", "rgba(224,86,86,.55)"),
            "exit":     ("rgba(139,148,158,.18)", "#b0b8c2", "rgba(139,148,158,.5)"),
            "hold":     ("rgba(99,102,241,.18)",  "#a5a8f5", "rgba(99,102,241,.5)"),
        }
        # 변동 유형 노출: 유지(hold)는 불필요해 제외, 감소는 데이터 없어도 향후 대비 노출(붉은색)
        _ct_show = ["new", "increase", "decrease", "exit"]
        # 변동 유형 필 색상 동적 주입: key 기반 .st-key-f13_types 스코프, 모양=카드 배지와 동일(4px), 위치(nth)별 켜짐색·공통 꺼짐색
        _pill_css = ("<style>"
            ".st-key-f13_types [data-testid='stButtonGroup'] button{border-radius: 6px !important;}"
            # 좁은 필터 열: 줄바꿈 허용 + 자연폭(라벨 truncation 방지)
            ".st-key-f13_types [data-testid='stButtonGroup']>div[class]{flex-wrap:wrap !important;gap:6px !important;}"
            ".st-key-f13_types [data-testid='stButtonGroup'] button{flex:0 0 auto !important;max-width:none !important;}"
            ".st-key-f13_types [data-testid='stButtonGroup'] button p{white-space:nowrap !important;overflow:visible !important;text-overflow:clip !important;}"
            # 꺼짐 상태 — 셀렉터 병기(~1.57 testid / 1.61~ data-variant+data-selected). 위 CSS 블록 상단 주석 참고
            # opacity로 통째 흐리게 하던 이전 방식은 배경+글자를 같이 죽여 대비 1.37:1까지
            # 떨어졌었다(2026-08-18). 배경은 어둡게, 글자는 text-meta로 개별 지정해 대비 확보(5.6:1).
            ".st-key-f13_types button[data-testid='stBaseButton-pills'],"
            ".st-key-f13_types button[data-variant='pills']:not([data-selected='true']){"
            "background:#0e0e0e !important;border-color:#1a1a1a !important;}"
            ".st-key-f13_types button[data-testid='stBaseButton-pills'] p,"
            ".st-key-f13_types button[data-variant='pills']:not([data-selected='true']) p{color:#828a94 !important;}")
        for _i, _k in enumerate(_ct_show, start=1):
            _bg, _tx, _bd = _CT_PILL[_k]
            _base = f".st-key-f13_types [data-testid='stButtonGroup']>div>button:nth-of-type({_i})"
            _sel = (f"{_base}[data-testid='stBaseButton-pillsActive'],"
                    f"{_base}[data-variant='pills'][data-selected='true']")
            _sel_p = (f"{_base}[data-testid='stBaseButton-pillsActive'] p,"
                      f"{_base}[data-variant='pills'][data-selected='true'] p")
            _pill_css += (f"{_sel}{{background:{_bg} !important;border-color:{_bd} !important;}}"
                          f"{_sel_p}{{color:{_tx} !important;}}")
        _pill_css += "</style>"
        st.markdown(_pill_css, unsafe_allow_html=True)
        def _f13_filters():
            # 버튼은 좁은 필터 열에 맞춰 세로 스택. multiselect는 타이핑으로 기업 검색 가능.
            if st.button(("전체 선택" if _kor else "Select all"), use_container_width=True, key="f13_all"):
                st.session_state.f13_cos = all_cos; st.rerun()
            if st.button(("전체 해제" if _kor else "Clear all"), use_container_width=True, key="f13_none"):
                st.session_state.f13_cos = []; st.rerun()
            _sc = st.multiselect(
                t("filings_company"), all_cos, key="f13_cos",
                format_func=lambda c: f"{c} ({disp_ticker(_tk_map.get(c, ''), c)})",
                placeholder=("기업 검색·선택" if _kor else "Search companies"))
            # 변동 유형: 색 매칭 토글 필(있는 유형만). 켜짐=배지색 / 꺼짐=무채색
            _lbls = [ct_map[k] for k in _ct_show]
            _sel = st.pills(t("filings_type"), _lbls, selection_mode="multi", default=_lbls, key="f13_types") or []
            return _sc, [k for k in _ct_show if ct_map[k] in _sel]

        # 데스크톱: 필터 좌(sticky) / 카드 우 2단 · 모바일: 접이식 + 전폭
        if is_mobile:
            with st.expander(("필터" if _kor else "Filter"), expanded=False):
                sel_cos, sel_ct_keys = _f13_filters()
            _list = st.container()
        else:
            _cf, _cl = st.columns([1, 1.9], gap="large")
            with _cf:
                st.markdown(f'<div class="f13-filter-title">{"필터" if _kor else "Filter"}</div>', unsafe_allow_html=True)
                sel_cos, sel_ct_keys = _f13_filters()
            _list = _cl

        filtered_f = sorted(
            [f for f in FILINGS_HISTORY if f["company"] in sel_cos and f["change_type"] in sel_ct_keys],
            key=lambda x: x["filed"], reverse=True
        )
        _cs = get_change_style()
        for f in filtered_f:
            ctype = f["change_type"]
            css, pill_bg, pill_tx, badge = _cs.get(ctype, ("filing-hold", "rgba(99,102,241,.18)", "#a5a8f5", t("change_hold")))
            # 우측 금액: ≥$1B → B(소수 2자리), 미만 → M (단위 통일, 본문 중복 $ 제거)
            v = f.get("value_m")
            if not v:        amt = ""
            elif v >= 1000:  amt = f"${round(v/10)/100:.2f}B"   # float 절삭 방지(1855→$1.86B)
            elif v == int(v):amt = f"${v:,.0f}M"
            else:            amt = f"${v:g}M"
            amt_color = "#8b949e" if ctype == "exit" else "#76b900"
            amt_html = (f'<span style="margin-left:auto;flex-shrink:0;color:{amt_color};'
                        f'font-weight:600;font-size:0.95rem">{amt}</span>') if amt else ""
            detail = (f.get("change_eng") or f["change"]) if st.session_state.lang == "ENG" else f["change"]
            detail_html = (f'<span style="color:#c3c9d1;font-size:0.82rem">{detail}</span>'
                           if detail else "<span></span>")
            # 13F 보고 기준 분기가 있는 행만 "Q2 2026 기준" 식으로 붙임 — 없으면 공시일만
            # ("Q2 2026 · 2026-08-14"처럼 라벨 없이 붙이면 분기·날짜 관계가 안 읽혀 오독 유발).
            if f.get("quarter"):
                date_txt = (f"As of {f['quarter']} · filed {f['filed']}" if st.session_state.lang == "ENG"
                            else f"{f['quarter']} 기준 · {f['filed']} 공시")
            else:
                date_txt = (f"filed {f['filed']}" if st.session_state.lang == "ENG" else f"{f['filed']} 공시")
            _list.markdown(
                f'<div class="filing-row {css}">'
                # 1줄: 배지 · 회사(티커) ······ 금액
                f'<div style="display:flex;align-items:baseline;gap:10px">'
                f'<span style="flex-shrink:0;background:{pill_bg};color:{pill_tx};font-size:0.7rem;'
                f'font-weight:600;padding:2px 8px;border-radius: 6px">{badge}</span>'
                f'<span style="color:#f0f1ef;font-weight:600;font-size:0.95rem">{f["company"]} ({disp_ticker(f["ticker"], f["company"])})</span>'
                f'{amt_html}'
                f'</div>'
                # 2줄: 설명(좌) ····· 분기·날짜(우)
                f'<div style="display:flex;align-items:baseline;justify-content:space-between;'
                f'gap:12px;flex-wrap:wrap;margin-top:6px">'
                f'{detail_html}'
                f'<span style="flex-shrink:0;color:#828a94;font-size:0.74rem">{date_txt}</span>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True)

        st.markdown(f"### {t('timeline_title')}")
        df_f = pd.DataFrame(FILINGS_HISTORY)
        color_map  = {"new":"#22c55e","increase":"#4a90d9","decrease":"#e05656","exit":"#828a94","hold":"#6366f1"}  # filing-hold와 통일(이전 #3b82f6는 같은 뜻의 별개 값)
        label_map  = {
            "new":      t("change_new"),
            "increase": t("change_increase"),
            "decrease": t("change_decrease"),
            "exit":     t("change_exit"),
            "hold":     t("change_hold"),
        }
        fig6 = go.Figure()
        for ct, grp in df_f.groupby("change_type"):
            fig6.add_trace(go.Scatter(
                x=grp["filed"], y=grp["company"], mode="markers",
                name=label_map.get(ct, ct),
                marker=dict(color=color_map.get(ct, "#9aa3b0"), size=14, symbol="circle"),
                customdata=grp["quarter"].fillna(""),  # 13F 아닌 행은 quarter 없음 → NaN 대신 빈 문자열
                hovertemplate="<b>%{y}</b><br>%{x}<br>%{customdata}<extra></extra>",
            ))
        fig6.update_layout(
            template="plotly_dark", paper_bgcolor="#1a1a1a", plot_bgcolor="#1a1a1a",
            height=500, xaxis_title=t("filings_xaxis"), dragmode=False,
            legend=dict(bgcolor="#20242b", orientation="h", y=1.12,
                        itemsizing="constant", traceorder="normal"),
            margin=dict(l=0, r=0, t=40, b=0),
        )
        st.plotly_chart(fig6, use_container_width=True, config=PLOTLY_CFG)

# ── 어드민 피드백 뷰 (비밀번호 보호) ─────────────────────────────────────────
import json, os, html

st.markdown("---")
with st.expander("Admin", expanded=False):
    # secret 미설정 시 어드민 비활성화 — 공개 레포에 fallback 비번을 두지 않음
    ADMIN_PW = st.secrets.get("admin", {}).get("password")
    if not ADMIN_PW:
        st.caption("관리자 기능이 비활성화되어 있습니다.")
    else:
        if "admin_auth" not in st.session_state:
            st.session_state.admin_auth = False

        if not st.session_state.admin_auth:
            with st.form("admin_login_form"):
                pw = st.text_input("비밀번호", type="password")
                submitted = st.form_submit_button("로그인")
                if submitted:
                    if pw == ADMIN_PW:
                        st.session_state.admin_auth = True
                        st.rerun()
                    else:
                        st.error("비밀번호가 틀렸습니다.")

        if st.session_state.admin_auth:
            # GA4 연동 진단 — 실패 지점을 단계별 관측(키 값은 절대 표시 안 함, 에러 종류만)
            with st.expander("GA4 진단", expanded=False):
                if st.button("진단 실행", key="ga4_diag_btn"):
                    _dprop, _dsa = _ga4_conf()
                    st.write(f"1) property id: {'OK (' + _dprop + ')' if _dprop else '❌ 못 찾음'}")
                    st.write(f"2) 서비스계정 섹션: {'OK (' + _dsa.get('client_email', '?') + ')' if _dsa else '❌ 못 찾음'}")
                    if _dprop and _dsa:
                        try:
                            from google.oauth2 import service_account
                            from google.auth.transport.requests import AuthorizedSession
                            st.write("3) google-auth import: OK")
                            try:
                                _dc = service_account.Credentials.from_service_account_info(
                                    _dsa, scopes=["https://www.googleapis.com/auth/analytics.readonly"])
                                st.write("4) 키 파싱: OK")
                                _dr = AuthorizedSession(_dc).post(
                                    f"https://analyticsdata.googleapis.com/v1beta/properties/{_dprop}:runReport",
                                    json={"dateRanges": [{"startDate": "2020-01-01", "endDate": "today"}],
                                          "metrics": [{"name": "totalUsers"}]},
                                    timeout=10)
                                if _dr.status_code == 200:
                                    _drows = _dr.json().get("rows") or []
                                    _dv = _drows[0]["metricValues"][0]["value"] if _drows else "0"
                                    st.success(f"5) API 호출: OK — totalUsers={_dv}")
                                else:
                                    _derr = _dr.json().get("error", {})
                                    st.error(f"5) API {_dr.status_code}: {_derr.get('status','')} — {_derr.get('message','')[:300]}")
                            except Exception as _de:
                                st.error(f"4~5) 실패: {type(_de).__name__} — {str(_de)[:300]}")
                        except Exception:
                            st.error("3) google-auth 미설치 (requirements 재배포 필요)")

            # 이용 지표 — 공개 배지는 누적만 띄우므로 DAU/WAU/MAU는 여기서만 본다.
            with st.expander("이용 지표", expanded=False):
                _u, _uerr = fetch_ga_usage()
                if _u is None:
                    st.error(f"조회 실패 — {_uerr}")
                else:
                    def _g(rng, met):
                        v = (_u.get(rng) or {}).get(met)
                        return f"{v:,}" if isinstance(v, int) else "—"
                    c1, c2, c3 = st.columns(3)
                    with c1: st.metric("총 방문자 (누적)", _g("all", "totalUsers"))
                    with c2: st.metric("MAU (30일)", _g("mau", "activeUsers"))
                    with c3: st.metric("WAU (7일)", _g("wau", "activeUsers"))
                    c4, c5, c6 = st.columns(3)
                    with c4: st.metric("DAU (어제)", _g("dau", "activeUsers"))
                    with c5: st.metric("신규 사용자 (30일)", _g("mau", "newUsers"))
                    with c6: st.metric("총 방문 횟수", _g("all", "sessions"))
                    st.caption(
                        f"총 페이지뷰 {_g('all', 'screenPageViews')} · "
                        "측정 시작 2026-06-05(GA4 연동일) · 1시간 캐시. "
                        "'총 방문자'는 순 사용자(같은 사람 재방문은 1)이고 "
                        "'총 방문 횟수'는 세션 수라 항상 더 크다.")

            # 동시 접속(활성 세션) 진단 — Cloud에서 여러 세션을 실제로 세는지 관측.
            # 이 값은 rerun마다 갱신되니 항상 표시(버튼 불필요). 여러 창으로 열고
            # 각 창 새로고침 시 숫자가 오르면 함수 정상(=순수 임계값 문제), 항상 1이면 함수 교체 필요.
            with st.expander("동시 접속 진단", expanded=False):
                try:
                    from streamlit.runtime import get_instance
                    _sess = get_instance()._session_mgr.list_active_sessions()
                    st.metric("현재 활성 세션(동시 접속)", len(_sess))
                    st.caption(f"배지는 {globals().get('VIS_MIN_ONLINE', 10)}명 이상일 때만 '접속 N명' 표시. "
                               "PC·폰·다른 브라우저로 동시에 열고 각 창을 새로고침해 숫자가 오르는지 확인하세요. "
                               "이 진단 창을 새로고침(R)하면 값이 갱신됩니다.")
                except Exception as _se:
                    st.error(f"세션 조회 실패: {type(_se).__name__} — {str(_se)[:200]} "
                             "(내부 API가 이 Streamlit 버전에서 바뀜 → heartbeat 방식으로 교체 필요)")

            path = "feedback.json"
            data = []
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                except Exception:
                    data = []

            if not data:
                st.info("아직 접수된 피드백이 없습니다.")
            else:
                total = len(data)
                avg_rating = sum(d["rating"] for d in data) / total
                category_counts = {}
                for d in data:
                    category_counts[d["category"]] = category_counts.get(d["category"], 0) + 1

                m1, m2, m3 = st.columns(3)
                with m1: st.metric("총 피드백", f"{total}건")
                with m2: st.metric("평균 만족도", f"{avg_rating:.1f} / 5.0")
                with m3: st.metric("가장 많은 유형", max(category_counts, key=category_counts.get).split(" ",1)[-1])

                st.markdown("---")
                sel_cat = st.selectbox("유형 필터", ["전체"] + list(category_counts.keys()), key="admin_cat")
                filtered_fb = data if sel_cat == "전체" else [d for d in data if d["category"] == sel_cat]

                # 피드백은 익명 사용자 입력 → 저장형 XSS 방지 위해 모든 필드 이스케이프 후 렌더
                for d in reversed(filtered_fb):
                    stars = "⭐" * d["rating"]
                    _cat = html.escape(str(d.get("category", "")))
                    _time = html.escape(str(d.get("time", "")))
                    _name = html.escape(str(d.get("name", "")))
                    _text = html.escape(str(d.get("text", "")))
                    st.markdown(f"""
                    <div class="news-card">
                      <div style="display:flex;justify-content:space-between">
                        <span style="color:#f0f1ef;font-weight:600">{_cat}</span>
                        <span style="color:#9aa3b0;font-size:0.78rem">{_time} · {_name}</span>
                      </div>
                      <div style="color:#fbbf24;font-size:0.85rem;margin:4px 0">{stars}</div>
                      <div style="color:#c3c9d1;font-size:0.88rem">{_text}</div>
                    </div>""", unsafe_allow_html=True)

# ── 푸터 ─────────────────────────────────────────────────────────────────────
st.markdown("---")
st.markdown(
    f"<div style='text-align:center;color:#828a94;font-size:0.72rem;letter-spacing:0'>"
    f"SEC EDGAR 13F &nbsp;·&nbsp; NVIDIA IR &nbsp;·&nbsp; Bloomberg &nbsp;·&nbsp; Reuters &nbsp;·&nbsp; FT &nbsp;·&nbsp; WSJ"
    f"&nbsp;&nbsp;|&nbsp;&nbsp;{t('footer_live') if _live_meta.get('live') else t('footer_delay')}"
    f"&nbsp;&nbsp;|&nbsp;&nbsp;{datetime.now().strftime('%Y-%m-%d %H:%M')}"
    f"</div>", unsafe_allow_html=True)
