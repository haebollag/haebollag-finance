#!/usr/bin/env python3
"""해볼락 재무 v0.2 검증 — 로컬 HTTP 서버 + Playwright (finance.haebollag.com 배포분 · 샘플 체험 모드).

검증 항목:
- 4탭: 요약 · 거래내역 · 재무제표 · 내보내기 (계정과목 탭은 재무제표 안으로 통합)
- 헤더: 주 관리자 himiki@haebollag.com (백승열 · 주 관리자) · 샘플 체험 모드 · 샘플 데이터 · 2026 읽기 전용 배지 · v0.2 표기
- 요약 4카드 · 월별 12개월 막대 24개 · 최근 거래 5건 · 손익계산서/재무상태표 바로가기
- 거래내역: 검색 · 계정과목 필터(37개) · 구분 필터(6종) · ＋ 거래 입력(구분 6종 · 계정 37개) → 요약/재무제표 반영
- 재무제표 탭: 손익계산서 · 재무상태표 · 계정과목(38개) 3세그먼트
  · 손익계산서: 수입 4 − 비용(매입·인건비 3 + 운영비 17) = 영업이익, 각 행 → 거래내역 필터 연동
  · 재무상태표: 자산 6 · 부채 4 · 자본(출자금 + 이익잉여금) · 자산 = 부채 + 자본 균형 · 출자금 = 자본
  · 계정과목: 2026 31개 이름 100% 보존 + 2027 신규 7개(2027 신규 배지) = 38개 · 38개 전부 클릭 필터
- 2026년 전환: 읽기 전용 잠금 · 2026 재무제표(적자 · 균형) 검증
- 내보내기: 2중 백업(himiki / admin) · 계정 분리 · 주 관리자 himiki@haebollag.com · 샘플 체험 모드 · Google 시트 연결 대기 · 말일 자동 누적 12개 · _v2 · 부가세 집계 · 보안 안내
- PWA: manifest · 아이콘 7종(ico 포함) · 서비스워커 · 홈 화면에 추가 버튼 + iOS/Android 2컷 안내
- 390×844 모바일 · 1280×800 PC: 가로 넘침 0px, 콘솔/페이지 오류 0, 외부 네트워크 요청 0
- 스크린샷: v02_mobile_statements_pl/bs · v02_desktop_statements + 기존 3장 + pwa_install_ios/android 2컷
"""
import os, sys, threading, functools
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright

ROOT = '/workspace/haebollag-finance'
PREVIEW = os.path.join(ROOT, 'preview')
os.makedirs(PREVIEW, exist_ok=True)
PORT = 8213
BASE = f'http://127.0.0.1:{PORT}'

# ---- 38개 계정과목: 2026 엑셀 31개 시트 이름 그대로 + 2027 신규 7개 (묶음별 표시 순서) ----
EXPECTED_GROUPS = [
    ('budget', '예산 · 총괄', ['예산현황']),
    ('income', '수입', ['서비스수입', '보조금수익', '이자수익', '잡이익']),
    ('purchase', '매입 · 인건비', ['매입원가', '상용임금', '일용임금']),
    ('opex', '운영비', ['복리후생비', '접대비', '개발비', '통신비', '세금과공과', '수도광열비', '임차료', '보험료',
                      '감가상각비', '소모품비', '광고선전비', '지급수수료', '운반비', '여비교통비', '이자비용', '기부금', '기타비용']),
    ('vat', '부가세', ['부가세매출', '부가세매입']),
    ('assets', '자산', ['보통예금·현금', '미수금', '재고자산', '임차보증금', '물품구입비', '비품(유형자산)']),
    ('liab', '부채', ['미지급금', '예수금(4대보험·원천세)', '선수금(보조금)', '대출금']),
    ('equity', '자본 (순자산)', ['출자금']),
]
ALL_38 = [n for _, _, names in EXPECTED_GROUPS for n in names]
ORIG_31 = ['예산현황', '서비스수입', '보조금수익', '이자수익', '잡이익', '매입원가', '상용임금', '일용임금',
           '복리후생비', '접대비', '개발비', '통신비', '세금과공과', '수도광열비', '임차료', '보험료', '감가상각비',
           '소모품비', '광고선전비', '지급수수료', '운반비', '여비교통비', '이자비용', '기부금', '기타비용',
           '부가세매출', '부가세매입', '임차보증금', '물품구입비', '출자금', '대출금']
NEW_7 = ['보통예금·현금', '미수금', '재고자산', '비품(유형자산)', '미지급금', '예수금(4대보험·원천세)', '선수금(보조금)']
LEDGER_37 = [n for n in ALL_38 if n != '예산현황']
INCOME_4 = [n for n in ALL_38 if n in ('서비스수입', '보조금수익', '이자수익', '잡이익')]
PURCHASE_3 = ['매입원가', '상용임금', '일용임금']
OPEX_17 = EXPECTED_GROUPS[3][2]
EXPENSE_20 = PURCHASE_3 + OPEX_17
PL_24 = INCOME_4 + EXPENSE_20
BS_ASSETS_6 = EXPECTED_GROUPS[5][2]
BS_LIAB_4 = EXPECTED_GROUPS[6][2]
BS_EQUITY_ACCTS = EXPECTED_GROUPS[7][2]  # ['출자금']
BS_CLICK_11 = BS_ASSETS_6 + BS_LIAB_4 + BS_EQUITY_ACCTS
assert len(ALL_38) == 38 and len(set(ALL_38)) == 38 and len(LEDGER_37) == 37
assert len(set(ORIG_31) & set(ALL_38)) == 31 and set(ALL_38) - set(ORIG_31) == set(NEW_7)
assert len(OPEX_17) == 17 and len(PL_24) == 24 and len(BS_CLICK_11) == 11

# ---- 가상 샘플 기대값 (실제 법인 금액 아님 — index.html 샘플 데이터 기준) ----
S27 = dict(revenue='₩36,350,000', cost='₩58,939,000', profit='₩2,228,500', vat='₩524,700',
           total=152, service=12, income='₩61,167,500', purchase='₩36,730,000', opex='₩22,209,000')
S26 = dict(revenue='₩30,300,000', profit='−₩19,600,000', total=133, service=5,
           income='₩43,001,000', cost='₩62,601,000')
BS27 = dict(cash='₩15,618,500', receivable='₩1,800,000', inventory='₩1,500,000', deposit='₩6,000,000',
            goods='₩8,150,000', equipment='₩5,280,000', assets='₩38,348,500',
            payable='₩740,000', withholding='₩380,000', advance='₩3,000,000', loan='₩35,600,000',
            liab='₩39,720,000', capital='₩16,000,000', retained='−₩17,371,500', equity='−₩1,371,500')
BS26 = dict(cash='₩20,660,000', deposit='₩3,000,000', goods='₩3,900,000', equipment='₩5,840,000',
            assets='₩33,400,000', liab='₩38,000,000', capital='₩15,000,000', retained='−₩19,600,000',
            equity='−₩4,600,000')
