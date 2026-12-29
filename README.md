# 해볼락 재무 관리 앱 — 실서비스 · `https://finance.haebollag.com`

지역청년문화 사회적협동조합 **해볼락** 재무 관리 PWA — 2026-12-29 **실서비스 전환 완료** (샘플 체험 모드 제거).

```
https://finance.haebollag.com
  → Cloudflare Access (Google 로그인) — 주 관리자 himiki@haebollag.com 만 허용 (그 외 계정은 FORBIDDEN)
  → Cloudflare Pages `haebollag-finance` (정적 파일 + `_worker.js`)
  → `_worker.js` (/api, /api/* 만): Access JWT → 이메일 → HMAC 봉투로 서명
  → Apps Script 웹앱 `해볼락 재무 API` (admin@haebollag.com 소유 · 나로 실행 · Anyone)
  → Google Sheets `2027년_해볼락_재무원장` (거래내역 14열 · 계정과목 · 집계 5탭 · 예산현황 · 변경로그)
```

- 화면은 `POST /api { action, payload }` 만 호출한다 — `me` · `getOptions` · `getSummary` · `listEntries` · `listLog` · `createEntry` · `updateEntry` · `deleteEntry`
- 계정과목 37개(2026 엑셀 31 + 2027 신규 7) · 구분 6종 · 결제수단 7종 · 부가세율은 **서버(`계정과목` 시트) 값** 그대로 사용
- 손익계산서 · 재무상태표 · 부가세 · 예산현황은 `getSummary` 의 시트 집계 그리드(`집계_월별`·`집계_계정과목`·`집계_부가세`·`집계_재무제표`·`예산현황`)를 파싱해 표시
- 거래 행을 누르면 **수정·삭제** 시트가 열린다(서버 `updateEntry` · `deleteEntry`, 삭제는 확인 후, `변경로그` 에 자동 기록)
- 2026년 샘플/읽기 전용 데이터는 제거 — 원장은 기준 연도(2027) 한 해만 서빙한다
- 비권한 계정(admin@ 등) → `FORBIDDEN` 메시지를 담은 **접근 권한 없음** 화면 (`#gate`, 앱 본문 숨김)

## 구조 (저장소 루트)
- `index.html` — 앱 전체(HTML+CSS+JS 인라인) · `connect-src 'self'` meta CSP · 외부 리소스 0
- `_worker.js` — Cloudflare Pages **Advanced Mode Worker** (루트). `cloudflare/proxy-function.js`(소스) + 진입점 래퍼
- `_routes.json` — `/api` · `/api/*` 만 Worker 로, 나머지 정적 파일은 `env.ASSETS`
- `cloudflare/proxy-function.js` · `cloudflare/build_worker.py` — 프록시 소스와 `_worker.js` 재생성 스크립트
- `_headers` — CSP `connect-src 'self'`, nosniff, frame-ancestors none, HSTS, no-cache
- `manifest.json` · `sw.js` — PWA. 네트워크 우선, `/api`·비GET·타 origin 미가로채기 · 캐시 `haebollag-finance-v2`
- `.github/workflows/deploy-cloudflare-pages.yml` — main push → dist(정적 파일 + `_worker.js`·`_routes.json`) → `wrangler pages deploy --project-name=haebollag-finance` (`*.js`·`*.json` 패턴에 함께 잡혀 dist 로 복사됨)
- `test/test_verify.py` + `test/mock_finance_api.py` — 로컬 HTTP + 모의 `/api` + Playwright 검증 (**145 PASS / 0 FAIL**, `test/run.log`)
- `preview/` — 로컬 검증 스크린샷 (`local_01…local_06`) 및 이전 v0.2 스크린샷

## API 요약 (`haebollag-finance/gas/Code.gs` · Apps Script)
| action | 설명 |
|---|---|
| `me` | `user{email,name,isAdmin}` · `mode` · `year` · `version` (허용 목록 밖 → `FORBIDDEN`) |
| `getOptions` | `year` · `kinds[6]` · `methods[7]` · `accounts[37]{name,kind,vatRate,vatRateText,vatAuto,group,source,note,sort}` |
| `getSummary` | `monthly` · `byAccount` · `vat` · `statement` · `budget` (시트 집계 그리드 원본 2차원 배열) |
| `listEntries` | `from?` `to?` `kind?` `account?` `q?` `limit?` → `entries[]` · `count` · `total` · `year` |
| `listLog` | `limit?` → `logs[]` (최신순: time·email·id·action·before·after) |
| `createEntry` · `updateEntry` · `deleteEntry` | 검증(날짜·구분·계정과목 일치·적요 60자·거래처 40자·공급가액≥0·부가세 자동·결제수단·비고 80자) 후 `거래내역` 기록 + `변경로그` 1행 |

## 로컬 검증
```bash
cd /workspace/haebollag-finance/test
LD_LIBRARY_PATH=/workspace/.local/sysroot/usr/lib/x86_64-linux-gnu python3 test_verify.py
# === RESULT: 145 PASS / 0 FAIL ===
```
- 실제 시트(`2027년_해볼락_재무원장`)에는 **쓰기 요청을 보내지 않는다** — 모의 `/api` 로만 입력·수정·삭제를 검증한다.

## 배포
- GitHub `haebollag/haebollag-finance` main push → GitHub Actions `Deploy to Cloudflare Pages` → Cloudflare Pages `haebollag-finance` (커스텀 도메인 `finance.haebollag.com`, Cloudflare Access 앱 `해볼락 재무`).
- Cloudflare Pages 환경변수 4개(`GAS_ENDPOINT`, `PROXY_SECRET`, `ACCESS_AUD`, `ACCESS_TEAM_DOMAIN`) — 값은 저장소에 없다.
- 백업 #2(`admin@haebollag.com`) 월말 누적 백업은 기존 `해볼락 사내 시스템_자동백업` Apps Script 가 담당한다(변경 없음).
