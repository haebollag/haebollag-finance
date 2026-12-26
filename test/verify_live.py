#!/usr/bin/env python3
"""https://finance.haebollag.com 라이브 검증 — HTTP 200 · TLS · 헤더 · 파일 일치 · PWA · 3세그먼트 · 모의 거래 입력.

스크린샷:
  preview/live_finance_mobile.png      390×844 · 기본 2027년 요약
  preview/live_finance_statements.png  390×844 · 재무제표 → 재무상태표
"""
import hashlib, json, os, re, socket, ssl, sys, urllib.error, urllib.request
from io import BytesIO
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = '/workspace/haebollag-finance'
PREVIEW = os.path.join(ROOT, 'preview')
os.makedirs(PREVIEW, exist_ok=True)
URL = 'https://finance.haebollag.com'
HOST = 'finance.haebollag.com'
ORIGIN = 'https://finance.haebollag.com'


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


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def get(path='', timeout=20, redirect=True):
    req = urllib.request.Request(URL + path, headers={'User-Agent': 'haebollag-finance-verify/1.0'})
    opener = urllib.request.build_opener(urllib.request.HTTPRedirectHandler() if redirect else NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


# ── 1. HTTP 200 · 헤더
# 호스팅 = GitHub Pages (Azure Free SWA는 구독당 10개 한도로 11번째 불가).
# GitHub Pages는 응답 헤더를 사용자 지정할 수 없어 CSP·referrer는 index.html <meta>로 건다.
print('== [1] 실서버 응답 · 헤더 ==')
st, hdr, body = get('/')
hl = {k.lower(): v for k, v in hdr.items()}
t.ok(st == 200, f'GET / → 200 (실제 {st})')
lh = body.decode('utf-8')
t.ok(hl.get('server', '') == 'GitHub.com', f"Server GitHub.com (실제 {hl.get('server')})")
t.ok('http-equiv="Content-Security-Policy"' in lh, 'CSP meta 존재 (index.html)')
csp_m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"', lh)
csp = csp_m.group(1) if csp_m else ''
t.ok("default-src 'self'" in csp and "connect-src 'self'" in csp and "object-src 'none'" in csp and "worker-src 'self'" in csp and "form-action 'none'" in csp, f'CSP meta 지시문 ({csp[:80]}…)')
t.ok('<meta name="referrer" content="strict-origin-when-cross-origin">' in lh, 'referrer meta strict-origin-when-cross-origin')
t.ok('max-age=600' in hl.get('cache-control', ''), f"GitHub Pages cache-control max-age=600 (실제 {hl.get('cache-control')})")
local_index = open(os.path.join(ROOT, 'index.html'), 'rb').read()
t.ok(hashlib.sha256(body).hexdigest() == hashlib.sha256(local_index).hexdigest(), 'GET / = 로컬 index.html sha256 일치')

# ── 2. HTTP → HTTPS
try:
    req = urllib.request.Request('http://' + HOST + '/', headers={'User-Agent': 'haebollag-finance-verify/1.0'})
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=15) as r:
            code, loc = r.status, r.headers.get('location', '')
    except urllib.error.HTTPError as e:
        code, loc = e.code, e.headers.get('location', '')
    t.ok(code in (301, 308) and loc.startswith('https://' + HOST), f'http → https {code} {loc}')
except Exception as e:
    t.ok(False, f'http→https 확인 실패: {e}')

# ── 3. TLS 인증서
print('== [2] TLS 인증서 ==')
try:
    ctxs = ssl.create_default_context()
    with socket.create_connection((HOST, 443), timeout=15) as raw:
        with ctxs.wrap_socket(raw, server_hostname=HOST) as s:
            cert = s.getpeercert()
            subj = dict(x[0] for x in cert['subject'])
            sans = [v for k, v in cert.get('subjectAltName', ()) if k == 'DNS']
            t.ok(HOST in sans or subj.get('commonName') == HOST, f"인증서 CN/SAN에 {HOST} (CN={subj.get('commonName')}, SAN={sans[:4]})")
            t.ok(s.version() in ('TLSv1.2', 'TLSv1.3'), f'TLS {s.version()}')
            issuer = dict(x[0] for x in cert['issuer'])
            print('  cert:', subj.get('commonName'), '| issuer:', issuer.get('organizationName'), '| ~', cert.get('notAfter'))
except Exception as e:
    t.ok(False, f'TLS 확인 실패: {e}')

