#!/usr/bin/env python3
"""해볼락 재무 로컬 검증 (실서비스 `/api` 모드) — 로컬 HTTP 서버 + 모의 /api + Playwright.

- 관리자 himiki@ 로그인 시 실서비스 연결(me · getOptions · getSummary · listEntries · listLog)
- 거래 입력(createEntry) · 수정(updateEntry) · 삭제(deleteEntry) · 검색/필터
- 손익계산서 · 재무상태표 · 계정과목 38개 · 예산현황(집계_* 그리드 파싱)
- 내보내기: 부가세 집계 · 변경로그 · CSV 다운로드
- 비권한 계정 admin@ → FORBIDDEN 접근 권한 없음 화면 · 네트워크 오류 → 다시 시도
"""
import json, os, sys, threading, functools
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright

ROOT = '/workspace/haebollag-finance'
sys.path.insert(0, os.path.join(ROOT, 'test'))
from mock_finance_api import MockFinanceApi, YEAR, ACCOUNTS, KINDS, METHODS

PORT = 8213
BASE = f'http://127.0.0.1:{PORT}'
PREVIEW = os.path.join(ROOT, 'preview')
os.makedirs(PREVIEW, exist_ok=True)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    h = functools.partial(Quiet, directory=ROOT)
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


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


def make_route(mock, state):
    def handler(route):
        req = route.request
        if state.get('abort'):
            route.abort()
            return
        try:
            body = json.loads(req.post_data or '{}')
        except Exception:
            body = {}
        status, obj = mock.handle(body)
        route.fulfill(status=status, headers={'content-type': 'application/json; charset=utf-8'},
                      body=json.dumps(obj, ensure_ascii=False))
    return handler


def wait_ready(page):
    page.wait_for_function(
        "() => (document.getElementById('modeTag').textContent.indexOf('실서비스') >= 0) || !document.getElementById('gate').hidden || document.getElementById('liveNote').className === 'sample-note'",
        timeout=10000)


def last_req(mock, action):
    for a, p in reversed(mock.requests):
        if a == action:
            return p
    return None


def row_texts(page, sel):
    return [x.replace('\n', ' | ') for x in page.locator(sel).all_inner_texts()]


srv = serve()

# ── 정적 검사 ────────────────────────────────────────────────
html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
sw = open(os.path.join(ROOT, 'sw.js'), encoding='utf-8').read()
headers = open(os.path.join(ROOT, '_headers'), encoding='utf-8').read()
worker = open(os.path.join(ROOT, '_worker.js'), encoding='utf-8').read()
proxy = open(os.path.join(ROOT, 'cloudflare', 'proxy-function.js'), encoding='utf-8').read()
routes = open(os.path.join(ROOT, '_routes.json'), encoding='utf-8').read()

