#!/usr/bin/env python3
"""해볼락 재무 `/api` 모의 백엔드 — `haebollag-finance/gas/Code.gs` + 실제 시트 집계 그리드 모양을 파이썬으로 재현.

Playwright `page.route('**/api', ...)` 에서 `handle(body)` 를 호출한다.
실제 Google Sheets·Apps Script·네트워크는 전혀 쓰지 않으며, 2027년 재무원장에 쓰기 요청도 보내지 않는다.
"""
import copy
import re

YEAR = 2027
KINDS = ['수입', '비용', '부가세', '자산', '부채', '자본']
METHODS = ['계좌이체', '카드', '세금계산서', '자동이체', '계좌입금', '현금', '기타']
ADMIN = ['himiki@haebollag.com']
USER_NAMES = {'himiki@haebollag.com': '백승열', 'admin@haebollag.com': '시스템 관리자'}

# (정렬, 계정과목, 구분, 부가세자동(비율), 묶음, 출처, 비고) — 실제 `계정과목` 시트(37개 드롭다운) 그대로
ACCOUNTS = [
    (2, '서비스수입', '수입', 0.1, '수입', '2026 시트명', '매출'),
    (3, '보조금수익', '수입', 0.0, '수입', '2026 시트명', ''),
    (4, '이자수익', '수입', 0.0, '수입', '2026 시트명', ''),
    (5, '잡이익', '수입', 0.0, '수입', '2026 시트명', ''),
    (6, '매입원가', '비용', 0.1, '매입·인건비', '2026 시트명', ''),
    (7, '상용임금', '비용', 0.0, '매입·인건비', '2026 시트명', ''),
    (8, '일용임금', '비용', 0.0, '매입·인건비', '2026 시트명', ''),
    (9, '복리후생비', '비용', 0.1, '운영비', '2026 시트명', ''),
    (10, '접대비', '비용', 0.1, '운영비', '2026 시트명', ''),
    (11, '개발비', '비용', 0.1, '운영비', '2026 시트명', ''),
    (12, '통신비', '비용', 0.1, '운영비', '2026 시트명', ''),
    (13, '세금과공과', '비용', 0.0, '운영비', '2026 시트명', ''),
    (14, '수도광열비', '비용', 0.0, '운영비', '2026 시트명', ''),
    (15, '임차료', '비용', 0.1, '운영비', '2026 시트명', ''),
    (16, '보험료', '비용', 0.0, '운영비', '2026 시트명', ''),
    (17, '감가상각비', '비용', 0.0, '운영비', '2026 시트명', '재무상태표에선 비품에서 차감'),
    (18, '소모품비', '비용', 0.1, '운영비', '2026 시트명', ''),
    (19, '광고선전비', '비용', 0.1, '운영비', '2026 시트명', ''),
    (20, '지급수수료', '비용', 0.1, '운영비', '2026 시트명', ''),
    (21, '운반비', '비용', 0.1, '운영비', '2026 시트명', ''),
    (22, '여비교통비', '비용', 0.0, '운영비', '2026 시트명', ''),
    (23, '이자비용', '비용', 0.0, '운영비', '2026 시트명', ''),
    (24, '기부금', '비용', 0.0, '운영비', '2026 시트명', ''),
    (25, '기타비용', '비용', 0.0, '운영비', '2026 시트명', ''),
    (26, '부가세매출', '부가세', 0.0, '부가세', '2026 시트명', '신고·납부 기록용'),
    (27, '부가세매입', '부가세', 0.0, '부가세', '2026 시트명', '신고·납부 기록용'),
    (28, '보통예금·현금', '자산', 0.0, '자산', '2027 신규', '대차 균형 잔액(§7.6)'),
    (29, '미수금', '자산', 0.0, '자산', '2027 신규', ''),
    (30, '재고자산', '자산', 0.1, '자산', '2027 신규', '물품구입비와 중복 여부 확인 필요(§8-7)'),
    (31, '임차보증금', '자산', 0.0, '자산', '2026 시트명', ''),
    (32, '물품구입비', '자산', 0.1, '자산', '2026 시트명', '재고성 구분'),
    (33, '비품(유형자산)', '자산', 0.1, '자산', '2027 신규', '감가상각비만큼 차감'),
    (34, '미지급금', '부채', 0.0, '부채', '2027 신규', ''),
    (35, '예수금(4대보험·원천세)', '부채', 0.0, '부채', '2027 신규', ''),
    (36, '선수금(보조금)', '부채', 0.0, '부채', '2027 신규', ''),
    (37, '대출금', '부채', 0.0, '부채', '2026 시트명', '상환은 적요에 "상환" 표기'),
    (38, '출자금', '자본', 0.0, '자본·순자산', '2026 시트명', 'v0.2에서 자본(순자산)으로 교정'),
]
ACC_BY_NAME = {a[1]: a for a in ACCOUNTS}
BS_ASSETS = ['보통예금·현금', '미수금', '재고자산', '임차보증금', '물품구입비', '비품(유형자산)']
BS_LIAB = ['미지급금', '예수금(4대보험·원천세)', '선수금(보조금)', '대출금']
BS_EQUITY = ['출자금', '이익잉여금(당기순이익)']