# ── 4. 파일 일치 · 헤더 · PWA 파일
print('== [3] 파일 · manifest · SW · 아이콘 ==')
for path, fn in [('/index.html', 'index.html'), ('/manifest.json', 'manifest.json'), ('/sw.js', 'sw.js')]:
    s, h, b = get(path)
    hh = {k.lower(): v for k, v in h.items()}
    local = open(os.path.join(ROOT, fn), 'rb').read()
    t.ok(s == 200 and hashlib.sha256(b).hexdigest() == hashlib.sha256(local).hexdigest(), f'{path} 200 · 로컬 {fn} sha256 일치')
    if path == '/sw.js':
        t.ok('javascript' in hh.get('content-type', ''), f"sw.js content-type JS ({hh.get('content-type')})")
        t.ok('max-age=600' in hh.get('cache-control', ''), f"sw.js GitHub Pages cache-control max-age=600 (실제 {hh.get('cache-control')})")
    if path == '/manifest.json':
        t.ok('application/manifest+json' in hh.get('content-type', '') or 'application/json' in hh.get('content-type', ''), f"manifest content-type ({hh.get('content-type')})")
        t.ok('max-age=600' in hh.get('cache-control', ''), f"manifest GitHub Pages cache-control max-age=600 (실제 {hh.get('cache-control')})")

mf = json.loads(get('/manifest.json')[2].decode('utf-8'))
t.ok(mf.get('name') == '해볼락 재무' and mf.get('short_name') == '해볼락 재무', f"manifest name ({mf.get('name')})")
t.ok(mf.get('display') == 'standalone' and mf.get('start_url') == '/' and mf.get('scope') == '/', 'manifest display/start_url/scope')
t.ok([i.get('src') for i in mf.get('icons', [])] == ['/icon-192.png?v=1', '/icon-512.png?v=1', '/icon-maskable-512.png?v=1'], 'manifest 아이콘 ?v=1 3종')

for ic, size in [('/icon-192.png', 192), ('/icon-512.png', 512), ('/icon-maskable-512.png', 512),
                 ('/apple-touch-icon.png', 180), ('/favicon-32.png', 32), ('/favicon-16.png', 16)]:
    s, h, b = get(ic)
    ok_png = b[:8] == b'\x89PNG\r\n\x1a\n'
    dims = None
    if ok_png:
        try:
            dims = Image.open(BytesIO(b)).size
        except Exception:
            dims = None
    t.ok(s == 200 and ok_png and dims == (size, size), f'{ic} 200 PNG {size}×{size}: {dims} ({len(b)}B)')
    t.ok(b == open(os.path.join(ROOT, ic.lstrip('/')), 'rb').read(), f'라이브 {ic} = 로컬 바이트 일치')

s, h, bico = get('/favicon.ico')
t.ok(s == 200 and bico[:4] == b'\x00\x00\x01\x00' and int.from_bytes(bico[4:6], 'little') == 3, f'favicon.ico 200 ICO·3사이즈 ({len(bico)}B)')
t.ok(sorted((bico[6 + 16 * i] or 256) for i in range(3)) == [16, 32, 48], 'favicon.ico 16/32/48 엔트리')
t.ok(bico == open(os.path.join(ROOT, 'favicon.ico'), 'rb').read(), '라이브 favicon.ico = 로컬 바이트 일치')

lh = body.decode('utf-8')
t.ok(all(x in lh for x in ['href="/manifest.json?v=1"', 'href="/favicon.ico?v=1"', 'href="/favicon-32.png?v=1"', 'href="/favicon-16.png?v=1"', 'href="/apple-touch-icon.png?v=1"']),
     '라이브 head manifest·아이콘 ?v=1 link')
swl = get('/sw.js')[2].decode('utf-8')
t.ok('haebollag-finance-v1' in swl and '/manifest.json?v=1' in swl, 'sw.js 캐시 haebollag-finance-v1 · SHELL')