print('== [0] 정적 파일 · 워커 보존 ==')
t.ok('샘플' not in html and 'SAMPLE' not in html, 'index.html: 샘플 체험 모드 잔재 0')
t.ok("const API_URL = '/api'" in html and 'apiCall(' in html, 'index.html: /api 호출')
t.ok('createEntry' in html and 'updateEntry' in html and 'deleteEntry' in html, 'index.html: create/update/deleteEntry 연결')
t.ok('getOptions' in html and 'getSummary' in html and 'listEntries' in html and 'listLog' in html, 'index.html: 읽기 action 연결')
t.ok("haebollag-finance-v2" in sw and "url.pathname === '/api'" in sw, 'sw.js: 캐시 v2 · /api 제외')
t.ok("connect-src 'self'" in headers, "_headers: CSP connect-src 'self'")
t.ok(worker.startswith(proxy) and 'onRequestPost' in worker and 'export default' in worker and 'env.ASSETS.fetch' in worker, '_worker.js: 프록시 소스 + Advanced Mode 진입점')
t.ok(json.loads(routes) == {'version': 1, 'include': ['/api', '/api/*'], 'exclude': []}, '_routes.json: /api · /api/*')
t.ok('modeTag' in html and 'adminBadge' in html and 'liveNote' in html, 'index.html: 실서비스 상태 배지들')

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    console_errors, page_errors = [], []

    mock = MockFinanceApi(email='himiki@haebollag.com')
    rstate = {'abort': False}
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='light', accept_downloads=True)
    page = ctx.new_page()
    page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: page_errors.append(str(e)))
    page.on('dialog', lambda d: d.accept())
    page.route('**/api', make_route(mock, rstate))

    # ── S1. 첫 로드 (빈 원장 0건) ────────────────────────────
    print('== [1] 첫 로드 · 빈 원장 ==')
    page.goto(BASE + '/', wait_until='domcontentloaded')
    wait_ready(page)
    t.ok(mock.calls[:5] == ['me', 'getOptions', 'getSummary', 'listEntries', 'listLog'], '첫 로드 호출 순서 ' + str(mock.calls[:5]))
    t.ok(page.inner_text('#modeTag').strip() == '실서비스 연결 · 2027 원장', '모드 태그: ' + page.inner_text('#modeTag'))
    t.ok('백승열' in page.inner_text('#adminBadge') and 'himiki@haebollag.com' in page.inner_text('#adminBadge'), '계정 배지: ' + page.inner_text('#adminBadge'))
    t.ok('실서비스' in page.inner_text('#liveBadge'), '실서비스 배지')
    note = page.inner_text('#liveNote')
    t.ok('2027년 해볼락 재무원장' in note and '연결돼 있어요' in note, '연결 안내 문구: ' + note[:80])
    t.ok('2027년 해볼락 재무원장' in page.inner_text('#heroSub'), 'heroSub')
    st = page.inner_text('.stats')
    t.ok('₩0' in st and '매출' in st and '영업이익' in st and '부가세' in st, '요약 카드 4개 (₩0)')
    t.ok(page.locator('#chart .m-group').count() == 12, '월별 막대 12개월')
    t.ok(page.inner_text('#recentCount').strip() == '0건', '최근 거래 0건')
    t.ok('아직 거래가 없어요' in page.inner_text('#recentList'), '최근 거래 빈 상태 문구')
    page.screenshot(path=os.path.join(PREVIEW, 'local_01_empty_mobile.png'))

    # 거래내역 탭 (0건)
    page.click('#tab-ledger')
    t.ok('전체 0건' in page.inner_text('#ledgerSummary'), '거래내역 요약 전체 0건')
    t.ok('아직 등록된 거래가 없어요' in page.inner_text('#ledgerList'), '거래내역 빈 상태 문구')
    t.ok(page.locator('#ledgerMore').is_hidden(), '거래내역 더보기 숨김')
    fa = page.locator('#filterAccount option').all_inner_texts()
    t.ok(len(fa) == 1 + len(ACCOUNTS), '계정과목 필터 옵션 1(전체)+37 = 38 ' + str(len(fa)))
    fk = page.locator('#filterKind option').all_inner_texts()
    t.ok(len(fk) == 1 + len(KINDS), '구분 필터 옵션 1+6 ' + str(len(fk)))

    # 재무제표 탭 (0건)
    page.click('#tab-statements')
    t.ok('38개' in page.inner_text('#statementsSub'), '재무제표 부제 38개')
    pl_rows = page.locator('#seg-pl .fs-row.acc-row').count()
    t.ok(pl_rows == 24, '손익계산서 계정 행 24 (수입 4 + 비용 20) ' + str(pl_rows))
    t.ok(page.inner_text('#plIncomeTotal') == '₩0' and page.inner_text('#plCostTotal') == '₩0' and '₩0' in page.inner_text('#plOperating'), '손익계산서 합계 ₩0')
    t.ok('17종' in page.inner_text('#opexDetails summary'), '운영비 17종')
    page.click('#segbtn-bs')
    t.ok(page.locator('#seg-bs .fs-row.acc-row').count() == 11, '재무상태표 계정 행 11 (자산 6+부채 4+출자금 1) ' + str(page.locator('#seg-bs .fs-row.acc-row').count()))
    t.ok('✓' in page.inner_text('#bsCheck'), '빈 원장 대차 균형 ✓ ' + page.inner_text('#bsCheck'))
    t.ok(page.inner_text('#bsAssetsTotal') == '₩0' and page.inner_text('#bsLiabEquity') == '₩0', '빈 원장 자산/부채+자본 ₩0')
    page.click('#segbtn-accounts')
    acc_items = page.locator('#accountGroups .acc-item').all_inner_texts()
    t.ok(len(acc_items) == 38, '계정과목 38개 (37 + 예산현황) ' + str(len(acc_items)))
    t.ok(sum(1 for x in acc_items if '2027 신규' in x) == 7, '2027 신규 배지 7개')
    t.ok(any('예산현황' in x for x in acc_items), '예산현황 총괄 항목')

    # 내보내기 탭 (0건)
    page.click('#tab-export')
    t.ok(page.inner_text('#exportCount').strip() == '2027년 0건 · 실서비스', '내보내기 건수 0건')
    t.ok(page.locator('#vatTable tbody tr').count() == 3, '부가세 표 3행 (1기·2기·합계)')
    t.ok(page.locator('#autoBackupList li').count() == 12, '월말 백업 예약 목록 12개')
    t.ok('아직 변경 기록이 없어요' in page.inner_text('#logList'), '변경로그 빈 상태')
    t.ok('모의' not in page.inner_text('#view-export'), '내보내기: "모의" 문구 제거')

    # ── S2. 거래 입력 (createEntry) ───────────────────────────
    print('== [2] 거래 입력 (createEntry) ==')
    page.click('#tab-ledger')
    page.click('#addTxBtn')
    t.ok(page.locator('#entrySheet').is_visible(), '거래 입력 시트 열림')
    t.ok(page.inner_text('#sheetTitle').strip() == '새 거래 입력 · 2027년', '시트 제목 ' + page.inner_text('#sheetTitle'))
    t.ok(page.input_value('#f-by') == '백승열', '등록자 입력칸: 백승열')
    t.ok(page.locator('#entryDelete').is_hidden(), '새 거래: 삭제 버튼 숨김')
    k_opts = page.locator('#f-kind option').all_inner_texts()
    t.ok(k_opts == KINDS, '구분 옵션 6종 ' + str(k_opts))
    a_opts = page.locator('#f-account option').all_inner_texts()
    t.ok(a_opts == ['서비스수입', '보조금수익', '이자수익', '잡이익'], '수입 구분 계정 4개 ' + str(a_opts))
    t.ok(page.locator('#f-pay option').all_inner_texts() == METHODS, '결제수단 옵션 7종')
    page.fill('#f-date', '2027-02-15')
    page.select_option('#f-account', '서비스수입')
    page.fill('#f-desc', '보드게임 워크숍 납품')
    page.fill('#f-vendor', '진안 지역아동센터')
    page.fill('#f-supply', '1000000')
    t.ok(page.input_value('#f-vat') == '100000', '서비스수입 부가세 자동 10% = 100000 (getOptions vatRate)')
    t.ok(page.inner_text('#f-total').strip() == '₩1,100,000', '합계 미리보기 ₩1,100,000')
    page.select_option('#f-pay', '세금계산서')
    page.fill('#f-evidence', 'https://example.com/receipt')
    page.fill('#f-note', '테스트 거래')
    page.click('#entrySave')
    page.wait_for_function("() => document.getElementById('entrySheet').hidden === true", timeout=8000)
    page.wait_for_function("() => document.querySelectorAll('#ledgerList li.tx[data-id]').length === 1", timeout=8000)
    req = last_req(mock, 'createEntry')
    t.ok(req == {'date': '2027-02-15', 'kind': '수입', 'account': '서비스수입', 'desc': '보드게임 워크숍 납품', 'vendor': '진안 지역아동센터',
                 'supply': 1000000, 'vat': 100000, 'method': '세금계산서', 'evidence': 'https://example.com/receipt', 'note': '테스트 거래'}, 'createEntry payload ' + str(req))
    t.ok('2027-0001' in page.inner_text('#toast'), '저장 토스트: 거래 ID 2027-0001 ' + page.inner_text('#toast'))
    rt = row_texts(page, '#ledgerList li.tx')
    t.ok(len(rt) == 1 and '서비스수입' in rt[0] and '보드게임 워크숍 납품' in rt[0] and '₩1,100,000' in rt[0] and '2027-0001' in rt[0], '거래내역 1행 표시 ' + str(rt)[:200])
    t.ok('전체 1건' in page.inner_text('#ledgerSummary'), '거래내역 전체 1건')
    page.click('#tab-summary')
    t.ok(page.inner_text('#stat-revenue .stat-value').strip() == '₩1,000,000', '요약 매출 ₩1,000,000')
    t.ok(page.inner_text('#stat-cost .stat-value').strip() == '₩0', '요약 비용 ₩0')
    t.ok(page.inner_text('#stat-profit .stat-value').strip() == '₩1,000,000', '요약 영업이익 ₩1,000,000')
    t.ok(page.inner_text('#stat-vat .stat-value').strip() == '₩100,000', '요약 부가세 ₩100,000')
    t.ok('보조금 ₩0' in page.inner_text('#stat-revenue .stat-sub') and '총수익 ₩1,000,000' in page.inner_text('#stat-revenue .stat-sub'), '매출 카드 부제')
    t.ok(page.locator('#recentList li.tx[data-id]').count() == 1, '최근 거래 1건')

    # 비용 거래 (임차료 10%) + 0% 비용 (상용임금)
    page.click('#tab-ledger'); page.click('#addTxBtn')
    page.select_option('#f-kind', '비용')
    a_opts2 = page.locator('#f-account option').all_inner_texts()
    t.ok(len(a_opts2) == 20 and a_opts2[0] == '매입원가', '비용 구분 계정 20개 ' + str(len(a_opts2)))
    page.fill('#f-date', '2027-03-05')
    page.select_option('#f-account', '임차료')
    page.fill('#f-desc', '사무실 임차료')
    page.fill('#f-vendor', '진안읍 사무실')
    page.fill('#f-supply', '500000')
    t.ok(page.input_value('#f-vat') == '50000', '임차료 부가세 자동 10% = 50000')
    page.select_option('#f-pay', '계좌이체')
    page.click('#entrySave')
    page.wait_for_function("() => document.getElementById('entrySheet').hidden === true", timeout=8000)
    page.wait_for_function("() => document.querySelectorAll('#ledgerList li.tx[data-id]').length === 2", timeout=8000)

    page.click('#addTxBtn')
    page.select_option('#f-kind', '비용')
    page.fill('#f-date', '2027-09-01')
    page.select_option('#f-account', '상용임금')
    page.fill('#f-desc', '직원 급여')
    page.fill('#f-supply', '800000')
    t.ok(page.input_value('#f-vat') == '0', '상용임금 부가세 자동 0%')
    page.click('#entrySave')
    page.wait_for_function("() => document.getElementById('entrySheet').hidden === true", timeout=8000)
    page.wait_for_function("() => document.querySelectorAll('#ledgerList li.tx[data-id]').length === 3", timeout=8000)
    rt = row_texts(page, '#ledgerList li.tx')
    t.ok(any('2027-0003' in r for r in rt) and any('2027-0002' in r for r in rt), '거래 ID 순번 2027-0002 · 2027-0003')
    page.click('#tab-summary')
    t.ok(page.inner_text('#stat-cost .stat-value').strip() == '₩1,300,000', '요약 비용 ₩1,300,000')
    t.ok(page.inner_text('#stat-profit .stat-value').strip() == '−₩300,000', '요약 영업이익 −₩300,000 ' + page.inner_text('#stat-profit .stat-value'))
    t.ok('is-neg' in (page.get_attribute('#stat-profit', 'class') or ''), '적자 카드 is-neg')
    t.ok(page.inner_text('#stat-vat .stat-value').strip() == '₩50,000', '요약 부가세 ₩50,000 (100,000 − 50,000)')
    t.ok('매출세액 ₩100,000' in page.inner_text('#stat-vat .stat-sub') and '매입세액 ₩50,000' in page.inner_text('#stat-vat .stat-sub'), '부가세 부제')

    # 클라이언트 검증 (적요 빈칸)
    page.click('#tab-ledger'); page.click('#addTxBtn')
    page.click('#entrySave')
    t.ok(not page.locator('#entryError').is_hidden() and '적요를 입력해 주세요' in page.inner_text('#entryError'), '클라이언트 검증: 적요 필수')
    page.click('#entryCancel')

    # ── S3. 검색 · 필터 ──────────────────────────────────────
    print('== [3] 검색 · 필터 ==')
    page.select_option('#filterKind', '비용')
    t.ok(page.locator('#ledgerList li.tx[data-id]').count() == 2, '구분 필터 비용 → 2건')
    page.select_option('#filterAccount', '임차료')
    t.ok(page.locator('#ledgerList li.tx[data-id]').count() == 1, '계정 필터 임차료 → 1건')
    t.ok(not page.locator('#clearFilter').is_hidden(), '필터 초기화 버튼 표시')
    page.click('#clearFilter')
    t.ok(page.locator('#ledgerList li.tx[data-id]').count() == 3, '필터 초기화 → 3건')
    page.fill('#txSearch', '워크숍')
    t.ok(page.locator('#ledgerList li.tx[data-id]').count() == 1 and '보드게임 워크숍' in page.inner_text('#ledgerList'), '검색 워크숍 → 1건')
    page.click('#clearFilter')
    t.ok(page.locator('#ledgerList li.tx[data-id]').count() == 3, '검색 초기화 → 3건')

    # ── S4. 거래 수정 (updateEntry) ───────────────────────────
    print('== [4] 거래 수정 (updateEntry) ==')
    page.click('#ledgerList li.tx[data-id="2027-0001"]')
    t.ok(page.locator('#entrySheet').is_visible(), '거래 행 클릭 → 수정 시트')
    t.ok(page.inner_text('#sheetTitle').strip() == '거래 수정 · 2027-0001', '수정 시트 제목')
    t.ok(page.locator('#entryDelete').is_visible(), '수정 시트: 삭제 버튼 표시')
    t.ok(page.input_value('#f-date') == '2027-02-15' and page.input_value('#f-account') == '서비스수입' and page.input_value('#f-desc') == '보드게임 워크숍 납품'
         and page.input_value('#f-supply') == '1000000' and page.input_value('#f-vat') == '100000' and page.input_value('#f-pay') == '세금계산서', '수정 시트: 기존 값 채워짐')
    t.ok(page.inner_text('#entrySave').strip() == '변경 저장', '수정 시트: 저장 버튼 라벨')
    page.fill('#f-supply', '2000000')
    t.ok(page.input_value('#f-vat') == '200000', '공급가액 바꾸면 부가세 자동 재계산 200000')
    page.fill('#f-desc', '보드게임 워크숍 납품 (수정)')
    page.click('#entrySave')
    page.wait_for_function("() => document.getElementById('entrySheet').hidden === true", timeout=8000)
    page.wait_for_function("() => document.getElementById('toast').textContent.indexOf('수정했어요') >= 0", timeout=8000)
    req = last_req(mock, 'updateEntry')
    t.ok(req.get('id') == '2027-0001' and req.get('supply') == 2000000 and req.get('vat') == 200000 and req.get('desc') == '보드게임 워크숍 납품 (수정)' and req.get('kind') == '수입', 'updateEntry payload ' + str(req))
    page.wait_for_function("() => document.getElementById('ledgerList').innerText.indexOf('보드게임 워크숍 납품 (수정)') >= 0", timeout=8000)
    t.ok('₩2,200,000' in page.inner_text('#ledgerList'), '수정 후 합계 ₩2,200,000')

    # 바뀐 내용 없음 → 서버 VALIDATION 문구
    page.click('#ledgerList li.tx[data-id="2027-0001"]')
    page.click('#entrySave')
    page.wait_for_function("() => !document.getElementById('entryError').hidden", timeout=8000)
    t.ok('바뀐 내용이 없어요' in page.inner_text('#entryError'), 'updateEntry 변경 없음 → 서버 오류 문구 시트 안 표시')
    page.click('#entryCancel')

    # ── S5. 거래 삭제 (deleteEntry) ───────────────────────────
    print('== [5] 거래 삭제 (deleteEntry) ==')
    page.click('#ledgerList li.tx[data-id="2027-0003"]')
    t.ok(page.inner_text('#sheetTitle').strip() == '거래 수정 · 2027-0003', '삭제 대상 시트 2027-0003')
    page.click('#entryDelete')
    page.wait_for_function("() => document.getElementById('entrySheet').hidden === true", timeout=8000)
    page.wait_for_function("() => document.querySelectorAll('#ledgerList li.tx[data-id]').length === 2", timeout=8000)
    t.ok(last_req(mock, 'deleteEntry') == {'id': '2027-0003'}, 'deleteEntry payload ' + str(last_req(mock, 'deleteEntry')))
    t.ok('2027-0003' in page.inner_text('#toast') and '삭제했어요' in page.inner_text('#toast'), '삭제 토스트')

    # ── S6. 재무제표 (데이터 반영) ────────────────────────────
    print('== [6] 재무제표 · 계정과목 · 예산현황 ==')
    page.click('#tab-statements')
    page.click('#segbtn-pl')
    pl_t = page.inner_text('#seg-pl')
    t.ok('₩2,000,000' in page.inner_text('#plIncomeTotal'), 'PL 수입 합계 ₩2,000,000')
    t.ok('₩500,000' in page.inner_text('#plCostTotal'), 'PL 비용 합계 ₩500,000')
    t.ok('₩0' == page.inner_text('#plPurchaseTotal').strip(), 'PL 매입·인건비 합계 ₩0')
    t.ok('₩500,000' in page.inner_text('#plOpexTotal'), 'PL 운영비 합계 ₩500,000')
    t.ok('₩1,500,000' in page.inner_text('#plOperating'), 'PL 영업이익 ₩1,500,000')
    pl_rows = row_texts(page, '#seg-pl .fs-row.acc-row')
    t.ok(any('서비스수입' in r and '₩2,000,000' in r and '매출' in r for r in pl_rows), 'PL 서비스수입 행 (매출 배지)')
    page.click('#opexDetails summary')
    pl_rows = row_texts(page, '#seg-pl .fs-row.acc-row')
    t.ok(any('임차료' in r and '₩500,000' in r for r in pl_rows), 'PL 임차료 행 ₩500,000 (운영비 펼침)')
    page.click('#opexDetails summary')
    # 계정 행 클릭 → 거래내역 필터
    page.click('#seg-pl button[data-stmt-account="서비스수입"]')
    t.ok(page.locator('#view-ledger').is_visible(), 'PL 행 클릭 → 거래내역 탭')
    t.ok(page.input_value('#filterAccount') == '서비스수입' and page.locator('#ledgerList li.tx[data-id]').count() == 1, '서비스수입 필터 → 1건')
    page.click('#clearFilter')
    page.click('#tab-statements'); page.click('#segbtn-bs')
    t.ok(page.inner_text('#bsAssetsTotal').strip() == '₩1,500,000', 'BS 자산 합계 ₩1,500,000')
    t.ok(page.inner_text('#bsEquityTotal').strip() == '₩1,500,000', 'BS 자본 합계 ₩1,500,000')
    t.ok(page.inner_text('#bsLiabEquity').strip() == '₩1,500,000', 'BS 부채+자본 합계 ₩1,500,000')
    t.ok('✓' in page.inner_text('#bsCheck') and '균형 일치' in page.inner_text('#bsCheck'), 'BS 대차 균형 ✓ ' + page.inner_text('#bsCheck'))
    bs_rows = row_texts(page, '#seg-bs .fs-row.acc-row')
    t.ok(any('보통예금·현금' in r and '₩1,500,000' in r for r in bs_rows), 'BS 보통예금·현금 ₩1,500,000 (대차 균형)')
    t.ok('전기이월 ₩0' in page.inner_text('#bsRetained') and '당기순이익 ₩1,500,000' in page.inner_text('#bsRetained'), 'BS 이익잉여금 부제')
    t.ok('₩1,500,000' in page.inner_text('#bsRetained'), 'BS 이익잉여금 ₩1,500,000')
    page.click('#segbtn-accounts')
    acc_items = row_texts(page, '#accountGroups .acc-item')
    t.ok(len(acc_items) == 38, '계정과목 38개 유지')
    t.ok(any('서비스수입' in x and '1건' in x and '₩2,200,000' in x for x in acc_items), '계정별 건수·합계(부가세 포함) 서비스수입 1건 ₩2,200,000')
    t.ok(any('임차료' in x and '1건' in x and '₩550,000' in x for x in acc_items), '임차료 1건 ₩550,000')
    # 계정 상세: 서비스수입
    page.click('#accountGroups .acc-item[data-account="서비스수입"]')
    t.ok(page.locator('#accountDetail').is_visible(), '계정 상세 열림')
    t.ok(page.inner_text('#accountDetailTitle').strip() == '서비스수입', '계정 상세 제목')
    t.ok('1건' in page.inner_text('#accountDetailMeta') and page.inner_text('#accountDetailTotal').strip() == '₩2,200,000', '계정 상세 합계 ₩2,200,000')
    t.ok(page.locator('#accountDetailBody li.tx[data-id]').count() == 1, '계정 상세 거래 1건')
    page.click('#accountBack')
    # 자산 계정 상세: 재무상태표 잔액 표시
    page.click('#accountGroups .acc-item[data-account="보통예금·현금"]')
    t.ok('재무상태표 잔액 ₩1,500,000' in page.inner_text('#accountDetailMeta'), '자산 계정 상세: 재무상태표 잔액 표시 ' + page.inner_text('#accountDetailMeta'))
    page.click('#accountBack')
    # 예산현황(총괄)
    page.click('#accountGroups .acc-item[data-account="예산현황"]')
    btxt = page.inner_text('#accountDetailBody')
    t.ok('예산현황 · 예산 대비 집행' in btxt and '수입 총계' in btxt, '예산현황 총괄 표')
    brows = row_texts(page, '#accountDetailBody .budget-table tbody tr')
    t.ok(len(brows) == 5, '예산현황 총괄 5행 ' + str(len(brows)))
    t.ok(any('수입 총계' in r and '₩2,000,000' in r for r in brows), '예산현황 수입 총계 집행 ₩2,000,000')
    t.ok(any('운영비' in r and '₩500,000' in r for r in brows), '예산현황 운영비 집행 ₩500,000')
    t.ok(any('—' in r for r in brows), '예산 미입력 → — 표시')
    page.click('#accountBack')
    page.screenshot(path=os.path.join(PREVIEW, 'local_02_statements_accounts.png'))

    # ── S7. 내보내기 · 부가세 · 변경로그 · CSV ────────────────
    print('== [7] 내보내기 · 부가세 · 변경로그 · CSV ==')
    page.click('#tab-export')
    t.ok(page.inner_text('#exportCount').strip() == '2027년 2건 · 실서비스', '내보내기 2건 · 실서비스 ' + page.inner_text('#exportCount'))
    vrows = row_texts(page, '#vatTable tbody tr')
    t.ok(len(vrows) == 3, '부가세 표 3행')
    t.ok(any('1기 (1~6월)' in r and '₩200,000' in r and '₩50,000' in r and '₩150,000' in r for r in vrows), '1기 매출세액 ₩200,000 · 매입세액 ₩50,000 · 예상 ₩150,000: ' + str(vrows))
    t.ok(any('2기 (7~12월)' in r and r.count('₩0') == 3 for r in vrows[1:2]), '2기 모두 ₩0')
    logs = row_texts(page, '#logList li.tx')
    t.ok(len(logs) == 5, '변경로그 5건 (추가 3·수정 1·삭제 1) ' + str(len(logs)))
    t.ok(sum(1 for x in logs if '추가' in x) == 3 and any('수정' in x and '2027-0001' in x for x in logs) and any('삭제' in x and '2027-0003' in x for x in logs), '변경로그 동작·거래ID 표시')
    t.ok(all('himiki@haebollag.com' in x for x in logs), '변경로그 이메일')
    t.ok(page.inner_text('#logCount').strip() == '5건', '변경로그 카운트 5건')
    with page.expect_download() as dl:
        page.click('#btnExportXlsx')
    d = dl.value
    csv_path = '/workspace/tmp/finance_test_export.csv'
    d.save_as(csv_path)
    raw = open(csv_path, 'rb').read()
    txt = raw.decode('utf-8-sig')
    lines = [l for l in txt.splitlines() if l.strip()]
    t.ok(raw.startswith(b'\xef\xbb\xbf'), 'CSV UTF-8 BOM')
    t.ok(lines[0] == '거래ID,날짜,구분,계정과목,적요,거래처,공급가액,부가세,합계,결제수단,증빙링크,비고,등록자,수정일시', 'CSV 헤더 ' + lines[0])
    t.ok(len(lines) == 3, 'CSV 데이터 2행 ' + str(len(lines)))
    t.ok(any('2027-0001' in l and '보드게임 워크숍 납품 (수정)' in l and '2000000' in l for l in lines[1:]), 'CSV 2027-0001 행')
    t.ok(any('2027-0002' in l and '임차료' in l for l in lines[1:]), 'CSV 2027-0002 행')
    t.ok(d.suggested_filename.startswith('해볼락_재무_거래내역_2027_') and d.suggested_filename.endswith('.csv'), 'CSV 파일명 ' + d.suggested_filename)
    t.ok('해볼락_재무_거래내역_2027_' in page.inner_text('#backupList'), '내려받은 파일 목록에 표시')
    page.screenshot(path=os.path.join(PREVIEW, 'local_03_export_desktop.png'), full_page=False)

    # 레이아웃: 320 / 1280
    page.click('#tab-summary')
    page.set_viewport_size({'width': 320, 'height': 640})
    page.wait_for_timeout(150)
    sw_, iw_ = page.evaluate('() => [document.documentElement.scrollWidth, window.innerWidth]')
    t.ok(sw_ <= iw_, f'320px: 가로 넘침 0 ({sw_} <= {iw_})')
    page.screenshot(path=os.path.join(PREVIEW, 'local_04_summary_320x640.png'))
    page.set_viewport_size({'width': 1280, 'height': 800})
    page.wait_for_timeout(150)
    sw_, iw_ = page.evaluate('() => [document.documentElement.scrollWidth, window.innerWidth]')
    t.ok(sw_ <= iw_, f'1280px: 가로 넘침 0 ({sw_} <= {iw_})')
    page.screenshot(path=os.path.join(PREVIEW, 'local_05_summary_1280x800.png'))
    t.ok(len(console_errors) == 0 and len(page_errors) == 0, '콘솔/페이지 오류 0 ' + str(console_errors[:3]) + str(page_errors[:3]))
    ctx.close()

    # ── S8. 비권한 계정 admin@ → FORBIDDEN ───────────────────
    print('== [8] 비권한 계정 admin@ → FORBIDDEN ==')
    mock2 = MockFinanceApi(email='admin@haebollag.com')
    ctx2 = browser.new_context(viewport={'width': 390, 'height': 844})
    p2 = ctx2.new_page()
    errs2 = []
    p2.on('pageerror', lambda e: errs2.append(str(e)))
    p2.route('**/api', make_route(mock2, {'abort': False}))
    p2.goto(BASE + '/', wait_until='domcontentloaded')
    p2.wait_for_selector('#gate:not([hidden])', timeout=8000)
    t.ok(p2.locator('#wrap').is_hidden(), 'FORBIDDEN: 앱 본문 숨김')
    gtxt = p2.inner_text('#gate')
    t.ok('접근 권한이 없어요' in gtxt, 'FORBIDDEN: 접근 권한 없음 제목')
    t.ok('이 계정은 해볼락 재무를 쓸 수 없어요: admin@haebollag.com' in gtxt, 'FORBIDDEN: 서버 메시지 그대로 ' + gtxt.replace('\n', ' ')[:140])
    t.ok('himiki@haebollag.com' in gtxt and 'Cloudflare Access' in gtxt, 'FORBIDDEN: 안내 문구')
    t.ok(p2.locator('#gate a.back').count() == 1, 'FORBIDDEN: ‹ 업무 포털 버튼')
    t.ok(mock2.calls == ['me'], 'FORBIDDEN: me 만 호출하고 멈춤 ' + str(mock2.calls))
    t.ok(len(errs2) == 0, 'FORBIDDEN: 페이지 오류 0')
    p2.screenshot(path=os.path.join(PREVIEW, 'local_06_forbidden_mobile.png'))
    ctx2.close()

    # ── S9. 네트워크 오류 → 다시 시도 ────────────────────────
    print('== [9] 네트워크 오류 → 다시 시도 ==')
    mock3 = MockFinanceApi(email='himiki@haebollag.com')
    rstate3 = {'abort': True}
    ctx3 = browser.new_context(viewport={'width': 390, 'height': 844})
    p3 = ctx3.new_page()
    p3.route('**/api', make_route(mock3, rstate3))
    p3.goto(BASE + '/', wait_until='domcontentloaded')
    p3.wait_for_selector('#retryBtn', timeout=8000)
    t.ok('서버에 연결하지 못했어요' in p3.inner_text('#liveNote'), '네트워크 오류 안내 ' + p3.inner_text('#liveNote')[:80])
    t.ok('sample-note' in (p3.get_attribute('#liveNote', 'class') or ''), '오류 안내는 경고 스타일')
    rstate3['abort'] = False
    p3.click('#retryBtn')
    wait_ready(p3)
    t.ok('실서비스' in p3.inner_text('#modeTag'), '다시 시도 후 실서비스 연결')
    t.ok(mock3.calls[:5] == ['me', 'getOptions', 'getSummary', 'listEntries', 'listLog'], '다시 시도 호출 순서')
    ctx3.close()

    # ── S10. 서버 오류 응답 (UPSTREAM 502) ────────────────────
    print('== [10] 서버 오류 응답 (UPSTREAM) ==')
    mock4 = MockFinanceApi(email='himiki@haebollag.com')
    mock4.force_status = (502, {'ok': False, 'error': {'code': 'UPSTREAM', 'message': '백엔드에 연결하지 못했어요. 잠시 뒤 다시 시도해 주세요.'}})
    ctx4 = browser.new_context(viewport={'width': 390, 'height': 844})
    p4 = ctx4.new_page()
    p4.route('**/api', make_route(mock4, {'abort': False}))
    p4.goto(BASE + '/', wait_until='domcontentloaded')
    p4.wait_for_selector('#retryBtn', timeout=8000)
    t.ok('백엔드에 연결하지 못했어요' in p4.inner_text('#liveNote'), 'UPSTREAM 오류 문구 표시')
    ctx4.close()

    browser.close()

srv.shutdown()
print(f'\n=== RESULT: {t.p} PASS / {t.f} FAIL ===')
if t.fails:
    for f in t.fails:
        print(' -', f)
sys.exit(1 if t.f else 0)