TABS = ['요약', '거래내역', '재무제표', '내보내기']
SEGS = ['손익계산서', '재무상태표', '계정과목']
KINDS6 = ['수입', '비용', '부가세', '자산', '부채', '자본']
SHOTS = ['v02_mobile_statements_pl.png', 'v02_mobile_statements_bs.png', 'v02_desktop_statements.png',
         'proto_finance_mobile_2027.png', 'proto_finance_mobile_accounts.png', 'proto_finance_desktop.png',
         'pwa_install_ios_390x844.png', 'pwa_install_android_390x844.png']


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = ThreadingHTTPServer(('127.0.0.1', PORT), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()


class T:
    def __init__(self):
        self.p = 0
        self.f = 0
        self.fails = []

    def ok(self, cond, msg):
        if cond:
            self.p += 1
        else:
            self.f += 1
            self.fails.append(msg)
            print('  FAIL:', msg)


t = T()
console_errors = []
page_errors = []
external_reqs = []


def attach(page):
    def on_console(m):
        if m.type == 'error':
            console_errors.append(m.text)
    page.on('console', on_console)
    page.on('pageerror', lambda e: page_errors.append(str(e)))
    page.on('request', lambda r: external_reqs.append(r.url) if not r.url.startswith(BASE) and not r.url.startswith('data:') else None)


def overflow(page):
    return page.evaluate("""() => {
        const de = document.documentElement;
        const docOver = Math.max(de.scrollWidth - de.clientWidth, document.body.scrollWidth - de.clientWidth);
        const bad = [...document.querySelectorAll('body *')].filter(e => {
            const r = e.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) return false;
            const cs = getComputedStyle(e);
            if (cs.visibility === 'hidden' || cs.display === 'none') return false;
            return r.right > window.innerWidth + 0.5 || r.left < -0.5;
        }).map(e => e.tagName + '.' + (e.className || ''));
        return { docOver, bad };
    }""")


def txt(page, sel):
    return page.locator(sel).inner_text().strip()


def stat_values(page):
    return page.eval_on_selector_all('.stat-value', 'els => els.map(e => e.textContent.trim())')


def num(s):
    return int(str(s).replace('−', '-').replace('₩', '').replace(',', '').replace(' ', ''))


def goto(page):
    page.goto(BASE + '/index.html', wait_until='networkidle')
    page.wait_for_function("() => document.querySelectorAll('#recentList .tx').length === 5")
    page.wait_for_timeout(120)


def check_overflow(page, label, allow=0):
    ov = overflow(page)
    t.ok(ov['docOver'] <= allow and len(ov['bad']) == 0,
         f'{label}: 가로 넘침 0px (docOver={ov["docOver"]}, bad={ov["bad"][:5]})')


def open_statements(page, seg):
    page.click('.tab[data-tab="statements"]')
    page.wait_for_selector('#view-statements:not([hidden])')
    if seg:
        page.click(f'.seg-btn[data-seg="{seg}"]')
        page.wait_for_selector(f'#seg-{seg}:not([hidden])')
    page.wait_for_timeout(80)


def seg_rows(page, sel):
    return page.eval_on_selector_all(sel, """els => els.map(e => ({
        name: e.dataset.stmtAccount || null,
        text: e.textContent.replace(/\\s+/g, ' ').trim(),
        amount: e.querySelector('.fs-amt') ? e.querySelector('.fs-amt').textContent.trim() : null
    }))""")


with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)

    # =========================================================
    # 1) 모바일 390×844 — 기본 2027 요약 · 거래내역 · 입력 · 2026 전환
    # =========================================================
    print('== [1] 모바일 390×844 · 기본 2027 ==')
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    page = ctx.new_page()
    attach(page)
    goto(page)

    t.ok('해볼락 재무' in page.title(), 'title 에 해볼락 재무 포함')
    t.ok(page.locator('h1').inner_text().strip() == '해볼락 재무', 'h1 == 해볼락 재무')
    t.ok('v0.2' in txt(page, '.proto-tag') and '샘플 체험 모드' in txt(page, '.proto-tag'), f'샘플 체험 모드 · v0.2 표기: {txt(page, ".proto-tag")}')
    t.ok('v0.2' in txt(page, '.foot') and 'finance.haebollag.com' in txt(page, '.foot'), f'footer v0.2 · finance.haebollag.com 표기: {txt(page, ".foot")}')
    t.ok('Google 시트 연결 대기' in txt(page, '.foot'), 'footer Google 시트 연결 대기 안내')

    # 연도 드롭다운
    sel = page.locator('#yearSelect')
    t.ok(sel.input_value() == '2027', '기본 연도 select 값 == 2027')
    opts = page.eval_on_selector_all('#yearSelect option', 'els => els.map(e => ({v: e.value, t: e.textContent.trim()}))')
    t.ok(opts == [{'v': '2027', 't': '2027년 (기본)'}, {'v': '2026', 't': '2026년 · 읽기 전용'}],
         f'연도 옵션 라벨 정확: {opts}')

    # 배지 — 관리자 계정 표기 himiki@haebollag.com (백승열 · 주 관리자) 기준
    admin_badge = txt(page, '#adminBadge')
    admin_title = page.get_attribute('#adminBadge', 'title') or ''
    t.ok(page.locator('#adminBadge').is_visible() and 'himiki@haebollag.com' in admin_badge and '백승열' in admin_badge and '주 관리자' in admin_badge and 'admin@haebollag.com' not in admin_badge,
         f'관리자 배지 = himiki@haebollag.com (백승열 · 주 관리자): {admin_badge}')
    t.ok('백승열 · 주 관리자' in admin_title and 'admin@haebollag.com' in admin_title, f'관리자 배지 title에 주 관리자·백업 #2 표기: {admin_title}')
    t.ok(page.locator('#sampleBadge').is_visible() and txt(page, '#sampleBadge') == '샘플 데이터', '샘플 데이터 배지 표시')
    t.ok(page.locator('#readonlyBadge').is_hidden(), '2027년엔 읽기 전용 배지 숨김')
    t.ok(page.locator('#backLink').get_attribute('href') == 'https://work.haebollag.com', '‹ 업무 포털 링크 == work.haebollag.com')
    note_txt = txt(page, '#sampleNote')
    t.ok('가상 샘플' in note_txt and '샘플 체험 모드' in note_txt and 'Google 시트 연결 대기' in note_txt,
         f'샘플 체험 모드 · 가상 샘플 · Google 시트 연결 대기 안내: {note_txt}')

    # 4탭 = 요약 · 거래내역 · 재무제표 · 내보내기
    tab_labels = page.eval_on_selector_all('.tab', 'els => els.map(e => e.querySelector("span:last-child").textContent.trim())')
    t.ok(tab_labels == TABS, f'4탭 라벨 = {TABS}: {tab_labels}')
    tab_icons = page.eval_on_selector_all('.tab .tab-ic', 'els => els.length')
    t.ok(tab_icons == 4, '탭 아이콘 4개')
    tab_keys = page.eval_on_selector_all('.tab', 'els => els.map(e => e.dataset.tab)')
    t.ok(tab_keys == ['summary', 'ledger', 'statements', 'export'], f'탭 data-tab = {tab_keys}')
    t.ok(page.locator('.tab[data-tab="accounts"]').count() == 0 and page.locator('#view-accounts').count() == 0,
         '계정과목 단독 탭 제거 → 재무제표 안으로 통합')
    t.ok(page.locator('.tab[aria-selected="true"]').get_attribute('data-tab') == 'summary', '기본 탭 = 요약')

    # 요약 카드 4장
    vals = stat_values(page)
    t.ok(vals == [S27['revenue'], S27['cost'], S27['profit'], S27['vat']], f'요약 카드 4장 값: {vals}')
    cards = page.eval_on_selector_all('.stat', 'els => els.map(e => ({r: e.getBoundingClientRect().toJSON(), vis: e.offsetParent !== null}))')
    t.ok(len(cards) == 4 and all(c['vis'] for c in cards), '요약 카드 4장 표시')
    t.ok(all(c['r']['width'] > 120 for c in cards), f'모바일 요약 카드 폭 정상: {[round(c["r"]["width"]) for c in cards]}')
    labels = page.eval_on_selector_all('.stat-label', 'els => els.map(e => e.textContent.trim())')
    t.ok(labels == ['매출', '비용', '영업이익', '부가세'], f'요약 카드 라벨: {labels}')

    # 월별 막대 그래프 12개월 · 24막대
    t.ok(page.locator('#chart .m-group').count() == 12, '월별 그래프 12개월 그룹')
    t.ok(page.locator('#chart .bar').count() == 24, '월별 그래프 막대 24개(매출+비용)')
    heights = page.eval_on_selector_all('#chart .bar', 'els => els.map(e => e.getBoundingClientRect().height)')
    t.ok(all(h > 0 for h in heights), '모든 막대 높이 > 0')
    t.ok(page.locator('#chart .bar.rev').count() == 12 and page.locator('#chart .bar.exp').count() == 12, '매출 12 · 비용 12 막대')

    # 최근 거래 5건
    t.ok(page.locator('#recentList .tx').count() == 5, '최근 거래 5건 표시')
    recent_accounts = page.eval_on_selector_all('#recentList .tx', 'els => els.map(e => e.dataset.account)')
    t.ok(all(a in ALL_38 for a in recent_accounts), f'최근 거래 계정과목이 38개 안: {recent_accounts}')
    t.ok(recent_accounts == page.evaluate('TX[2027].slice(0,5).map(t=>t.account)'), '최근 거래 = 날짜 내림차순 상위 5건')

    # 요약 → 손익계산서 / 재무상태표 바로가기
    ql = page.eval_on_selector_all('.quick-links .link-btn', 'els => els.map(e => e.textContent.trim())')
    t.ok(ql == ['손익계산서 보기 →', '재무상태표 보기 →'], f'요약 바로가기 2개: {ql}')
    page.click('[data-open-stmt="bs"]')
    page.wait_for_selector('#view-statements:not([hidden])')
    t.ok(page.locator('#seg-bs').is_visible() and page.locator('.seg-btn[data-seg="bs"]').get_attribute('aria-selected') == 'true',
         '요약 → 재무상태표 바로가기 동작')
    page.click('.tab[data-tab="summary"]')
    page.wait_for_selector('#view-summary:not([hidden])')

    # 폰트 tabular-nums
    fv = page.eval_on_selector('.stat-value', 'e => getComputedStyle(e).fontVariantNumeric')
    t.ok('tabular-nums' in fv, f'숫자 tabular-nums 적용: {fv}')

    check_overflow(page, '모바일 요약(2027)')
    page.screenshot(path=os.path.join(PREVIEW, 'proto_finance_mobile_2027.png'))
    print('  saved proto_finance_mobile_2027.png')

    # ---- 거래내역 탭 ----
    print('== [2] 모바일 거래내역 · 검색/필터 · 거래 입력 ==')
    page.click('.tab[data-tab="ledger"]')
    t.ok(page.locator('#view-ledger').is_visible() and page.locator('#view-summary').is_hidden(), '거래내역 탭 전환')
    t.ok(page.locator('.tab[data-tab="ledger"]').get_attribute('aria-selected') == 'true', '탭 aria-selected 갱신')
    t.ok('2027년' in txt(page, '#ledgerSummary') and f'{S27["total"]}건' in txt(page, '#ledgerSummary'),
         f'거래내역 요약: {txt(page, "#ledgerSummary")}')
    t.ok(page.locator('#ledgerList .tx').count() == 20, '거래내역 첫 페이지 20건')
    t.ok(page.locator('#ledgerMore').is_visible() and '남은' in txt(page, '#ledgerMore'), '더 보기 버튼 표시')
    t.ok(page.locator('#addTxBtn').is_enabled(), '2027년 거래 입력 버튼 활성')
    t.ok(page.locator('#ledgerRoNote').is_hidden(), '2027년엔 읽기 전용 안내 숨김')

    # 더 보기
    page.click('#ledgerMore')
    t.ok(page.locator('#ledgerList .tx').count() == 40, '더 보기 → 40건')
    page.click('#clearFilter') if page.locator('#clearFilter').is_visible() else None

    # 검색
    page.fill('#txSearch', '보조금')
    page.wait_for_timeout(60)
    n_search = page.locator('#ledgerList .tx').count()
    rows_txt = page.eval_on_selector_all('#ledgerList .tx', 'els => els.map(e => e.textContent)')
    t.ok(0 < n_search < S27['total'] and all('보조금' in r for r in rows_txt), f'검색 "보조금" → {n_search}건 모두 보조금')
    t.ok(page.locator('#clearFilter').is_visible(), '검색 시 필터 초기화 버튼 표시')
    page.click('#clearFilter')
    t.ok(page.locator('#ledgerList .tx').count() == 20 and page.input_value('#txSearch') == '', '필터 초기화 → 전체 20건 복귀')

    # 계정과목 필터 (드롭다운 = 37개 + 전체, 예산현황 제외)
    opt_vals = page.eval_on_selector_all('#filterAccount option', 'els => els.map(e => e.value)')
    t.ok(opt_vals[0] == 'ALL' and len(opt_vals) == 38, f'계정과목 필터 옵션 = 전체 + 37개 (실제 {len(opt_vals)})')
    t.ok(set(opt_vals[1:]) == set(LEDGER_37) and '예산현황' not in opt_vals, '계정과목 필터 37개 = 38개에서 예산현황 제외')
    kind_opts = page.eval_on_selector_all('#filterKind option', 'els => els.map(e => e.value)')
    t.ok(kind_opts == ['ALL'] + KINDS6, f'구분 필터 6종(자본 포함): {kind_opts}')
    page.select_option('#filterAccount', '서비스수입')
    page.wait_for_timeout(60)
    rows_acc = page.eval_on_selector_all('#ledgerList .tx', 'els => els.map(e => e.dataset.account)')
    t.ok(len(rows_acc) == S27['service'] and all(a == '서비스수입' for a in rows_acc), f'계정과목 필터 서비스수입 → {len(rows_acc)}건')
    t.ok(f'{S27["service"]}건' in txt(page, '#ledgerCount'), f'건수 표시: {txt(page, "#ledgerCount")}')
    page.select_option('#filterKind', '수입')
    t.ok(page.locator('#ledgerList .tx').count() == S27['service'], '계정과목+구분 조합 필터 동일 12건')
    page.select_option('#filterAccount', 'ALL')
    page.select_option('#filterKind', 'ALL')
    page.click('#clearFilter') if page.locator('#clearFilter').is_visible() else None
    t.ok(page.locator('#ledgerList .tx').count() == 20, '필터 해제 → 20건')

    # ---- 거래 입력 바텀시트 (모의 추가) ----
    page.click('#addTxBtn')
    page.wait_for_selector('#entrySheet:not([hidden])')
    t.ok(page.locator('#entrySheet').is_visible(), '거래 입력 바텀시트 열림')
    t.ok(page.input_value('#f-by') == '백승열', '등록자 기본값 백승열 (readonly)')
    t.ok(page.get_attribute('#f-by', 'readonly') is not None, '등록자 readonly')
    t.ok(page.input_value('#f-date') == '2027-01-01', '날짜 기본값 2027-01-01')
    t.ok(page.input_value('#f-kind') == '수입', '구분 기본값 수입')
    t.ok(page.locator('#entryForm label', has_text='37개 중 선택').count() == 1, '계정과목 라벨 37개 중 선택')
    counts = {}
    for k in KINDS6:
        page.select_option('#f-kind', k)
        counts[k] = page.locator('#f-account option').count()
    t.ok(counts == {'수입': 4, '비용': 20, '부가세': 2, '자산': 6, '부채': 4, '자본': 1} and sum(counts.values()) == 37,
         f'구분별 계정과목 드롭다운 합계 37: {counts}')
    page.select_option('#f-kind', '자본')
    t.ok(page.eval_on_selector_all('#f-account option', 'els => els.map(e => e.value)') == ['출자금'], '자본 구분 계정 = 출자금')
    page.select_option('#f-kind', '자산')
    t.ok(page.eval_on_selector_all('#f-account option', 'els => els.map(e => e.value)') == BS_ASSETS_6,
         '자산 구분 계정 = 보통예금·현금…비품(유형자산) 6개')
    page.select_option('#f-account', '재고자산')
    page.fill('#f-supply', '200000')
    page.wait_for_timeout(40)
    t.ok(page.input_value('#f-vat') == '20000', f'재고자산(자산·과세) 부가세 자동 10%: {page.input_value("#f-vat")}')
    page.select_option('#f-account', '미수금')
    page.wait_for_timeout(40)
    t.ok(page.input_value('#f-vat') == '0', f'미수금(자산·비과세) 부가세 0: {page.input_value("#f-vat")}')
    page.fill('#f-supply', '')

    # 빈 제출 검증
    page.select_option('#f-kind', '수입')
    page.select_option('#f-account', '서비스수입')
    page.click('#entrySave')
    t.ok(page.locator('#entryError').is_visible() and '적요' in txt(page, '#entryError'), f'빈 적요 검증 메시지: {txt(page, "#entryError")}')
    t.ok(page.locator('#entrySheet').is_visible(), '검증 실패 시 시트 유지')

    # 정상 입력: 공급가액 → 부가세 자동 10% → 합계
    page.fill('#f-date', '2027-12-31')
    page.fill('#f-desc', '테스트 거래 (샘플)')
    page.fill('#f-vendor', '테스트 거래처')
    page.fill('#f-supply', '1000000')
    page.wait_for_timeout(50)
    t.ok(page.input_value('#f-vat') == '100000', f'공급가액 입력 → 부가세 자동 10%: {page.input_value("#f-vat")}')
    t.ok(txt(page, '#f-total') == '₩1,100,000', f'합계 자동 계산: {txt(page, "#f-total")}')
    page.click('#entrySave')
    page.wait_for_selector('#entrySheet', state='hidden')
    t.ok(page.locator('#entrySheet').is_hidden(), '저장 후 바텀시트 닫힘')
    t.ok(page.locator('#toast').is_visible() and '추가' in txt(page, '#toast'), f'토스트 표시: {txt(page, "#toast")}')
    t.ok(page.evaluate('TX[2027].length') == S27['total'] + 1, '2027 원장 거래 수 152 → 153')
    first = page.eval_on_selector('#ledgerList .tx', 'e => ({id: e.dataset.id, acc: e.dataset.account, txt: e.textContent})')
    t.ok(first['id'].startswith('new-') and first['acc'] == '서비스수입' and '테스트 거래 (샘플)' in first['txt'] and '₩1,100,000' in first['txt'],
         f'새 거래가 목록 맨 위에 표시: {first}')
    t.ok('2027-12-31' in first['txt'], '새 거래 날짜 2027-12-31 표시')
    page.fill('#txSearch', '테스트 거래')
    page.wait_for_timeout(60)
    t.ok(page.locator('#ledgerList .tx').count() == 1, '검색 "테스트 거래" → 1건')
    page.click('#clearFilter') if page.locator('#clearFilter').is_visible() else None

    # 요약에 반영 (매출 +1,000,000 · 영업이익 +1,000,000 · 부가세 +100,000)
    page.click('.tab[data-tab="summary"]')
    vals2 = stat_values(page)
    t.ok(vals2[0] == '₩37,350,000' and vals2[2] == '₩3,228,500' and vals2[3] == '₩624,700', f'모의 추가 후 요약 반영: {vals2}')

    # 재무제표(재무상태표)에도 반영 — 현금·이익잉여금 +1,000,000, 균형 유지
    open_statements(page, 'bs')
    t.ok(txt(page, '#bsAssetsTotal') == '₩39,348,500', f'모의 수입 추가 후 자산 합계 +1,000,000: {txt(page, "#bsAssetsTotal")}')
    t.ok('₩16,618,500' in txt(page, '#bsSheet .bs-assets button[data-stmt-account="보통예금·현금"]'),
         '모의 수입 추가 후 보통예금·현금 +1,000,000')
    t.ok('−₩16,371,500' in txt(page, '#bsRetained'), f'모의 수입 추가 후 이익잉여금 갱신: {txt(page, "#bsRetained")}')
    t.ok('균형 일치' in txt(page, '#bsCheck') and 'bad' not in (page.get_attribute('#bsCheck', 'class') or ''),
         f'모의 추가 후에도 자산 = 부채 + 자본 유지: {txt(page, "#bsCheck")}')

    # 계정과목 뷰에도 반영 (서비스수입 12 → 13건)
    page.click('.seg-btn[data-seg="accounts"]')
    page.wait_for_selector('#seg-accounts:not([hidden])')
    meta = page.eval_on_selector('.acc-item[data-account="서비스수입"] .acc-meta', 'e => e.textContent')
    t.ok(meta.startswith('13건'), f'계정과목 뷰 서비스수입 건수 반영: {meta}')

    # ---- 2026년 전환 → 읽기 전용 잠금 ----
    print('== [3] 2026년 전환 · 읽기 전용 잠금 · 2026 재무제표 ==')
    page.select_option('#yearSelect', '2026')
    page.wait_for_timeout(100)
    t.ok(page.locator('#readonlyBadge').is_visible() and '읽기 전용' in txt(page, '#readonlyBadge'), '2026년 → 과거 자료 · 읽기 전용 배지 표시')
    t.ok('2026년' in txt(page, '#heroSub'), f'부제 2026년으로 변경: {txt(page, "#heroSub")}')
    t.ok(page.locator('#adminBadge').is_visible() and page.locator('#sampleBadge').is_visible(), '관리자·샘플 배지 유지')

    page.click('.tab[data-tab="ledger"]')
    page.wait_for_selector('#view-ledger:not([hidden])')
    t.ok(page.locator('#addTxBtn').is_disabled(), '2026년 거래 입력 버튼 disabled')
    t.ok(page.locator('#addTxBtn').get_attribute('aria-disabled') == 'true', '2026년 거래 입력 버튼 aria-disabled=true')
    t.ok('읽기 전용' in txt(page, '#addTxBtn'), f'입력 버튼 잠금 문구: {txt(page, "#addTxBtn")}')
    t.ok(page.locator('#ledgerRoNote').is_visible() and '읽기 전용' in txt(page, '#ledgerRoNote'), '읽기 전용 안내 문구 표시')
    page.evaluate("() => document.getElementById('addTxBtn').click()")
    page.wait_for_timeout(120)
    t.ok(page.locator('#entrySheet').is_hidden(), '2026년엔 입력 시트가 열리지 않음')
    t.ok('2026년' in txt(page, '#ledgerSummary') and f'{S26["total"]}건' in txt(page, '#ledgerSummary'),
         f'2026 거래내역: {txt(page, "#ledgerSummary")}')
    page.select_option('#filterAccount', '서비스수입')
    page.wait_for_timeout(60)
    rows26 = page.eval_on_selector_all('#ledgerList .tx', 'els => els.map(e => e.dataset.account)')
    t.ok(len(rows26) == S26['service'] and all(a == '서비스수입' for a in rows26), f'2026 계정과목 필터 → {len(rows26)}건')
    page.click('#clearFilter') if page.locator('#clearFilter').is_visible() else None

    page.click('.tab[data-tab="summary"]')
    vals26 = stat_values(page)
    t.ok(vals26[0] == S26['revenue'] and vals26[2] == S26['profit'], f'2026 요약 값(샘플): {vals26}')
    t.ok('is-neg' in (page.get_attribute('#stat-profit', 'class') or ''), '2026 적자 → 영업이익 카드 적자 스타일')
    check_overflow(page, '모바일 요약(2026)')

    # 2026 손익계산서 · 재무상태표
    open_statements(page, 'pl')
    t.ok(txt(page, '#plIncomeTotal') == S26['income'] and txt(page, '#plCostTotal') == S26['cost'],
         f'2026 손익계산서 수입/비용: {txt(page, "#plIncomeTotal")} / {txt(page, "#plCostTotal")}')
    t.ok('−₩19,600,000' in txt(page, '#plOperating') and 'is-neg' in (page.get_attribute('#plOperating', 'class') or ''),
         f'2026 영업이익 적자 표시: {txt(page, "#plOperating")}')
    page.click('.seg-btn[data-seg="bs"]')
    page.wait_for_selector('#seg-bs:not([hidden])')
    t.ok(txt(page, '#bsAssetsTotal') == BS26['assets'] and txt(page, '#bsLiabTotal') == BS26['liab'] and txt(page, '#bsEquityTotal') == BS26['equity'],
         f'2026 재무상태표 자산/부채/자본: {txt(page, "#bsAssetsTotal")} / {txt(page, "#bsLiabTotal")} / {txt(page, "#bsEquityTotal")}')
    t.ok(txt(page, '#bsLiabEquity') == BS26['assets'] and '균형 일치' in txt(page, '#bsCheck'), '2026 재무상태표 균형 일치')
    r26 = page.eval_on_selector('#seg-bs button[data-stmt-account="미수금"] .fs-amt', 'e => e.textContent.trim()')
    t.ok(r26 == '₩0', f'2026년 2027 신규 계정(미수금) 잔액 ₩0: {r26}')

    # 2026에서 신규 계정 클릭 → 거래내역 비어 있음
    page.click('#seg-bs button[data-stmt-account="미수금"]')
    page.wait_for_selector('#view-ledger:not([hidden])')
    t.ok(page.input_value('#filterAccount') == '미수금' and page.locator('#ledgerList .tx').count() == 0 and page.locator('#ledgerEmpty').is_visible(),
         '2026년 미수금(2027 신규) → 거래내역 0건 안내')
    page.click('#clearFilter') if page.locator('#clearFilter').is_visible() else None

    page.click('.tab[data-tab="export"]')
    page.wait_for_selector('#view-export:not([hidden])')
    t.ok('2026년' in txt(page, '#exportYearTitle'), f'2026 내보내기 제목: {txt(page, "#exportYearTitle")}')
    t.ok(page.locator('#autoBackup2026Note').is_visible() and page.locator('#autoBackupList').is_hidden(), '2026년 자동 백업 안내(2027부터 시작) 표시')
    t.ok('851-82-00587' in txt(page, '#autoBackup2026Note'), '2026 원본 팀 폴더 위치 문구 표시')

    # 2027 복귀
    page.select_option('#yearSelect', '2027')
    page.wait_for_timeout(100)
    t.ok(page.locator('#readonlyBadge').is_hidden(), '2027 복귀 → 읽기 전용 배지 숨김')
    page.click('.tab[data-tab="ledger"]')
    t.ok(page.locator('#addTxBtn').is_enabled() and page.locator('#ledgerRoNote').is_hidden(), '2027 복귀 → 거래 입력 다시 활성')
    t.ok(page.evaluate('TX[2027].length') == S27['total'] + 1, '2026 전환·복귀 후에도 모의 추가분 유지')
    check_overflow(page, '모바일 거래내역(2027)')
    ctx.close()

    # =========================================================
    # 2) 새 페이지 — 재무제표 탭: 손익계산서 · 재무상태표 · 계정과목(38)
    # =========================================================
    print('== [4] 재무제표 탭 · 손익계산서 ==')
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    page = ctx.new_page()
    attach(page)
    goto(page)
    open_statements(page, None)

    t.ok(page.locator('#tab-statements').get_attribute('aria-selected') == 'true', '재무제표 탭 aria-selected')
    seg_labels = page.eval_on_selector_all('.seg-btn', 'els => els.map(e => e.textContent.trim())')
    t.ok(seg_labels == SEGS, f'재무제표 3세그먼트 = {SEGS}: {seg_labels}')
    t.ok(page.locator('.seg-btn[data-seg="pl"]').get_attribute('aria-selected') == 'true', '재무제표 기본 세그먼트 = 손익계산서')
    t.ok(page.locator('#seg-pl').is_visible() and page.locator('#seg-bs').is_hidden() and page.locator('#seg-accounts').is_hidden(),
         '손익계산서 패널만 표시')
    t.ok('38개' in txt(page, '#statementsSub') and '2027' in txt(page, '#statementsSub'), f'재무제표 부제: {txt(page, "#statementsSub")}')

    # 손익계산서 — 수입 4 · 비용(매입·인건비 3 + 운영비 17) · 영업이익
    inc_rows = seg_rows(page, '#seg-pl .fs-section[data-section="income"] .fs-row')
    t.ok([r['name'] for r in inc_rows] == INCOME_4, f'손익계산서 수입 4개(매출·보조금·이자·잡이익): {[r["name"] for r in inc_rows]}')
    t.ok([r['amount'] for r in inc_rows] == ['₩36,350,000', '₩24,500,000', '₩67,500', '₩250,000'],
         f'수입 계정 금액: {[r["amount"] for r in inc_rows]}')
    t.ok(txt(page, '#plIncomeTotal') == S27['income'], f'수입 합계: {txt(page, "#plIncomeTotal")}')
    pur_rows = seg_rows(page, '#seg-pl .fs-row[data-stmt-account]')
    pur_rows = [r for r in pur_rows if r['name'] in PURCHASE_3]
    t.ok([r['name'] for r in pur_rows] == PURCHASE_3, f'매입·인건비 = {PURCHASE_3}: {[r["name"] for r in pur_rows]}')
    t.ok(txt(page, '#plPurchaseTotal') == S27['purchase'], f'매입·인건비 소계: {txt(page, "#plPurchaseTotal")}')
    # 운영비 17종은 접혀 있다가 펼치면 17개
    t.ok(page.locator('#opexDetails').get_attribute('open') is None, '운영비 17종은 기본 접힘')
    t.ok(txt(page, '#opexCount') == '17종' and txt(page, '#plOpexTotal') == S27['opex'],
         f'운영비 소계 17종 {S27["opex"]}: {txt(page, "#opexCount")} {txt(page, "#plOpexTotal")}')
    page.click('#opexDetails summary')
    page.wait_for_timeout(80)
    opex_rows = seg_rows(page, '#opexDetails .fs-row')
    t.ok([r['name'] for r in opex_rows] == OPEX_17, f'운영비 17종 펼침: {len(opex_rows)}개')
    t.ok(sum(num(r['amount']) for r in opex_rows) == num(S27['opex']), '운영비 17종 합 = 소계 일치')
    all_pl_names = [r['name'] for r in seg_rows(page, '#seg-pl .fs-row[data-stmt-account]')]
    t.ok(len(all_pl_names) == 24 and all_pl_names == INCOME_4 + PURCHASE_3 + OPEX_17, f'손익계산서 계정 24개(수입 4 + 비용 20): {len(all_pl_names)}')
    t.ok(txt(page, '#plCostTotal') == S27['cost'], f'비용 합계: {txt(page, "#plCostTotal")}')
    t.ok('영업이익' in txt(page, '#plOperating') and '수입 − 비용' in txt(page, '#plOperating'), '영업이익 = 수입 − 비용 라벨')
    t.ok(num(txt(page, '#plOperating strong')) == num(S27['income']) - num(S27['cost']) == num(S27['profit']),
         f'영업이익 = 수입 − 비용 = {S27["profit"]}: {txt(page, "#plOperating strong")}')
    t.ok('매출' in txt(page, '#seg-pl .fs-section[data-section="income"]'), '서비스수입에 매출 표기')
    t.ok('부가세 제외 공급가액' in txt(page, '#plSheet .table-note'), '손익계산서 금액 기준 안내')
    check_overflow(page, '모바일 손익계산서')

    # 손익계산서 24개 계정 행 → 클릭 시 거래내역 필터 연동
    pl_fail = []
    for i, name in enumerate(PL_24):
        page.click(f'#seg-pl button[data-stmt-account="{name}"]')
        page.wait_for_selector('#view-ledger:not([hidden])')
        if page.input_value('#filterAccount') != name:
            pl_fail.append(f'{name}: 필터 {page.input_value("#filterAccount")}')
        shown = page.eval_on_selector_all('#ledgerList .tx', 'els => els.map(e => e.dataset.account)')
        exp_n = page.evaluate(f"TX[2027].filter(t=>t.account==='{name}').length")
        if not shown or any(a != name for a in shown) or len(shown) != min(20, exp_n):
            pl_fail.append(f'{name}: {len(shown)}건 (기대 {min(20, exp_n)})')
        if i < len(PL_24) - 1:
            page.click('.tab[data-tab="statements"]')
            page.wait_for_selector('#seg-pl:not([hidden])')
    t.ok(not pl_fail, f'손익계산서 24개 계정 전부 클릭 → 거래내역 필터 연동 (실패: {pl_fail[:5]})')

    # 스크린샷: 운영비 접힌 상태의 손익계산서 (한 화면에 수입→비용→영업이익)
    page.click('.tab[data-tab="statements"]')
    page.wait_for_selector('#seg-pl:not([hidden])')
    page.click('#opexDetails summary')
    page.wait_for_timeout(80)
    t.ok(page.locator('#opexDetails').get_attribute('open') is None, '운영비 다시 접힘')
    op_rect = page.eval_on_selector('#plOperating', 'e => e.getBoundingClientRect().toJSON()')
    tabs_rect = page.eval_on_selector('.tabs', 'e => e.getBoundingClientRect().toJSON()')
    t.ok(op_rect['bottom'] <= tabs_rect['top'] + 1, f'모바일 손익계산서: 영업이익까지 한 화면에 표시 ({round(op_rect["bottom"])} ≤ {round(tabs_rect["top"])})')
    page.screenshot(path=os.path.join(PREVIEW, 'v02_mobile_statements_pl.png'))
    print('  saved v02_mobile_statements_pl.png')

    # ---- 재무상태표 ----
    print('== [5] 재무상태표 · 자산 = 부채 + 자본 · 출자금 = 자본 ==')
    page.click('.seg-btn[data-seg="bs"]')
    page.wait_for_selector('#seg-bs:not([hidden])')
    t.ok(page.locator('.seg-btn[data-seg="bs"]').get_attribute('aria-selected') == 'true', '재무상태표 세그먼트 선택')
    t.ok('2027-12-31' in (page.evaluate("document.querySelector('#bsSheet .fs-period').textContent") or ''), '재무상태표 기준일 2027-12-31')

    a_rows = seg_rows(page, '#seg-bs .bs-assets .fs-row')
    l_rows = seg_rows(page, '#seg-bs .bs-liab .fs-row')
    e_rows = seg_rows(page, '#seg-bs .bs-equity .fs-row[data-stmt-account]')
    t.ok([r['name'] for r in a_rows] == BS_ASSETS_6, f'자산 6개(보통예금·현금, 미수금, 재고자산, 임차보증금, 물품구입비, 비품): {[r["name"] for r in a_rows]}')
    t.ok([r['amount'] for r in a_rows] == [BS27['cash'], BS27['receivable'], BS27['inventory'], BS27['deposit'], BS27['goods'], BS27['equipment']],
         f'자산 금액: {[r["amount"] for r in a_rows]}')
    t.ok('재고성 구분' in txt(page, '#seg-bs .bs-assets button[data-stmt-account="물품구입비"]'), '물품구입비에 재고성 구분 표기')
    t.ok([r['name'] for r in l_rows] == BS_LIAB_4, f'부채 4개(미지급금, 예수금, 선수금, 대출금): {[r["name"] for r in l_rows]}')
    t.ok([r['amount'] for r in l_rows] == [BS27['payable'], BS27['withholding'], BS27['advance'], BS27['loan']],
         f'부채 금액: {[r["amount"] for r in l_rows]}')
    t.ok([r['name'] for r in e_rows] == ['출자금'], f'자본 계정 = 출자금: {[r["name"] for r in e_rows]}')
    t.ok(e_rows[0]['amount'] == BS27['capital'], f'출자금 금액: {e_rows[0]["amount"]}')
    retained_txt = txt(page, '#bsRetained')
    t.ok('이익잉여금(당기순이익)' in retained_txt and BS27['retained'] in retained_txt, f'이익잉여금(당기순이익) = {BS27["retained"]}: {retained_txt}')
    t.ok('전기이월 −₩19,600,000' in retained_txt and '당기순이익 ₩2,228,500' in retained_txt, '이익잉여금 = 전기이월 + 당기순이익 내역')

    # 출자금이 자산이 아니라 자본(순자산)에 있는지 — 화면 + 데이터
    in_equity = page.locator('#seg-bs .bs-equity button[data-stmt-account="출자금"]').count() == 1
    in_assets = page.locator('#seg-bs .bs-assets button[data-stmt-account="출자금"]').count()
    in_liab = page.locator('#seg-bs .bs-liab button[data-stmt-account="출자금"]').count()
    t.ok(in_equity and in_assets == 0 and in_liab == 0, f'출자금은 자본(순자산) 섹션에만 있음 (equity={in_equity}, assets={in_assets}, liab={in_liab})')
    acc_kind = page.evaluate("(() => { const a = ACC_BY_NAME['출자금']; return {kind: a.kind, group: a.group}; })()")
    t.ok(acc_kind == {'kind': '자본', 'group': 'equity'}, f'계정 정의상 출자금 = 자본(그룹 equity): {acc_kind}')

    # 합계 · 대차 균형
    t.ok(txt(page, '#bsAssetsTotal') == BS27['assets'] and txt(page, '#bsLiabTotal') == BS27['liab'] and txt(page, '#bsEquityTotal') == BS27['equity'],
         f'자산/부채/자본 합계: {txt(page, "#bsAssetsTotal")} / {txt(page, "#bsLiabTotal")} / {txt(page, "#bsEquityTotal")}')
    t.ok(num(txt(page, '#bsAssetsTotal')) == sum(num(r['amount']) for r in a_rows), '자산 합계 = 자산 행 6개 합')
    t.ok(num(txt(page, '#bsLiabTotal')) == sum(num(r['amount']) for r in l_rows), '부채 합계 = 부채 행 4개 합')
    t.ok(num(txt(page, '#bsEquityTotal')) == num(BS27['capital']) + num(BS27['retained']), '자본 합계 = 출자금 + 이익잉여금')
    t.ok(num(txt(page, '#bsLiabEquity')) == num(txt(page, '#bsLiabTotal')) + num(txt(page, '#bsEquityTotal')), '부채 + 자본 합계 = 부채 합계 + 자본 합계')
    t.ok(num(txt(page, '#bsLiabEquity')) == num(txt(page, '#bsAssetsTotal')),
         f'자산 = 부채 + 자본 금액 일치: {txt(page, "#bsAssetsTotal")} vs {txt(page, "#bsLiabEquity")}')
    t.ok('균형 일치' in txt(page, '#bsCheck') and '차이 ₩0' in txt(page, '#bsCheck') and 'bad' not in (page.get_attribute('#bsCheck', 'class') or ''),
         f'균형 일치 배지: {txt(page, "#bsCheck")}')
    bs_js = page.evaluate('computeBS(2027)')
    t.ok(bs_js['balanced'] and bs_js['diff'] == 0 and bs_js['assetsTotal'] == bs_js['liabilitiesAndEquity'] == bs_js['cash'] + bs_js['nonCash'],
         f'computeBS(2027) 균형: {bs_js["assetsTotal"]} = {bs_js["liabilitiesTotal"]} + {bs_js["equityTotal"]}')

    # 2027 신규 배지 (자산 4: 보통예금·현금/미수금/재고자산/비품 + 부채 3: 미지급금/예수금/선수금 = 7)
    t.ok(page.locator('#seg-bs .badge-new').count() == 7 and all(txt(page, s) == '2027 신규' for s in [
        '#seg-bs button[data-stmt-account="보통예금·현금"] .badge-new', '#seg-bs button[data-stmt-account="선수금(보조금)"] .badge-new']),
         f'재무상태표 2027 신규 배지 7개: {page.locator("#seg-bs .badge-new").count()}')
    check_overflow(page, '모바일 재무상태표')
    bs_bar = page.eval_on_selector('#bsBalanceSummary', 'e => e.getBoundingClientRect().toJSON()')
    bs_tabs = page.eval_on_selector('.tabs', 'e => e.getBoundingClientRect().toJSON()')
    t.ok(bs_bar['bottom'] <= bs_tabs['top'] + 1, f'모바일 재무상태표: 자산→부채→자본→균형 확인까지 한 화면 ({round(bs_bar["bottom"])} ≤ {round(bs_tabs["top"])})')
    page.screenshot(path=os.path.join(PREVIEW, 'v02_mobile_statements_bs.png'))
    print('  saved v02_mobile_statements_bs.png')

    # 재무상태표 11개 계정 행 → 클릭 시 거래내역 필터 연동
    bs_fail = []
    for name in BS_CLICK_11:
        page.click(f'#seg-bs button[data-stmt-account="{name}"]')
        page.wait_for_selector('#view-ledger:not([hidden])')
        if page.input_value('#filterAccount') != name:
            bs_fail.append(f'{name}: 필터 {page.input_value("#filterAccount")}')
        shown = page.eval_on_selector_all('#ledgerList .tx', 'els => els.map(e => e.dataset.account)')
        exp_n = page.evaluate(f"TX[2027].filter(t=>t.account==='{name}').length")
        if not shown or any(a != name for a in shown) or len(shown) != min(20, exp_n):
            bs_fail.append(f'{name}: {len(shown)}건 (기대 {min(20, exp_n)})')
        page.click('.tab[data-tab="statements"]')
        page.wait_for_selector('#seg-bs:not([hidden])')
    t.ok(not bs_fail, f'재무상태표 11개 계정 전부 클릭 → 거래내역 필터 연동 (실패: {bs_fail[:5]})')

    # ---- 계정과목(전체) 세그먼트: 38개 ----
    print('== [6] 계정과목(전체) 38개 · 38개 전부 클릭 필터 ==')
    page.click('.seg-btn[data-seg="accounts"]')
    page.wait_for_selector('#seg-accounts:not([hidden])')
    page.wait_for_selector('#accountsHome:not([hidden])')

    t.ok(page.locator('.acc-item').count() == 38, f'계정과목 38개 표시 (실제 {page.locator(".acc-item").count()})')
    t.ok('38개' in txt(page, '#accountsIntro'), f'계정과목 안내 38개 문구: {txt(page, "#accountsIntro")[:40]}')
    groups = page.eval_on_selector_all('.acc-group', """els => els.map(g => ({
        id: g.dataset.group,
        title: g.querySelector('.group-head h3').textContent.trim(),
        count: g.querySelector('.group-head .count').textContent.trim(),
        names: [...g.querySelectorAll('.acc-item')].map(b => b.dataset.account)
    }))""")
    t.ok([(g['id'], g['title'], g['names']) for g in groups] == EXPECTED_GROUPS, '38개 계정과목 묶음·순서·이름 = 2026 31개 + 2027 신규 7개')
    t.ok([g['count'] for g in groups] == ['1', '4', '3', '17', '2', '6', '4', '1'], f'묶음별 개수 1/4/3/17/2/6/4/1: {[g["count"] for g in groups]}')
    flat = [n for g in groups for n in g['names']]
    t.ok(flat == ALL_38, '38개 이름 전체 일치')
    t.ok(all(n in flat for n in ORIG_31), '기존 2026 31개 시트 이름 100% 보존')
    t.ok('출자금' not in groups[5]['names'] and '출자금' in groups[7]['names'], '계정과목에서도 출자금은 자산이 아닌 자본 묶음')

    new_items = page.eval_on_selector_all('.acc-item[data-new="1"]', 'els => els.map(e => e.dataset.account)')
    t.ok(new_items == NEW_7, f'2027 신규 배지 계정 7개: {new_items}')
    t.ok(page.locator('.acc-item .badge-new').count() == 7, f'계정과목 카드 2027 신규 배지 7개: {page.locator(".acc-item .badge-new").count()}')
    t.ok(all(txt(page, f'.acc-item[data-account="{n}"] .badge-new') == '2027 신규' for n in NEW_7), '신규 7개 카드마다 "2027 신규" 배지 문구')
    t.ok(page.locator('.acc-item[data-account="서비스수입"] .badge-new').count() == 0, '기존 계정엔 2027 신규 배지 없음')

    # 계정과목 뷰 금액 = 합계(부가세 포함)
    acc_sum = page.evaluate("TX[2027].filter(t=>t.account==='서비스수입').reduce((a,t)=>a+t.total,0)")
    acc_meta = page.eval_on_selector('.acc-item[data-account="서비스수입"] .acc-meta b', 'e => e.textContent')
    t.ok(acc_meta == f"₩{acc_sum:,}", f'계정과목 카드 금액 = 해당 과목 합계: {acc_meta}')

    check_overflow(page, '모바일 계정과목(38)')
    page.screenshot(path=os.path.join(PREVIEW, 'proto_finance_mobile_accounts.png'))
    print('  saved proto_finance_mobile_accounts.png')

    # 38개 전부 클릭 → 상세 필터 검증
    detail_fail = []
    for name in ALL_38:
        page.click(f'.acc-item[data-account="{name}"]')
        page.wait_for_selector('#accountDetail:not([hidden])')
        title = txt(page, '#accountDetailTitle')
        if title != name:
            detail_fail.append(f'{name}: title={title}')
        if name == '예산현황':
            if page.locator('#accountDetailBody .budget-table').count() != 1:
                detail_fail.append('예산현황: budget-table 없음')
            if page.locator('#accountDetailBody .budget-table tbody tr').count() != 4:
                detail_fail.append('예산현황: 예산 행 4개 아님')
            if page.locator('#accountToLedger').is_visible():
                detail_fail.append('예산현황: 거래내역 보기 버튼이 보임')
            if '예산' not in txt(page, '#accountDetailMeta'):
                detail_fail.append('예산현황: meta 문구 없음')
        else:
            rows = page.eval_on_selector_all('#accountDetailList .tx', 'els => els.map(e => ({a: e.dataset.account, t: e.textContent}))')
            if not rows:
                detail_fail.append(f'{name}: 내역 0건')
            if any(r['a'] != name for r in rows):
                detail_fail.append(f'{name}: 다른 과목 섞임')
            exp_n = page.evaluate(f"TX[2027].filter(t=>t.account==='{name}').length")
            if len(rows) != exp_n:
                detail_fail.append(f'{name}: 건수 {len(rows)} != {exp_n}')
            exp_sum = page.evaluate(f"TX[2027].filter(t=>t.account==='{name}').reduce((a,t)=>a+t.total,0)")
            total_txt = txt(page, '#accountDetailTotal')
            if total_txt != f"₩{exp_sum:,}":
                detail_fail.append(f'{name}: 합계 {total_txt} != ₩{exp_sum:,}')
            if not page.locator('#accountToLedger').is_visible():
                detail_fail.append(f'{name}: 거래내역 보기 버튼 없음')
        page.click('#accountBack')
        page.wait_for_selector('#accountsHome:not([hidden])')
    t.ok(not detail_fail, f'38개 계정과목 전부 클릭 → 해당 과목 내역만 필터 (실패: {detail_fail[:6]})')

    # 자산·부채·자본 계정 상세에는 재무상태표 잔액도 표시
    page.click('.acc-item[data-account="보통예금·현금"]')
    page.wait_for_selector('#accountDetail:not([hidden])')
    m = txt(page, '#accountDetailMeta')
    t.ok(f'재무상태표 잔액 {BS27["cash"]}' in m, f'보통예금·현금 상세에 재무상태표 잔액 표시: {m}')
    page.click('#accountBack')
    page.wait_for_selector('#accountsHome:not([hidden])')
    page.click('.acc-item[data-account="출자금"]')
    page.wait_for_selector('#accountDetail:not([hidden])')
    m2 = txt(page, '#accountDetailMeta')
    t.ok(f'재무상태표 잔액 {BS27["capital"]}' in m2, f'출자금 상세에 자본 잔액 표시: {m2}')
    page.click('#accountBack')
    page.wait_for_selector('#accountsHome:not([hidden])')

    # 상세 → 거래내역에서 보기 (필터 연동)
    page.click('.acc-item[data-account="복리후생비"]')
    page.wait_for_selector('#accountDetail:not([hidden])')
    page.click('#accountToLedger')
    page.wait_for_selector('#view-ledger:not([hidden])')
    t.ok(page.input_value('#filterAccount') == '복리후생비', '계정과목 상세 → 거래내역 필터 연동')
    rows = page.eval_on_selector_all('#ledgerList .tx', 'els => els.map(e => e.dataset.account)')
    t.ok(len(rows) == 4 and all(a == '복리후생비' for a in rows), f'복리후생비 필터 4건: {len(rows)}')
    check_overflow(page, '모바일 거래내역(복리후생비 필터)')
    ctx.close()

    # =========================================================
    # 3) 새 페이지 — 내보내기 탭 (2중 백업 · 계정 분리 · 부가세)
    # =========================================================
    print('== [7] 내보내기 탭 · 2중 누적 백업 · 관리자 계정 표기 ==')
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    page = ctx.new_page()
    attach(page)
    goto(page)
    page.click('.tab[data-tab="export"]')
    page.wait_for_selector('#view-export:not([hidden])')

    sm = txt(page, '#storageMap')
    t.ok(sm.count('himiki@haebollag.com') == 2 and sm.count('admin@haebollag.com') == 1, '보관 위치: 원본/백업#1 himiki · 백업#2 admin 계정 분리 표시')
    t.ok('내 드라이브/[해볼락 재무 원장]/' in sm, '원본 경로 = himiki 내 드라이브/[해볼락 재무 원장]/')
    t.ok('내 드라이브/[해볼락 재무 원장]/백업/2027/' in sm, '백업 #1 경로 = himiki …/백업/2027/')
    t.ok('내 드라이브/[해볼락 재무 백업]/2027/' in sm, '백업 #2 경로 = admin 내 드라이브/[해볼락 재무 백업]/2027/')
    t.ok('Pull' in sm or 'Pull' in txt(page, '.store-row:nth-child(3)'), '백업 #2 단방향 Pull 성격 표시')

    bul = txt(page, '#view-export')
    t.ok('YYYY년_해볼락_재무원장_백업_YYYY-MM-DD.xlsx' in bul, '파일명 규칙 명시')
    t.ok('덮어쓰기' in bul and '_v2' in bul, '덮어쓰기 금지 · _v2 회피 안내')
    t.ok('매월 말일 자동 누적 백업 (덮어쓰기 없음)' in bul, '월말 자동 누적 백업 제목')
    t.ok('admin@haebollag.com' in bul and '읽기만' in bul, 'admin Pull 읽기 전용 설명')
    t.ok('himiki@haebollag.com' in bul and '백승열 · 주 관리자' in bul, '내보내기 안내에 주 관리자 himiki@haebollag.com (백승열 · 주 관리자) 표기')
    t.ok('admin@haebollag.com' in bul and '백업 #2' in bul, '내보내기 안내에 백업 #2 admin@haebollag.com 유지')
    t.ok('샘플 체험 모드' in bul and 'Google 시트 연결 대기' in bul, '내보내기 안내에 샘플 체험 모드 · Google 시트 연결 대기 표기')

    items = page.eval_on_selector_all('#autoBackupList li', 'els => els.map(e => ({d: e.dataset.backupDate, t: e.textContent}))')
    t.ok(len(items) == 12, f'말일 자동 백업 미리보기 12개: {len(items)}')
    t.ok(items[0]['d'] == '2027-01-31' and '2027년_해볼락_재무원장_백업_2027-01-31.xlsx' in items[0]['t'], f'첫 백업 파일명: {items[0]["t"][:50]}')
    t.ok(items[1]['d'] == '2027-02-28' and '2027년_해볼락_재무원장_백업_2027-02-28.xlsx' in items[1]['t'], '2월 말 백업 파일명 2027-02-28')
    t.ok(items[-1]['d'] == '2027-12-31', '마지막 백업 2027-12-31')
    t.ok(all('#1 himiki' in i['t'] and '#2 admin' in i['t'] for i in items), '모든 백업 행에 #1 himiki · #2 admin 표시')

    # 부가세 집계 표 (매출세액 합계 3,635,000 · 예상 납부 524,700)
    trs = page.eval_on_selector_all('#vatTable tbody tr', """els => els.map(tr => [...tr.children].map(c => c.textContent.trim()))""")
    t.ok(len(trs) == 3 and trs[0][0].startswith('1기') and trs[1][0].startswith('2기') and trs[2][0] == '합계', f'부가세 표 1기/2기/합계: {[r[0] for r in trs]}')
    ok_calc = all(num(r[3]) == num(r[1]) - num(r[2]) for r in trs)
    t.ok(ok_calc and num(trs[2][1]) == num(trs[0][1]) + num(trs[1][1]) and num(trs[2][1]) == 3635000,
         f'부가세 집계 계산 일치 (매출세액 합계 ₩3,635,000): {trs}')
    t.ok(num(trs[2][3]) == 524700, f'부가세 예상 납부 합계 = ₩524,700: {trs[2][3]}')
    vat_js = page.evaluate('computeStats(2027).vatDue')
    t.ok(vat_js == 524700, f'요약 부가세 = 부가세 표 합계 ({vat_js})')

    # 모의 xlsx 내보내기
    page.click('#btnExportXlsx')
    page.wait_for_timeout(80)
    bl = page.eval_on_selector_all('#backupList li', 'els => els.map(e => e.textContent)')
    t.ok(len(bl) == 1 and '.xlsx' in bl[0] and '모의' in bl[0] and '2027년_해볼락_재무원장_내보내기_' in bl[0], f'모의 내보내기 목록 추가: {bl}')
    t.ok(page.locator('#toast').is_visible() and '모의' in txt(page, '#toast'), '모의 내보내기 토스트')

    sec = txt(page, '.security-card')
    t.ok('2단계 인증' in sec and '0바이트' in sec and '읽기 전용' in sec and 'Pull' in sec and '851-82-00587' in sec,
         '보안 안내 문구(2FA · 0바이트 · 읽기 전용 · Pull · 2026 원본 경로)')
    t.ok('관리자는 himiki@haebollag.com (백승열 · 주 관리자)' in sec and 'admin@haebollag.com' in sec and '백업 #2' in sec,
         '보안 안내에 주 관리자 himiki@haebollag.com (백승열 · 주 관리자) · 백업 #2 admin@haebollag.com 반영')
    check_overflow(page, '모바일 내보내기')
    ctx.close()

    # =========================================================
    # 4) PC 1280×800 — 요약 · 재무제표(손익계산서/재무상태표) · 계정과목 4열 · 넘침 0
    # =========================================================
    print('== [8] PC 1280×800 ==')
    ctx = browser.new_context(viewport={'width': 1280, 'height': 800})
    page = ctx.new_page()
    attach(page)
    goto(page)

    cards = page.eval_on_selector_all('.stat', 'els => els.map(e => e.getBoundingClientRect().toJSON())')
    tops = [round(c['top']) for c in cards]
    lefts = [round(c['left']) for c in cards]
    t.ok(len(cards) == 4 and max(tops) - min(tops) <= 2 and len(set(lefts)) == 4 and lefts == sorted(lefts),
         f'PC 요약 카드 4장 한 줄 배치: tops={tops} lefts={lefts}')
    t.ok(all(c['width'] > 200 for c in cards), f'PC 카드 폭: {[round(c["width"]) for c in cards]}')

    tabpos = page.evaluate("getComputedStyle(document.querySelector('.tabs')).position")
    tabs_rect = page.eval_on_selector_all('.tab', 'els => els.map(e => e.getBoundingClientRect().toJSON())')
    ttops = [round(r['top']) for r in tabs_rect]
    t.ok(tabpos == 'static' and max(ttops) - min(ttops) <= 2, f'PC 탭 가로 배치(position={tabpos}, tops={ttops})')

    cg = page.eval_on_selector('.chart-card', 'e => e.getBoundingClientRect().toJSON()')
    rg = page.eval_on_selector('.recent-card', 'e => e.getBoundingClientRect().toJSON()')
    t.ok(abs(cg['top'] - rg['top']) <= 2 and rg['left'] > cg['right'] - 2, 'PC 요약: 월별 그래프 | 최근 거래 2열')
    t.ok(cg['width'] > rg['width'], f'PC 그래프 카드가 더 넓음: {round(cg["width"])} vs {round(rg["width"])}')
    check_overflow(page, 'PC 요약')
    page.screenshot(path=os.path.join(PREVIEW, 'proto_finance_desktop.png'))
    print('  saved proto_finance_desktop.png')

    # PC 재무제표 — 손익계산서
    open_statements(page, 'pl')
    check_overflow(page, 'PC 손익계산서')
    # PC 재무제표 — 재무상태표 (자산 | 부채·자본 2열)
    page.click('.seg-btn[data-seg="bs"]')
    page.wait_for_selector('#seg-bs:not([hidden])')
    a_rect = page.eval_on_selector('#seg-bs .bs-assets', 'e => e.getBoundingClientRect().toJSON()')
    l_rect = page.eval_on_selector('#seg-bs .bs-liab', 'e => e.getBoundingClientRect().toJSON()')
    eq_rect = page.eval_on_selector('#seg-bs .bs-equity', 'e => e.getBoundingClientRect().toJSON()')
    t.ok(abs(a_rect['top'] - l_rect['top']) <= 2 and l_rect['left'] > a_rect['right'] - 2, 'PC 재무상태표: 자산 | 부채·자본 2열')
    t.ok(eq_rect['top'] > l_rect['bottom'] - 2 and abs(eq_rect['left'] - l_rect['left']) <= 2, 'PC 재무상태표: 부채 아래 자본')
    t.ok(txt(page, '#bsLiabEquity') == BS27['assets'] and '균형 일치' in txt(page, '#bsCheck'), 'PC 재무상태표 균형 일치')
    check_overflow(page, 'PC 재무상태표')
    bar_rect = page.eval_on_selector('#bsBalanceSummary', 'e => e.getBoundingClientRect().toJSON()')
    t.ok(bar_rect['bottom'] <= 800, f'PC 1280×800: 재무상태표 균형 확인까지 한 화면 (bottom={round(bar_rect["bottom"])})')
    page.screenshot(path=os.path.join(PREVIEW, 'v02_desktop_statements.png'))
    print('  saved v02_desktop_statements.png')

    # PC 계정과목 4열
    page.click('.seg-btn[data-seg="accounts"]')
    page.wait_for_selector('#seg-accounts:not([hidden])')
    acc_lefts = page.eval_on_selector_all('.acc-group[data-group="opex"] .acc-item', 'els => els.slice(0,4).map(e => Math.round(e.getBoundingClientRect().left))')
    t.ok(len(set(acc_lefts)) == 4, f'PC 계정과목 4열 배치: {acc_lefts}')
    check_overflow(page, 'PC 계정과목')
    page.click('.tab[data-tab="ledger"]')
    page.wait_for_selector('#view-ledger:not([hidden])')
    t.ok(page.locator('#ledgerList .tx').count() == 20, 'PC 거래내역 20건')
    check_overflow(page, 'PC 거래내역')
    page.click('.tab[data-tab="export"]')
    page.wait_for_selector('#view-export:not([hidden])')
    check_overflow(page, 'PC 내보내기')
    ctx.close()

    # =========================================================
    # 5) 다크 모드 스모크 (넘침 0 · 오류 0)
    # =========================================================
    print('== [9] 다크 모드 스모크 ==')
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark')
    page = ctx.new_page()
    attach(page)
    goto(page)
    check_overflow(page, '모바일 다크 요약')
    open_statements(page, 'pl')
    check_overflow(page, '모바일 다크 손익계산서')
    page.click('.seg-btn[data-seg="bs"]')
    page.wait_for_selector('#seg-bs:not([hidden])')
    check_overflow(page, '모바일 다크 재무상태표')
    page.click('.seg-btn[data-seg="accounts"]')
    page.wait_for_selector('#seg-accounts:not([hidden])')
    check_overflow(page, '모바일 다크 계정과목')
    page.click('.tab[data-tab="export"]')
    page.wait_for_selector('#view-export:not([hidden])')
    check_overflow(page, '모바일 다크 내보내기')
    ctx.close()

    # =========================================================
    # 6) PWA — manifest · 아이콘 7종 · 서비스워커 · 홈 화면에 추가 2컷 안내
    # =========================================================
    print('== [10] PWA · manifest · 아이콘 · SW · 홈 화면에 추가 ==')
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    page = ctx.new_page()
    attach(page)
    goto(page)

    head = page.eval_on_selector('head', 'e => e.innerHTML')
    t.ok('<link rel="manifest" href="/manifest.json?v=1">' in head, 'head manifest 링크')
    for href in ['/favicon.ico?v=1', '/favicon-32.png?v=1', '/favicon-16.png?v=1', '/apple-touch-icon.png?v=1']:
        t.ok(f'href="{href}"' in head, f'head 아이콘 링크 {href}')
    t.ok('name="apple-mobile-web-app-capable" content="yes"' in head, 'apple-mobile-web-app-capable')
    t.ok('name="apple-mobile-web-app-title" content="해볼락 재무"' in head, 'apple-mobile-web-app-title = 해볼락 재무')
    t.ok('data:image/svg+xml' not in head, '옛 인라인 data SVG 파비콘 제거')

    man = page.evaluate("() => fetch('/manifest.json?v=1').then(r => r.json())")
    t.ok(man.get('name') == '해볼락 재무' and man.get('short_name') == '해볼락 재무', f"manifest name: {man.get('name')} / {man.get('short_name')}")
    t.ok(man.get('display') == 'standalone' and man.get('start_url') == '/' and man.get('scope') == '/' and man.get('lang') == 'ko',
         'manifest display/start_url/scope/lang')
    t.ok(man.get('theme_color') == '#4f7459' and man.get('background_color') == '#f6efe2', 'manifest theme/background 색')
    icons = [(i.get('src'), i.get('sizes'), i.get('purpose')) for i in man.get('icons', [])]
    t.ok(icons == [('/icon-192.png?v=1', '192x192', 'any'), ('/icon-512.png?v=1', '512x512', 'any'), ('/icon-maskable-512.png?v=1', '512x512', 'maskable')],
         f'manifest 아이콘 3종: {icons}')

    icon_specs = [('/icon-192.png', 192), ('/icon-512.png', 512), ('/icon-maskable-512.png', 512),
                  ('/apple-touch-icon.png', 180), ('/favicon-32.png', 32), ('/favicon-16.png', 16)]
    icon_dims = page.evaluate("""async (paths) => {
        const out = {};
        for (const p of paths) {
            const res = await fetch(p);
            const blob = await res.blob();
            let dims = null;
            try { const bmp = await createImageBitmap(blob); dims = [bmp.width, bmp.height]; } catch (e) {}
            out[p] = { status: res.status, type: res.headers.get('content-type'), len: blob.size, dims };
        }
        return out;
    }""", [p for p, _ in icon_specs])
    for p, size in icon_specs:
        d = icon_dims[p]
        t.ok(d['status'] == 200 and d['type'] == 'image/png' and d['len'] > 100 and d['dims'] == [size, size],
             f'아이콘 {p} 200 image/png {size}×{size}: {d}')
    ico = page.evaluate("() => fetch('/favicon.ico').then(async r => ({status: r.status, type: r.headers.get('content-type'), len: (await r.arrayBuffer()).byteLength}))")
    t.ok(ico['status'] == 200 and ico['len'] > 1000, f'favicon.ico 200: {ico}')

    # 서비스워커 등록·활성·제어 + 캐시 셸
    page.wait_for_function("() => navigator.serviceWorker && navigator.serviceWorker.ready.then(r => !!r.active)", timeout=15000)
    sw = page.evaluate("""async () => {
        const reg = await navigator.serviceWorker.ready;
        const keys = await caches.keys();
        const name = keys.find(k => k.startsWith('haebollag-finance')) || '';
        const cache = name ? await caches.open(name) : null;
        const reqs = cache ? await cache.keys() : [];
        return { scope: reg.scope, active: !!(reg.active && reg.active.state === 'activated'), keys, name,
                 cached: reqs.map(r => new URL(r.url).pathname) };
    }""")
    t.ok(sw['active'] and sw['scope'] == BASE + '/', f'서비스워커 activated · scope {BASE}/: {sw["scope"]}')
    t.ok('haebollag-finance-v1' in sw['keys'], f'캐시 이름 haebollag-finance-v1: {sw["keys"]}')
    t.ok('/index.html' in sw['cached'] and '/manifest.json' in sw['cached'] and '/icon-192.png' in sw['cached'],
         f'SW 셸 캐시(index·manifest·icon): {sw["cached"][:6]}')
    page.reload(wait_until='networkidle')
    page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=15000)
    t.ok(page.evaluate("() => !!navigator.serviceWorker.controller"), 'reload 후 페이지가 SW 제어 중')
    goto(page)

    # 홈 화면에 추가 버튼 + 2컷 안내 (기본 = PC UA)
    t.ok(page.locator('#installBtn').is_visible() and '홈 화면에 추가' in txt(page, '#installBtn'), '홈 화면에 추가 버튼 표시(비standalone)')
    page.click('#installBtn')
    page.wait_for_selector('#installGuide:not([hidden])')
    t.ok(page.locator('#installGuide').is_visible(), '홈 화면에 추가 안내 시트 열림')
    t.ok(txt(page, '#ig-title') == '홈 화면에 추가해서 앱처럼 쓰기', f'안내 제목: {txt(page, "#ig-title")}')
    t.ok('PC 브라우저' in txt(page, '#ig-lead') and len(txt(page, '#ig-step1')) > 4 and len(txt(page, '#ig-step2')) > 4, 'PC UA 2컷 안내 문구 채움')
    t.ok(page.locator('.ig-steps li').count() == 2, '홈 화면에 추가 안내 2단계')
    check_overflow(page, '모바일 홈 화면에 추가 안내')
    page.click('.ig-ok')
    t.ok(page.locator('#installGuide').is_hidden(), '확인했어요 → 안내 시트 닫힘')
    page.click('#installBtn')
    page.wait_for_selector('#installGuide:not([hidden])')
    page.click('#ig-never')
    t.ok(page.locator('#installGuide').is_hidden() and page.locator('#installBtn').is_hidden(), '다시 보지 않기 → 안내 시트·버튼 숨김')
    page.reload(wait_until='networkidle')
    page.wait_for_function("() => document.querySelectorAll('#recentList .tx').length === 5")
    t.ok(page.locator('#installBtn').is_hidden(), '다시 보지 않기 유지(새로고침 후 버튼 숨김)')
    ctx.close()

    # iOS Safari 2컷 안내
    IOS_UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1'
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, user_agent=IOS_UA)
    page = ctx.new_page()
    attach(page)
    goto(page)
    t.ok(page.locator('#installBtn').is_visible(), 'iOS Safari: 홈 화면에 추가 버튼 표시')
    page.click('#installBtn')
    page.wait_for_selector('#installGuide:not([hidden])')
    t.ok('아이폰 사파리' in txt(page, '#ig-lead'), f'iOS 안내 lead: {txt(page, "#ig-lead")}')
    t.ok('공유' in txt(page, '#ig-step1') and '홈 화면에 추가' in txt(page, '#ig-step2'),
         f'iOS 2컷: {txt(page, "#ig-step1")} / {txt(page, "#ig-step2")}')
    check_overflow(page, 'iOS 홈 화면에 추가 안내')
    page.screenshot(path=os.path.join(PREVIEW, 'pwa_install_ios_390x844.png'))
    print('  saved pwa_install_ios_390x844.png')
    ctx.close()

    # Android Chrome 2컷 안내 + beforeinstallprompt 1탭 설치
    ANDROID_UA = 'Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36'
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, user_agent=ANDROID_UA)
    page = ctx.new_page()
    attach(page)
    goto(page)
    t.ok(page.locator('#installBtn').is_visible(), 'Android: 홈 화면에 추가 버튼 표시')
    page.click('#installBtn')
    page.wait_for_selector('#installGuide:not([hidden])')
    t.ok('안드로이드 크롬' in txt(page, '#ig-lead'), f'Android 안내 lead: {txt(page, "#ig-lead")}')
    t.ok('⋮' in txt(page, '#ig-step1') and '앱 설치' in txt(page, '#ig-step2'),
         f'Android 2컷: {txt(page, "#ig-step1")} / {txt(page, "#ig-step2")}')
    check_overflow(page, 'Android 홈 화면에 추가 안내')
    page.screenshot(path=os.path.join(PREVIEW, 'pwa_install_android_390x844.png'))
    print('  saved pwa_install_android_390x844.png')
    page.click('.ig-ok')
    page.evaluate("""() => {
        window.__prompted = false;
        const e = new Event('beforeinstallprompt');
        e.prompt = () => { window.__prompted = true; return Promise.resolve(); };
        e.userChoice = Promise.resolve({ outcome: 'accepted' });
        window.dispatchEvent(e);
    }""")
    page.wait_for_timeout(50)
    t.ok(page.locator('#installBtn').is_visible(), 'beforeinstallprompt 후 버튼 표시')
    page.click('#installBtn')
    page.wait_for_timeout(100)
    t.ok(page.evaluate('() => window.__prompted === true'), 'beforeinstallprompt 있으면 클릭 1번으로 설치 prompt 호출')
    t.ok(page.locator('#installBtn').is_hidden(), '설치 수락(appinstalled/outcome accepted) → 버튼 숨김')
    ctx.close()

    browser.close()

srv.shutdown()

# =========================================================
# 최종 확인
# =========================================================
print()
t.ok(len(console_errors) == 0, f'콘솔 오류 0 (실제 {len(console_errors)}): {console_errors[:3]}')
t.ok(len(page_errors) == 0, f'페이지 오류 0 (실제 {len(page_errors)}): {page_errors[:3]}')
t.ok(len(external_reqs) == 0, f'외부 네트워크 요청 0 (완전 로컬): {external_reqs[:3]}')

for fn in SHOTS:
    p = os.path.join(PREVIEW, fn)
    t.ok(os.path.exists(p) and os.path.getsize(p) > 10000, f'스크린샷 존재: {fn}')

print(f'\n=== RESULT: {t.p} PASS / {t.f} FAIL ===')
if t.fails:
    print('FAILS:')
    for f in t.fails:
        print(' -', f)
    sys.exit(1)