# ── 5. Playwright 라이브 (390×844)
print('== [4] Playwright 라이브 · 390×844 ==')
console_errors = []
page_errors = []
external_reqs = []

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, locale='ko-KR', timezone_id='Asia/Seoul')
    page = ctx.new_page()
    page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: page_errors.append(str(e)))
    page.on('request', lambda r: external_reqs.append(r.url) if not r.url.startswith(ORIGIN) and not r.url.startswith('data:') else None)

    r = page.goto(URL + '/', wait_until='networkidle')
    t.ok(r.status == 200, f'Playwright GET / → {r.status}')
    page.wait_for_function("() => document.querySelectorAll('#recentList .tx').length === 5", timeout=15000)
    page.wait_for_timeout(150)

    t.ok('해볼락 재무' in page.title(), f'라이브 title: {page.title()}')
    t.ok(page.locator('h1').inner_text().strip() == '해볼락 재무', 'h1 == 해볼락 재무')
    t.ok('샘플 체험 모드' in page.inner_text('.proto-tag'), f"proto-tag: {page.inner_text('.proto-tag')}")
    badge = page.inner_text('#adminBadge')
    t.ok('himiki@haebollag.com' in badge and '백승열' in badge and '주 관리자' in badge, f'관리자 배지: {badge}')
    note = page.inner_text('#sampleNote')
    t.ok('가상 샘플' in note and 'Google 시트 연결 대기' in note, f'샘플 체험 모드 안내: {note}')
    t.ok(page.get_attribute('#backLink', 'href') == 'https://work.haebollag.com', '‹ 업무 포털 링크')
    tabs = page.eval_on_selector_all('.tab', 'els => els.map(e => e.querySelector("span:last-child").textContent.trim())')
    t.ok(tabs == ['요약', '거래내역', '재무제표', '내보내기'], f'4탭: {tabs}')
    vals = page.eval_on_selector_all('.stat-value', 'els => els.map(e => e.textContent.trim())')
    t.ok(vals == ['₩36,350,000', '₩58,939,000', '₩2,228,500', '₩524,700'], f'요약 카드 4장: {vals}')
    sw_now, iw = page.evaluate('() => [document.documentElement.scrollWidth, window.innerWidth]')
    t.ok(sw_now <= iw, f'390 가로 넘침 0 (scrollWidth {sw_now} ≤ {iw})')

    page.screenshot(path=os.path.join(PREVIEW, 'live_finance_mobile.png'))
    print('  saved live_finance_mobile.png')

    # 재무제표 3세그먼트 전환 + 재무상태표
    page.click('.tab[data-tab="statements"]')
    page.wait_for_selector('#view-statements:not([hidden])')
    segs = page.eval_on_selector_all('.seg-btn', 'els => els.map(e => e.textContent.trim())')
    t.ok(segs == ['손익계산서', '재무상태표', '계정과목'], f'재무제표 3세그먼트: {segs}')
    t.ok(page.locator('#seg-pl').is_visible() and page.locator('#seg-bs').is_hidden() and page.locator('#seg-accounts').is_hidden(), '기본 세그먼트 = 손익계산서')
    pl = page.inner_text('#seg-pl')
    t.ok('₩61,167,500' in pl and '₩58,939,000' in pl and '₩2,228,500' in pl, '손익계산서 수입/비용/영업이익')
    page.click('.seg-btn[data-seg="bs"]')
    page.wait_for_selector('#seg-bs:not([hidden])')
    t.ok('₩38,348,500' in page.inner_text('#bsAssetsTotal') and '₩39,720,000' in page.inner_text('#bsLiabTotal') and '−₩1,371,500' in page.inner_text('#bsEquityTotal'),
         '재무상태표 자산/부채/자본')
    t.ok('균형 일치' in page.inner_text('#bsCheck') and '차이 ₩0' in page.inner_text('#bsCheck'), f"대차 균형: {page.inner_text('#bsCheck')}")
    t.ok('출자금' in page.inner_text('#seg-bs .bs-equity') and '출자금' not in page.inner_text('#seg-bs .bs-assets'), '출자금 = 자본(순자산) 섹션')
    t.ok(page.locator('#seg-bs .bs-equity button[data-stmt-account="출자금"]').count() == 1, '출자금 = 자본 계정')
    sw2, iw2 = page.evaluate('() => [document.documentElement.scrollWidth, window.innerWidth]')
    t.ok(sw2 <= iw2, f'390 재무상태표 가로 넘침 0 ({sw2} ≤ {iw2})')
    page.screenshot(path=os.path.join(PREVIEW, 'live_finance_statements.png'))
    print('  saved live_finance_statements.png')

    page.click('.seg-btn[data-seg="accounts"]')
    page.wait_for_selector('#seg-accounts:not([hidden])')
    t.ok(page.locator('.acc-item').count() == 38, f'계정과목 38개: {page.locator(".acc-item").count()}')
    page.click('.seg-btn[data-seg="pl"]')
    page.wait_for_selector('#seg-pl:not([hidden])')
    t.ok(page.locator('#seg-pl').is_visible(), '손익계산서로 복귀')

    # 거래 입력 모의 동작
    page.click('.tab[data-tab="ledger"]')
    page.wait_for_selector('#view-ledger:not([hidden])')
    t.ok(page.locator('#ledgerList .tx').count() == 20, '거래내역 첫 페이지 20건')
    page.click('#addTxBtn')
    page.wait_for_selector('#entrySheet:not([hidden])')
    page.fill('#f-desc', '라이브 검증 거래 (샘플)')
    page.fill('#f-vendor', '라이브 검증')
    page.fill('#f-supply', '1000000')
    page.wait_for_timeout(60)
    t.ok(page.input_value('#f-vat') == '100000', f'부가세 자동 10%: {page.input_value("#f-vat")}')
    t.ok(page.inner_text('#f-total').strip() == '₩1,100,000', f"합계 자동: {page.inner_text('#f-total')}")
    page.click('#entrySave')
    page.wait_for_selector('#entrySheet', state='hidden')
    t.ok(page.evaluate('TX[2027].length') == 153, '모의 저장 → 2027 원장 153건')
    t.ok('추가' in page.inner_text('#toast'), f"저장 토스트: {page.inner_text('#toast')}")
    page.click('.tab[data-tab="summary"]')
    page.wait_for_selector('#view-summary:not([hidden])')
    vals2 = page.eval_on_selector_all('.stat-value', 'els => els.map(e => e.textContent.trim())')
    t.ok(vals2[0] == '₩37,350,000' and vals2[2] == '₩3,228,500' and vals2[3] == '₩624,700', f'모의 입력 → 요약 반영: {vals2}')

    # PWA — SW 등록·제어·캐시
    page.wait_for_function("() => navigator.serviceWorker && navigator.serviceWorker.ready.then(r => !!r.active)", timeout=15000)
    page.reload(wait_until='networkidle')
    page.wait_for_function("() => document.querySelectorAll('#recentList .tx').length === 5", timeout=15000)
    page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=15000)
    ctrl = page.evaluate('() => navigator.serviceWorker.controller ? navigator.serviceWorker.controller.scriptURL : null')
    t.ok(ctrl and ctrl.endswith('/sw.js'), f'라이브 SW 제어: {ctrl}')
    caches = page.evaluate("async () => { const ks = await caches.keys(); const out = {}; for (const k of ks) { const c = await caches.open(k); out[k] = (await c.keys()).map(r => r.url); } return out; }")
    t.ok('haebollag-finance-v1' in caches, f'라이브 SW 캐시: {list(caches.keys())}')
    allcached = [u for arr in caches.values() for u in arr]
    t.ok(len(allcached) > 0 and all(u.startswith(ORIGIN) for u in allcached), '라이브 SW 캐시 = 같은 출처만')
    t.ok(page.locator('#installBtn').is_visible() and '홈 화면에 추가' in page.inner_text('#installBtn'), '라이브 홈 화면에 추가 버튼 표시')
    page.click('#installBtn')
    page.wait_for_selector('#installGuide:not([hidden])')
    t.ok('홈 화면에 추가해서 앱처럼 쓰기' in page.inner_text('#ig-title') and page.locator('.ig-steps li').count() == 2, '라이브 홈 화면에 추가 2컷 안내')
    page.click('.ig-ok')
    t.ok(page.locator('#installGuide').is_hidden(), '안내 닫기')

    ctx.close()
    browser.close()

t.ok(len(console_errors) == 0, f'콘솔 오류 0 (실제 {len(console_errors)}): {console_errors[:3]}')
t.ok(len(page_errors) == 0, f'페이지 오류 0 (실제 {len(page_errors)}): {page_errors[:3]}')
t.ok(len(external_reqs) == 0, f'외부 네트워크 요청 0 (실제 {len(external_reqs)}): {external_reqs[:3]}')

for fn in ['live_finance_mobile.png', 'live_finance_statements.png']:
    p = os.path.join(PREVIEW, fn)
    t.ok(os.path.exists(p) and os.path.getsize(p) > 20000, f'라이브 스크린샷 존재: preview/{fn}')

print(f'\n=== LIVE RESULT: {t.p} PASS / {t.f} FAIL ===')
if t.fails:
    print('FAILS:')
    for f in t.fails:
        print(' -', f)
    sys.exit(1)