class ApiFail(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def valid_date(s):
    return bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(s or '')))


class MockFinanceApi:
    def __init__(self, email='himiki@haebollag.com', year=YEAR):
        self.email = email
        self.year = year
        self.entries = []       # {id,date,kind,account,desc,vendor,supply,vat,total,method,evidence,note,registrant,updatedAt}
        self.logs = []          # {time,email,id,action,before,after}
        self.calls = []
        self.requests = []
        self.force_status = None  # (http_status, obj)
        self.network_down = False
        self._seq = 0

    # ── helpers ────────────────────────────────────────────
    def _ok(self, data):
        return 200, {'ok': True, 'data': data}

    def _err(self, code, message):
        return 200, {'ok': False, 'error': {'code': code, 'message': message}}

    def _is_admin(self):
        return self.email.lower() in ADMIN

    def _registrant(self):
        return USER_NAMES.get(self.email.lower(), self.email.lower())

    def _public_entry(self, e):
        return {k: e.get(k, '') for k in ('id', 'date', 'kind', 'account', 'desc', 'vendor', 'supply', 'vat', 'total',
                                          'method', 'evidence', 'note', 'registrant', 'updatedAt')}

    def _options(self):
        return {
            'year': self.year, 'kinds': list(KINDS), 'methods': list(METHODS),
            'accounts': [
                {'name': a[1], 'kind': a[2], 'vatRate': a[3], 'vatRateText': f'{round(a[3]*100, 2)}%', 'vatAuto': a[3] > 0,
                 'group': a[4], 'source': a[5], 'note': a[6], 'sort': a[0]}
                for a in ACCOUNTS
            ],
        }

    # ── 집계 그리드 (실제 시트 배치 그대로) ────────────────
    def _grid_monthly(self):
        rows = [
            ['기준연도', self.year, '※ 수식 전용 — 거래내역에서 자동 집계 · 공급가액(부가세 제외) 기준'],
            ['월', '매출(서비스수입)', '보조금수익', '총수익(수입 전체)', '비용(비용 전체)', '영업이익(총수익−비용)'],
        ]
        mm = [[0, 0, 0, 0, 0] for _ in range(12)]
        for e in self.entries:
            mi = int(e['date'][5:7]) - 1
            if not (0 <= mi < 12):
                continue
            s = e['supply']
            if e['account'] == '서비스수입':
                mm[mi][0] += s
            if e['kind'] == '수입':
                mm[mi][2] += s
            if e['account'] == '보조금수익':
                mm[mi][1] += s
            if e['kind'] == '비용':
                mm[mi][3] += s
            mm[mi][4] = mm[mi][2] - mm[mi][3]
        for i in range(12):
            rows.append([f'{i+1}월'] + mm[i])
        tot = [sum(x[i] for x in mm) for i in range(5)]
        tot[4] = tot[2] - tot[3]
        rows.append(['합계'] + tot)
        return rows

    def _grid_by_account(self):
        rows = [
            ['기준연도', self.year, "※ 수식 전용 — 계정과목 이름은 '계정과목' 시트 B2:B38 참조"],
            ['번호', '계정과목', '구분', '1월', '2월', '3월', '4월', '5월', '6월', '7월', '8월', '9월', '10월', '11월', '12월',
             '연간 합계(공급가액)', '부가세 합계', '합계(부가세 포함)', '건수'],
        ]
        tot = [0] * 16
        for idx, a in enumerate(ACCOUNTS, 1):
            name, kind = a[1], a[2]
            months = [0.0] * 12
            vs = 0.0; cnt = 0
            for e in self.entries:
                if e['account'] != name:
                    continue
                mi = int(e['date'][5:7]) - 1
                months[mi] += e['supply']
                vs += e['vat']; cnt += 1
            annual = sum(months)
            total = annual + vs
            row = [str(idx), name, kind] + months + [annual, vs, total, cnt]
            if kind != '부가세':
                pass
            rows.append(row)
            rowvals = months + [annual, vs, total, cnt]
            for i in range(16):
                tot[i] += rowvals[i]
        rows.append(['', '합계(37개 계정)', ''] + tot)
        return rows

    def _grid_vat(self):
        rows = [
            ['기준연도', self.year, '※ 거래내역 H열(부가세) 기준 · 구분=부가세(신고·납부 기록) 거래는 제외'],
            ['기수', '기간', '매출세액(수입)', '매입세액(비용)', '매입세액(자산)', '매입세액 합계', '예상 납부세액'],
        ]
        def half(a, b):
            out = inc = ass = 0
            for e in self.entries:
                m = int(e['date'][5:7])
                if m < a or m > b:
                    continue
                if e['kind'] == '수입':
                    out += e['vat']
                elif e['kind'] == '비용':
                    inc += e['vat']
                elif e['kind'] == '자산':
                    ass += e['vat']
            return [out, inc, ass, inc + ass, out - (inc + ass)]
        h1 = half(1, 6); h2 = half(7, 12)
        rows.append(['1기', '1~6월'] + h1)
        rows.append(['2기', '7~12월'] + h2)
        rows.append(['합계', '연간'] + [h1[i] + h2[i] for i in range(5)])
        return rows

    def _grid_statement(self):
        rows = [
            ['기준연도', self.year, '※ 수식 전용 · 금액은 공급가액(부가세 제외) 기준'],
            [],
            ['■ 손익계산서 (공급가액 기준)'],
            ['구분', '계정과목', '금액', '묶음'],
        ]
        def sum_of(name):
            return sum(e['supply'] for e in self.entries if e['account'] == name)
        for a in ACCOUNTS:
            if a[2] == '수입':
                rows.append(['수입', a[1], sum_of(a[1]), '매출' if a[1] == '서비스수입' else '수입'])
        income_total = sum(e['supply'] for e in self.entries if e['kind'] == '수입')
        rows.append(['소계', '수입 합계', income_total, '총수익'])
        for a in ACCOUNTS:
            if a[2] == '비용':
                rows.append(['비용', a[1], sum_of(a[1]), a[4]])
        cost_total = sum(e['supply'] for e in self.entries if e['kind'] == '비용')
        rows.append(['소계', '비용 합계', cost_total, '매입·인건비 3 + 운영비 17'])
        net = income_total - cost_total
        rows.append(['영업이익', '당기순이익', net, '수입 합계 − 비용 합계 → 재무상태표 이익잉여금'])
        rows.append([])
        rows.append(['■ 재무상태표 (기말 잔액 = 기초 잔액 + 당기 증감)'])
        rows.append(['구분', '계정', '기초 잔액(입력)', '당기 증감(수식)', '기말 잔액(수식)', '계산 방식'])
        # 기초 잔액 0 (실제 시트 2026-12-29 현재 빈 원장)
        def moved(name):
            return sum(e['supply'] for e in self.entries if e['account'] == name)
        bs = {}
        noncash = ['미수금', '재고자산', '임차보증금', '물품구입비']
        for n in noncash:
            bs[n] = (0, moved(n))
        equip = moved('비품(유형자산)') - moved('감가상각비')
        bs['비품(유형자산)'] = (0, equip)
        for n in ('미지급금', '예수금(4대보험·원천세)', '선수금(보조금)'):
            bs[n] = (0, moved(n))
        bs['대출금'] = (0, -moved('대출금'))
        bs['출자금'] = (0, moved('출자금'))
        bs['이익잉여금(당기순이익)'] = (0, net)
        liab_total = sum(bs[n][0] + bs[n][1] for n in ('미지급금', '예수금(4대보험·원천세)', '선수금(보조금)', '대출금'))
        equity_total = (bs['출자금'][0] + bs['출자금'][1]) + (0 + net)
        noncash_total = sum(bs[n][0] + bs[n][1] for n in noncash + ['비품(유형자산)'])
        cash = (liab_total + equity_total) - noncash_total
        bs['보통예금·현금'] = (0, cash)
        assets_total = cash + noncash_total
        for n in BS_ASSETS:
            op, d = bs[n]
            if n == '보통예금·현금':
                rows.append(['자산', n, '—', '대차 균형', op + d, '대차 균형 잔액'])
            elif n == '비품(유형자산)':
                rows.append(['자산', n, op, d, op + d, '기초 + 취득 − 감가상각비 누계'])
            else:
                rows.append(['자산', n, op, d, op + d, '기초 + 해당 계정 거래(공급가액) 누계'])
        rows.append(['소계', '자산 합계', 0, 0, assets_total])
        for n in BS_LIAB[:3]:
            op, d = bs[n]
            rows.append(['부채', n, op, d, op + d, '기초 + 해당 계정 거래 누계'])
        op, d = bs['대출금']
        rows.append(['부채', '대출금', op, d, op + d, '기초 − 상환 누계(모두 상환으로 계산)'])
        rows.append(['소계', '부채 합계', 0, 0, liab_total])
        op, d = bs['출자금']
        rows.append(['자본', '출자금', op, d, op + d, '기초 + 납입 누계'])
        op, d = bs['이익잉여금(당기순이익)']
        rows.append(['자본', '이익잉여금(당기순이익)', op, d, op + d, '전기이월(기초) + 손익계산서 당기순이익'])
        rows.append(['소계', '자본 합계', 0, 0, equity_total])
        rows.append([])
        diff = assets_total - (liab_total + equity_total)
        ok = abs(diff) < 0.5
        rows.append(['검사', '자산 = 부채 + 자본', diff, '✓ 균형 일치' if ok else '⚠ 차이',
                     f'✓ 자산 = 부채 + 자본 · 균형 일치 (차이 {round(diff)})' if ok else f'⚠ 자산과 부채+자본 차이 {round(diff)}',
                     '차이 = 자산 합계 − (부채 합계 + 자본 합계)'])
        return rows

    def _grid_budget(self):
        rows = [
            ['기준연도', self.year, '※ 예산(C열)만 입력 · 집행은 거래내역에서 자동 집계(공급가액 기준)'],
            [],
            ["■ 예산 대비 집행 (총괄 4항목 — 앱 '예산현황'과 같은 기준)"],
            ['항목', '구성 계정', f'{self.year} 예산(입력)', '집행(공급가액)', '잔액(예산−집행)', '집행률'],
        ]
        def cost_of(names):
            return sum(e['supply'] for e in self.entries if e['kind'] == '비용' and e['account'] in names)
        income = sum(e['supply'] for e in self.entries if e['kind'] == '수입')
        labor = cost_of(['상용임금', '일용임금', '복리후생비'])
        direct = cost_of(['매입원가', '운반비'])
        total_cost = sum(e['supply'] for e in self.entries if e['kind'] == '비용')
        opex = total_cost - labor - direct
        rows.append(['수입 총계 (수익 전체)', '서비스수입 · 보조금수익 · 이자수익 · 잡이익', '', income])
        rows.append(['인건비 (상용·일용·복리후생)', '상용임금 · 일용임금 · 복리후생비', '', labor])
        rows.append(['매입·사업비 (매입원가·운반비)', '매입원가 · 운반비', '', direct])
        rows.append(['운영비 (그 외 비용)', '그 외 비용 계정 전체', '', opex])
        rows.append(['비용 합계', '인건비 + 매입·사업비 + 운영비', 0, total_cost])
        rows.append([])
        rows.append(['■ 참고 — 계정별 집행'])
        rows.append(['묶음', '계정과목', '집행(공급가액)', '건수'])
        for a in ACCOUNTS:
            rows.append([a[4], a[1], sum(e['supply'] for e in self.entries if e['account'] == a[1]), 0])
        return rows

    def _summary(self):
        return {'year': self.year, 'monthly': self._grid_monthly(), 'byAccount': self._grid_by_account(),
                'vat': self._grid_vat(), 'statement': self._grid_statement(), 'budget': self._grid_budget()}

    # ── writes ─────────────────────────────────────────────
    def _validate_entry(self, p, prev=None):
        p = p or {}
        base = prev or {}
        has = lambda k: k in p and p[k] is not None
        date = str(p.get('date', base.get('date', ''))).strip()
        if not valid_date(date):
            raise ApiFail('VALIDATION', '날짜를 YYYY-MM-DD 형식으로 입력해 주세요.')
        if date[:4] != str(self.year):
            raise ApiFail('VALIDATION', f'날짜는 {self.year}년 안에서만 입력할 수 있어요.')
        kind = str(p.get('kind', base.get('kind', ''))).strip()
        if kind not in KINDS:
            raise ApiFail('VALIDATION', '구분은 수입 · 비용 · 부가세 · 자산 · 부채 · 자본 중 하나여야 해요.')
        account = str(p.get('account', base.get('account', ''))).strip()
        acc = ACC_BY_NAME.get(account)
        if not acc:
            raise ApiFail('VALIDATION', f'계정과목을 계정과목 시트의 목록에서 골라 주세요: {account}')
        if acc[2] != kind:
            raise ApiFail('VALIDATION', f'{account}은 {kind} 구분에서만 쓸 수 있어요.')
        desc = str(p.get('desc', base.get('desc', ''))).strip()
        if not desc:
            raise ApiFail('VALIDATION', '적요를 입력해 주세요.')
        if len(desc) > 60:
            raise ApiFail('VALIDATION', '적요는 60자 이내로 입력해 주세요.')
        vendor = str(p.get('vendor', base.get('vendor', ''))).strip()
        if len(vendor) > 40:
            raise ApiFail('VALIDATION', '거래처는 40자 이내로 입력해 주세요.')
        if has('supply'):
            try:
                supply = float(str(p['supply']).replace(',', ''))
            except Exception:
                raise ApiFail('VALIDATION', '공급가액은 0 이상의 숫자로 입력해 주세요.')
            if supply < 0:
                raise ApiFail('VALIDATION', '공급가액은 0 이상의 숫자로 입력해 주세요.')
        else:
            supply = prev['supply'] if prev else None
        if supply is None:
            raise ApiFail('VALIDATION', '공급가액을 입력해 주세요.')
        supply = int(round(supply))
        vat_given = has('vat') and str(p.get('vat')).strip() != ''
        if vat_given:
            try:
                vat = float(str(p['vat']).replace(',', ''))
            except Exception:
                raise ApiFail('VALIDATION', '부가세는 0 이상의 숫자로 입력해 주세요.')
            if vat < 0:
                raise ApiFail('VALIDATION', '부가세는 0 이상의 숫자로 입력해 주세요.')
            vat = int(round(vat))
        else:
            vat = int(round(supply * acc[3]))
        method = str(p.get('method', base.get('method', ''))).strip()
        if method and method not in METHODS:
            raise ApiFail('VALIDATION', '결제수단은 계좌이체 · 카드 · 세금계산서 · 자동이체 · 계좌입금 · 현금 · 기타 중 하나여야 해요.')
        evidence = str(p.get('evidence', base.get('evidence', ''))).strip()
        note = str(p.get('note', base.get('note', ''))).strip()
        if len(note) > 80:
            raise ApiFail('VALIDATION', '비고는 80자 이내로 입력해 주세요.')
        return {'date': date, 'kind': kind, 'account': account, 'desc': desc, 'vendor': vendor,
                'supply': supply, 'vat': vat, 'total': supply + vat, 'method': method, 'evidence': evidence, 'note': note}

    def _next_id(self):
        mx = 0
        for e in self.entries:
            m = re.fullmatch(r'(\d{4})-(\d+)', e['id'])
            if m:
                mx = max(mx, int(m.group(2)))
        return '%d-%04d' % (self.year, mx + 1)

    def _append_log(self, tx_id, action, before, after):
        self.logs.append({'time': '2027-01-01 09:00', 'email': self.email.lower(), 'id': tx_id, 'action': action,
                          'before': before, 'after': after})

    def create_entry(self, payload):
        e = self._validate_entry(payload, None)
        e['id'] = self._next_id()
        e['registrant'] = self._registrant()
        e['updatedAt'] = '2027-01-01 09:00'
        self.entries.append(e)
        self._append_log(e['id'], '추가', None, self._public_entry(e))
        return {'entry': self._public_entry(e), 'changed': True}

    def update_entry(self, payload):
        pid = str((payload or {}).get('id', '')).strip()
        prev = next((e for e in self.entries if e['id'] == pid), None)
        if not prev:
            raise ApiFail('NOT_FOUND', f'거래를 찾을 수 없어요: {pid}')
        nxt = self._validate_entry(payload, prev)
        nxt['id'] = prev['id']
        nxt['registrant'] = prev.get('registrant', self._registrant())
        nxt['updatedAt'] = '2027-01-01 09:05'
        changes = [{'field': k, 'before': prev.get(k, ''), 'after': nxt.get(k, '')} for k in
                   ('date', 'kind', 'account', 'desc', 'vendor', 'supply', 'vat', 'total', 'method', 'evidence', 'note')
                   if str(prev.get(k, '')) != str(nxt.get(k, ''))]
        if not changes:
            raise ApiFail('VALIDATION', '바뀐 내용이 없어요.')
        prev.clear(); prev.update(nxt)
        self._append_log(pid, '수정', None, self._public_entry(prev))
        return {'entry': self._public_entry(prev), 'changes': changes, 'changed': True}

    def delete_entry(self, payload):
        pid = str((payload or {}).get('id', '')).strip()
        prev = next((e for e in self.entries if e['id'] == pid), None)
        if not prev:
            raise ApiFail('NOT_FOUND', f'거래를 찾을 수 없어요: {pid}')
        self.entries.remove(prev)
        self._append_log(pid, '삭제', self._public_entry(prev), None)
        return {'deleted': True, 'id': pid}

    def list_entries(self, payload):
        payload = payload or {}
        frm = str(payload.get('from') or '')
        to = str(payload.get('to') or '')
        kind = str(payload.get('kind') or '')
        account = str(payload.get('account') or '')
        q = str(payload.get('q') or '').lower()
        limit = max(1, min(5000, int(payload.get('limit') or 500)))
        out = []
        for e in self.entries:
            if frm and e['date'] < frm:
                continue
            if to and e['date'] > to:
                continue
            if kind and e['kind'] != kind:
                continue
            if account and e['account'] != account:
                continue
            if q and q not in ' '.join([e['desc'], e['vendor'], e['account'], e['note'], e['id']]).lower():
                continue
            out.append(e)
        out.sort(key=lambda x: (x['date'], x['id']), reverse=True)
        rows = [self._public_entry(x) for x in out[:limit]]
        return {'entries': rows, 'count': len(rows), 'total': len(out), 'year': self.year}

    def list_log(self, payload):
        limit = max(1, min(500, int((payload or {}).get('limit') or 50)))
        logs = list(reversed(self.logs))[:limit]
        return {'logs': logs, 'year': self.year}

    # ── dispatch ───────────────────────────────────────────
    def handle(self, body):
        action = str((body or {}).get('action') or '')
        payload = (body or {}).get('payload') or {}
        self.calls.append(action)
        self.requests.append((action, copy.deepcopy(payload)))
        if self.force_status is not None:
            return self.force_status
        try:
            if not self._is_admin():
                raise ApiFail('FORBIDDEN', f'이 계정은 해볼락 재무를 쓸 수 없어요: {self.email.lower()}')
            if action == 'me':
                return self._ok({'user': {'email': self.email.lower(), 'name': self._registrant(), 'isAdmin': True},
                                 'mode': 'PROD', 'year': self.year, 'serverTime': '2027-01-01T00:00:00.000Z',
                                 'version': '0.1-draft-2026-12-29'})
            if action == 'getOptions':
                return self._ok(self._options())
            if action == 'getSummary':
                return self._ok(self._summary())
            if action == 'listEntries':
                return self._ok(self.list_entries(payload))
            if action == 'listLog':
                return self._ok(self.list_log(payload))
            if action == 'createEntry':
                return self._ok(self.create_entry(payload))
            if action == 'updateEntry':
                return self._ok(self.update_entry(payload))
            if action == 'deleteEntry':
                return self._ok(self.delete_entry(payload))
            raise ApiFail('NOT_FOUND', '알 수 없는 요청이에요: ' + action)
        except ApiFail as e:
            return self._err(e.code, e.message)
