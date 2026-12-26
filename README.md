# 해볼락 재무 관리 앱 — v0.2 · `https://finance.haebollag.com` (샘플 체험 모드)

해볼락 재무 관리 앱 **v0.2**입니다. 2026-12-27 **`https://finance.haebollag.com`** PWA로 라이브 배포했습니다(GitHub Pages).
**샘플 체험 모드** — 모든 숫자는 **가상 샘플**이고, 실제 Google 시트 연결은 **Google 시트 연결 대기** 상태입니다(`himiki@haebollag.com` 드라이브가 Pickle에서 `off`).
**원본 엑셀/Google Drive 수정 0건 · 실제 법인 재무 숫자 0건.**

## v0.2에서 바뀐 것 (2026-12-26 피드백 + 배포)

- **4탭 재구성**: `요약` · `거래내역` · **`재무제표`** · `내보내기` (기존 `계정과목` 탭 → `재무제표` 안으로 통합)
- **`재무제표` 탭 3세그먼트**: **손익계산서** · **재무상태표** · **계정과목(전체)**
  - 손익계산서: 수입(매출·보조금·이자·잡이익) − 비용(매입·인건비 3 + 운영비 17종) = 영업이익
  - 재무상태표: 자산 6 · 부채 4 · 자본 2(출자금 + 이익잉여금) · **자산 = 부채 + 자본 균형** (`✓ 균형 일치`)
  - 계정과목: **38개** = 2026 엑셀 31개 시트 이름 그대로 + 2027 신규 7개 (`2027 신규` 배지)
- **`출자금`을 자산 → 자본(순자산)으로 교정** (v0.1 오분류)
- **관리자 표기 = 주 관리자 `himiki@haebollag.com` (백승열 · 주 관리자)** — 2026-12-26 사용자 지시 “관리자는 히미키야”.
  **백업 #2 계정 `admin@haebollag.com`은 그대로 유지** (2중 월말 누적 백업 불변).
- **PWA**: `manifest.json` · `sw.js`(네트워크 우선) · CSP/referrer `<meta>`(index.html head) · 아이콘 7종(`icon-192/512`, `icon-maskable-512`, `apple-touch-icon`, `favicon.ico`, `favicon-16/32`) · **`홈 화면에 추가` 버튼 + iOS/Android 2컷 안내** · `‹ 업무 포털`(`https://work.haebollag.com`) 복귀 버튼
- **샘플 체험 모드 + Google 시트 연결 대기** 안내 상단 고정 (`샘플 체험 모드 · v0.2` 태그, `샘플 체험 모드 · 모든 숫자는 가상 샘플 · Google 시트 연결 대기`)
- 각 계정 행 클릭 → `거래내역` 탭에서 그 과목만 필터 (손익계산서 24개 · 재무상태표 11개 · 계정과목 38개 전부)

## 파일

| 파일 | 내용 |
|---|---|
| `FINANCE-SPEC.md` | 1단계 설계서 v0.2 — 2027년 `거래내역` 원장 스키마(14열 · 구분 6종 · 계정 37개) · 재무제표 계산 규칙(§7.6) · 2026년 읽기 전용 브릿지 · 보안 아키텍처 · **월말 2중 누적 백업(himiki / admin)** Apps Script 스니펫 · 2단계 체크리스트 · 38개 계정과목 부록 |
| `index.html` | PWA v0.2 (단일 HTML · 외부 리소스 0 · 모바일 390×844 / PC 1280×800 · 다크 모드 토큰) |
| `manifest.json` · `sw.js` · `.nojekyll` | PWA 매니페스트 · 네트워크 우선 서비스워커 · GitHub Pages Jekyll 비활성화 |
| `staticwebapp.config.json` · `CNAME` | Azure Static Web Apps용 CSP/보안 헤더 설정(현재 호스팅엔 미사용·참고용) · GitHub Pages 사용자 지정 도메인 `finance.haebollag.com` |
| `icon-192.png` · `icon-512.png` · `icon-maskable-512.png` · `apple-touch-icon.png` · `favicon.ico` · `favicon-16.png` · `favicon-32.png` | PWA·파비콘 아이콘 7종 (`make_icons.py`로 Pillow 직접 렌더링) |
| `preview/live_finance_mobile.png` | **라이브** 390×844 · 기본 2027년 요약 (finance.haebollag.com) |
| `preview/live_finance_statements.png` | **라이브** 390×844 · 재무제표 → 재무상태표 |
| `preview/v02_mobile_statements_pl.png` · `v02_mobile_statements_bs.png` · `v02_desktop_statements.png` | 로컬 검증 390×844 손익계산서·재무상태표 · 1280×800 재무상태표 |
| `preview/proto_finance_mobile_2027.png` · `proto_finance_mobile_accounts.png` · `proto_finance_desktop.png` | 로컬 검증 요약·계정과목 38개·PC 요약 |
| `preview/pwa_install_ios_390x844.png` · `pwa_install_android_390x844.png` | 홈 화면에 추가 2컷 안내 (iOS Safari · Android Chrome) |
| `test/test_proto.py` | 로컬 Playwright 검증 v0.2+PWA (**274 PASS / 0 FAIL**) · `test/run.log` |
| `test/verify_live.py` | 라이브 검증 (`https://finance.haebollag.com` HTTP 200·TLS·3세그먼트·모의 거래 입력·스크린샷) · `test/live.log` |
| `make_icons.py` | 아이콘 7종 생성 스크립트 (Pillow) |

## 배포 구조 (2026-12-27)

- **라이브**: `https://finance.haebollag.com` (HTTPS 200 · GitHub Pages + Let's Encrypt 자동 인증서 · Enforce HTTPS)
- **GitHub**: `https://github.com/haebollag/haebollag-finance` (`main`) — 정적 UI만, 재무 데이터 0바이트
- **호스팅**: **GitHub Pages** (branch `main` / root, `.nojekyll`) — 2026-12-27 Azure Portal 생성이 `InvalidSkuName: This subscription has too many static sites with SKU: Free`로 막혀(구독 Free SWA 10/10 사용, 증액 불가) 무료·삭제 0으로 같은 결과를 내는 Pages로 전환. `main`에 푸시하면 자동 재배포.
  - GitHub Pages는 응답 헤더 사용자 지정 불가 → CSP·referrer는 `index.html` `<meta>`로 적용, 서버 헤더(nosniff·X-Frame-Options·HSTS)와 `cache-control: no-store`는 없음(기본 `max-age=600`). `staticwebapp.config.json`은 Azure용 참고 파일로 유지.
- **DNS**: Squarespace `haebollag.com` → **`CNAME finance → haebollag.github.io` 1건만 추가** (기존 `www`·`monday`·`stock`·`work`·`approval`·apex·MX·SPF·DKIM 불변)
- **`work.haebollag.com`의 `재무` 카드(준비 중)는 이번 작업에서 바꾸지 않음** — 별도로 연결 예정

## 로컬에서 보기

```bash
cd /workspace/haebollag-finance
python3 -m http.server 8213
# 브라우저: http://127.0.0.1:8213/index.html
```

## 검증 실행

```bash
cd /workspace/haebollag-finance
LD_LIBRARY_PATH=/workspace/.local/sysroot/usr/lib/x86_64-linux-gnu python3 test/test_proto.py   # 로컬 274 PASS
LD_LIBRARY_PATH=/workspace/.local/sysroot/usr/lib/x86_64-linux-gnu python3 test/verify_live.py   # 라이브
```

## 프로토타입 요약 (전부 가상 샘플)

- **헤더**: `해볼락 재무` · 연도 드롭다운(`2027년 (기본)` / `2026년 · 읽기 전용`) · `주 관리자: himiki@haebollag.com (백승열)` · `샘플 데이터` · `샘플 체험 모드 · v0.2` · (2026년엔) `과거 자료 · 읽기 전용` · `‹ 업무 포털`(→ work.haebollag.com)
- **4탭**
  - `요약` — 카드 4(매출·비용·영업이익·부가세) + 손익계산서/재무상태표 바로가기 + 월별 막대 + 최근 5건
  - `거래내역` — 검색·필터(계정 37개 · 구분 6종) · `＋ 거래 입력` 바텀시트 (`입력 → 원장·요약·재무제표 즉시 반영`)
  - `재무제표` — **손익계산서** · **재무상태표** · **계정과목 38개**
  - `내보내기` — 2중 누적 백업 · 계정 분리 · 부가세 집계 · 보안 안내 · 샘플 체험 모드/Google 시트 연결 대기 안내
- **읽기 전용**: 2026년 선택 시 입력 버튼 `disabled` + 안내 배너, 거래 입력 시트 잠금
- **샘플 데이터**(전부 가상): 2027년 152건 / 2026년 133건
  - 2027 손익: 매출 ₩36,350,000 · 총수익 ₩61,167,500 · 비용 ₩58,939,000 · 영업이익 ₩2,228,500 · 부가세 ₩524,700
  - 2027 재무상태표: 자산 ₩38,348,500 = 부채 ₩39,720,000 + 자본 −₩1,371,500 (균형 ✓)
  - 2026 손익: 매출 ₩30,300,000 · 영업이익 −₩19,600,000 / 재무상태표: 자산 ₩33,400,000 = 부채 ₩38,000,000 + 자본 −₩4,600,000

## 주의 · 다음 단계

- 원본 엑셀 `26년 손익계산서(상반기 부가세 반영 버전) - 수정.xlsx`는 **읽지도 쓰지도 않았습니다.** (파일 ID·팀 폴더 경로 등 내부 설계 메모는 공개 저장소에 올리지 않는 `FINANCE-SPEC.md`에만 있습니다)
- 보관 위치(확정): 원본 = `himiki@haebollag.com` `내 드라이브/[해볼락 재무 원장]/` · 백업 #1 = 같은 폴더 `백업/YYYY/` · 백업 #2 = `admin@haebollag.com` `내 드라이브/[해볼락 재무 백업]/YYYY/`
- 주 관리자 = `himiki@haebollag.com` (백승열 · 주 관리자) · 백업 #2 = `admin@haebollag.com` (분리 보관, 그대로)
- **다음 단계(Google 시트 연결 후)**: Pickle에서 `himiki@haebollag.com` Google Drive를 `on`으로 켜면 → ① `내 드라이브/[해볼락 재무 원장]/2027년_해볼락_재무원장` Google Sheets 생성 + Apps Script 웹앱 · ② `집계_*`·`변경로그`·보호 범위 세팅 · ③ 2026 읽기 전용 브릿지(조회용 사본) · ④ 백업 #1(himiki)/#2(admin) 말일 트리거 · ⑤ 앱에 Google 로그인 연결
