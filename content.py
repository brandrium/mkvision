# 엠케이비젼학원 사이트에서 '학원이 관리 페이지에서 고치는 내용'을 채운다: 공지 띠·포스터·학교 목록·내신 분석지·학년별 수업 글.
# 깃허브 자동 작업(.github/workflows/blog.yml)이 하루 한 번(새벽 5시쯤) update.py보다 먼저 돌린다. 표준 라이브러리만 쓴다.
# 원본: 가맹모집홈페이지/tools/mkvision-content.py — 사이트 생성기가 content.py로 복사한다. 고칠 땐 원본을 고치고 생성기를 다시 돌린다.
# content.json = 처음 내용(우리가 적은 것). 학원이 저장한 종류는 서버(?a=content) 것이 이긴다. 서버를 못 읽으면 지난번에 읽은 것(content-live.json)을 쓴다.
# 하는 일: index.html의 <!--이름-->~<!--/이름--> 칸, naesin/<번호>/index.html, site.json의 pages(사이트맵에 들어갈 쪽).
# 시험: python3 content.py --live 예시.json  (서버 대신 파일을 읽는다)
import html, json, re, shutil, sys, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

e = html.escape
SUBJ = ['영어', '수학']
STEP = ['초등', '중등', '고등']
LEVELS = ['하', '중하', '중', '중상', '상', '최상']  # 영어·수학 같음(12-28 학원 답)
ID = re.compile(r'[a-z0-9][a-z0-9-]{0,59}')
DAY = re.compile(r'\d{4}-\d{2}-\d{2}')
PHOTO = re.compile(r'[A-Za-z0-9_-]{20,100}|img/[a-z0-9-]{1,40}\.(?:webp|jpg|png)')
LINK = re.compile(r'''#[a-z]{2,20}|blog/|https://[a-z0-9.-]+(?:[/?#][^\s"'<>\\`]*)?''', re.I)
STAR = re.compile(r'(?<![0-9A-Za-z)*])\*(?=\S)([^*\n]+?)\*')  # *강조*. '3*4*5'처럼 숫자에 붙은 별표는 그대로


def rich(t, tag='b'):
    return STAR.sub(rf'<{tag}>\1</{tag}>', e(t)).replace('\n', '<br>')


def plain(t):
    return STAR.sub(r'\1', t)


def full(n):
    """대평중 → 대평중학교, 영복여중 → 영복여자중학교"""
    return re.sub('여(?=[중고]$)', '여자', n) + {'중': '학교', '고': '등학교'}[n[-1]]


assert [full(n) for n in ('대평중', '영복여중', '동원동우고', '수원여고')] == ['대평중학교', '영복여자중학교', '동원동우고등학교', '수원여자고등학교']
assert rich('*가*나 3*4*5 <b>') == '<b>가</b>나 3*4*5 &lt;b&gt;'


def level(v):
    n = LEVELS.index(v) + 1
    return f'<span class="lv" role="img" aria-label="{len(LEVELS)}단계 중 {n}번째">' + ''.join(f'<i{" class=on" if i < n else ""}></i>' for i in range(len(LEVELS))) + '</span>'


# ── 읽기 ──
def ok(k, v):
    """모양이 안 맞으면 여기서 멈춘다(그 종류만 처음 내용을 쓴다)"""
    if k == 'notices':
        assert all(x['text'] and (not x['link'] or LINK.fullmatch(x['link'])) for x in v)
    elif k == 'posters':
        assert all(x['title'] and PHOTO.fullmatch(x['photo']) for x in v)
    elif k == 'schools':
        assert all(v[s] and all(n[-1] in '중고' for n in v[s]) for s in SUBJ)
    elif k == 'lessons':
        assert all(len(v[s]) == 3 and all(x['goal'] and x['book'] and x['way'] for x in v[s]) for s in SUBJ)
    elif k == 'sheet':
        assert v['subject'] in SUBJ and v['level'] in LEVELS and v['school'][-1] in '중고' and DAY.fullmatch(v['date'])
        assert sum(x['n'] for x in v['source']) == sum(x['n'] for x in v['area']) == v['total'] > 0, '문항 수 합이 총 문항과 다름'
    return v


def merge(base, live):
    c = dict(base)
    for k in ('notices', 'posters', 'schools', 'lessons'):
        if k in live:
            try:
                c[k] = ok(k, live[k])
            except Exception as x:
                print('건너뜀(형식):', k, repr(x))
    sheets = dict(base['sheets'])
    for i, d in (live.get('sheets') or {}).items():
        try:
            assert ID.fullmatch(i)
            if d.get('show') is False:
                sheets.pop(i, None)
            else:
                sheets[i] = ok('sheet', d)
        except Exception as x:
            print('건너뜀(형식):', i, repr(x))
    c['sheets'] = dict(sorted(sheets.items(), key=lambda x: (x[1]['date'], x[0]), reverse=True))  # 새 분석지 먼저
    lost = lambda s: sorted({d['school'] for d in c['sheets'].values() if d['subject'] == s} - set(c['schools'][s]))
    c['schools'] = {s: c['schools'][s] + lost(s) for s in SUBJ}  # 분석지가 있는 학교는 목록에서 빠져도 보인다
    return c


# ── 첫 화면 칸 ──
def now(x, today):
    return x.get('from', '') <= today and (not x.get('to') or today <= x['to'])


def until(x):
    return f' data-until="{e(x["to"])}"' if x.get('to') else ''


def notices(c, today):
    out = ''
    for x in c['notices']:
        if now(x, today):
            text = re.sub(r'\d{1,2}\.\d{1,2} ~ \d{1,2}\.\d{1,2}', r'<span class="nw">\g<0></span>', e(x['text']))
            tag, to = ('a', f' href="{e(x["link"])}"' + (' target="_blank" rel="noopener"' if x['link'].startswith('http') else '')) if x['link'] else ('p', '')
            out += f'<{tag} class="strip"{to}{until(x)}><b>공지</b><span>{text}</span>' + ('<span class="go">자세히 ›</span>' if x['link'] else '') + f'</{tag}>\n'
    return '\n' + out


def posters(c, today):
    src = lambda p: p if p.startswith('img/') else f'https://lh3.googleusercontent.com/d/{p}=w1600'
    size = lambda x: f' width="{x["w"]}" height="{x["h"]}"' if x.get('w') and x.get('h') else ''
    return ''.join(f'<a href="{e(src(x["photo"]))}" target="_blank" rel="noopener" data-p="{e(x["photo"])}" data-t="{e(x["title"])}"{until(x)}><img src="{e(src(x["photo"]))}"{size(x)} alt="{e(x["title"])} 포스터 크게 보기"></a>'
                   for x in c['posters'] if now(x, today))


def lessons(c, s):
    keys = (('학습 목표', 'goal'), ('교재 구성', 'book'), ('수업 및 관리 방식', 'way'))
    row = lambda t, x: f'          <li><h4>{t} {s}</h4><dl class="plan">' + ''.join(f'<div><dt>{a}</dt><dd>{rich(x[k], "strong")}</dd></div>' for a, k in keys) + '</dl></li>\n'
    return '\n' + ''.join(map(row, STEP, c['lessons'][s])) + '          '


def of(c, s, n):
    return [(i, d) for i, d in c['sheets'].items() if d['subject'] == s and d['school'] == n]


def first(c):
    """처음에는 분석지가 있는 첫 학교를 펼쳐 둔다"""
    return next(((s, n) for s in SUBJ for n in c['schools'][s] if of(c, s, n)), (SUBJ[0], c['schools'][SUBJ[0]][0]))


def schools(c):
    s0, n0 = first(c)

    def btn(s, n):
        k = len(of(c, s, n))
        return f'<button type="button" data-n="{e(full(n))}" aria-pressed="{str((s, n) == (s0, n0)).lower()}"{" class=has" if k else ""}>{e(n)}<small>{f"{k}건" if k else "준비 중"}</small></button>'

    def group(s, t, end):  # 중등·고등을 나누어 보인다(12-29 학원 제안)
        ns = [n for n in c['schools'][s] if n.endswith(end)]
        return f'\n        <h4>{t}</h4><div role="group" aria-label="{s} {t} 학교 고르기">{"".join(btn(s, n) for n in ns)}</div>' if ns else ''
    tabs = ''.join(f'<button type="button" data-k="{s}" aria-pressed="{str(s == s0).lower()}">{s}</button>' for s in SUBJ)
    return f'\n      <div class="subj" role="group" aria-label="과목 고르기">{tabs}</div>' + ''.join(
        f'\n      <div class="schs" data-k="{s}"{"" if s == s0 else " hidden"}>{group(s, "중등", "중")}{group(s, "고등", "고")}</div>' for s in SUBJ) + '\n    '


def found(c):
    s0, n0 = first(c)
    card = lambda i, d: (f'<a class="sheet" href="naesin/{i}/"><b>{e(d["grade"])} · {e(d["exam"])}</b><span class="d">난이도 {e(d["level"])} {level(d["level"])}</span>'
                         f'<span class="t">{e(plain(d["brief"] or d["review"]))}</span><span class="go">자세히 보기 ›</span></a>')
    res, none = '', not of(c, s0, n0)
    for s in SUBJ:
        for n in c['schools'][s]:
            k = of(c, s, n)
            if k:
                res += f'\n      <div data-r="{s}|{e(full(n))}"{"" if (s, n) == (s0, n0) else " hidden"}><h3>{e(full(n))} {s} 내신 분석지 총 <em>{len(k)}</em>건</h3>{"".join(card(*x) for x in k)}</div>'
    head = f'{e(full(n0))} {s0} 내신 분석지 준비 중' if none else ''
    return res + f'\n      <div data-r=""{"" if none else " hidden"}><h3>{head}</h3><p>분석지를 준비하고 있습니다. 시험 범위와 대비 방법은 전화나 카톡으로 물어보세요.</p></div>\n    '


# ── 분석지 쪽 ──
CSS = '''
/* 내신 분석지 */
.ns{max-width:1000px;padding-top:28px;padding-bottom:88px}
.back{display:inline-block;padding:10px 0;font-size:15px;font-weight:600;color:var(--acc);text-decoration:none}
.back:hover{text-decoration:underline}
.ns-h{display:grid;grid-template-columns:1fr auto;align-items:end;gap:20px 40px;padding-bottom:28px;border-bottom:2px solid var(--ink)}
.ns-h p{font-size:16px;font-weight:600;color:var(--ink2);margin-bottom:8px}
.ns-h h1{font-size:clamp(29px,4.4vw,44px);font-weight:800;line-height:1.25}
.kpi{display:flex;margin:0}
.kpi div{padding:0 24px}
.kpi div+div{border-left:1px solid var(--line)}
.kpi div:last-child{padding-right:0}
.kpi dt{font-size:14px;color:var(--ink2)}
.kpi dd{margin:0;font-size:25px;font-weight:700;line-height:1.35;white-space:nowrap}
.kpi small{display:block;font-size:14px;font-weight:500;color:var(--ink2)}
.ns section{padding-top:52px}
.ns h2{font-size:clamp(23px,2.9vw,29px);font-weight:800;text-wrap:balance}
.ns h3{font-size:18px;font-weight:700}
.ns ul{margin:10px 0 0;padding-left:20px;color:var(--ink2)}
.ns li+li{margin-top:5px}
.ns li b{color:var(--ink)}
.say{margin:18px 0 0;font-size:18px;line-height:1.75}
.two{display:grid;grid-template-columns:1fr 1fr;gap:32px 56px;margin-top:26px}
.two>div{border-top:1px solid var(--line);padding-top:18px}
/* 문항 구성: 길이는 문항 수, 진한 색은 학원이 굵게 적은 영역 */
.mix{display:grid;grid-template-columns:4fr 6fr;gap:32px 56px;margin-top:24px}
.seg{display:flex;gap:2px;margin-top:14px;font-size:14px;font-weight:700;line-height:28px;color:#fff}
.seg span{height:28px;padding-left:10px;border-radius:4px;background:#5f6a81;white-space:nowrap}
.seg span:first-child{background:var(--acc)}
.seg-k{display:flex;gap:18px;margin-top:8px;font-size:14.5px;color:var(--ink2)}
.seg-k span::before{content:"";display:inline-block;width:10px;height:10px;margin-right:6px;border-radius:2px;background:#5f6a81}
.seg-k span:first-child::before{background:var(--acc)}
.bars{width:100%;margin-top:8px;border-collapse:collapse}
.bars th{width:112px;padding:6px 0;text-align:left;font-size:15.5px;font-weight:500;color:var(--ink2);white-space:nowrap}
.bars td{padding:6px 0;font-weight:600}
.bars td>span{display:grid;grid-template-columns:1fr 54px;align-items:center;text-align:right;white-space:nowrap}
.bars i{height:16px;border-radius:0 4px 4px 0;background:#a9b1c2;transform-origin:left}
.bars .on th{font-weight:700;color:var(--ink)}
.bars .on i{background:var(--acc)}
.hint{margin-top:2px;font-size:14px;color:var(--ink2)}
.item{margin-top:20px;padding:26px 28px;background:var(--bg2);border-radius:12px}
.item .no{font-size:15px;font-weight:700;color:var(--acc)}
.item h3{margin-top:4px;font-size:20px}
.item>p:not(.no){margin-top:8px;color:var(--ink2)}
.item dl{margin:18px 0 0;padding-top:18px;border-top:1px solid #d3d9e4}
.item dt{font-weight:700}
.item dd{margin:4px 0 0;color:var(--ink2)}
.item dd+dt{margin-top:16px}
.ns .faq{margin-top:20px}
.sol{display:grid;grid-template-columns:5fr 7fr;gap:26px 48px;padding:4px 0 32px}
.faq .sol p{padding:0}
.faq .sol p+p{margin-top:12px}
.ns .road{list-style:none;margin:0;padding:0;counter-reset:s}
.road li{position:relative;padding:0 0 18px 42px;font-size:15px;line-height:1.5}
.ns .road li{margin:0}
.road li::before{counter-increment:s;content:counter(s);position:absolute;left:0;top:-2px;width:28px;height:28px;border:2px solid var(--acc);border-radius:50%;font-size:14px;font-weight:700;line-height:24px;text-align:center;color:var(--acc);background:#fff}
.road li::after{content:"";position:absolute;left:13px;top:28px;bottom:4px;width:2px;background:#c5d0ea}
.road li:last-child{padding-bottom:0}
.road li:last-child::before{content:"✓";background:var(--acc);color:#fff}
.road li:last-child::after{display:none}
.road b{display:block;font-size:16.5px}
.ns .trial{margin-top:56px}
.back.end{margin-top:20px}
@media (prefers-reduced-motion:no-preference){@supports (animation-timeline:view()){
  .bars i{animation:grow linear both;animation-timeline:view();animation-range:entry 0% cover 28%}
  @keyframes grow{from{transform:scaleX(0)}}
}}
@media (max-width:860px){
  .ns-h{grid-template-columns:1fr}
  .kpi div:first-child{padding-left:0}
}
@media (max-width:767px){
  .ns{padding-top:10px;padding-bottom:56px}
  .ns-h{padding-bottom:22px}
  .kpi{justify-content:space-between}
  .kpi div{padding:0 0 0 16px}
  .kpi dd{font-size:21px}
  .ns section{padding-top:42px}
  .say{font-size:17px}
  .two,.mix,.sol{grid-template-columns:1fr}
  .two{gap:24px}
  .item{padding:22px 20px}
}
'''


def sheet(idx, site, i, d, og):
    part = lambda a, b: idx[idx.index(a):idx.index(b, idx.index(a)) + len(b)]
    rel = lambda h: h.replace('href="#"', 'href="../../"').replace('href="#', 'href="../../#').replace('src="img/', 'src="../../img/')
    school, u = full(d['school']), f'{site}naesin/{i}/'
    ul = lambda xs: '<ul>' + ''.join(f'<li>{rich(x)}</li>' for x in xs) + '</ul>'
    para = lambda t: ''.join(f'<p>{rich(x.strip())}</p>' for x in re.split(r'\n+', t) if x.strip())
    top = max(d['area'], key=lambda x: x['n'])
    name = f'{school} {d["grade"]} {d["term"]} {d["subject"]} 내신 분석'
    desc = f'{d["exam"]} {d["subject"]} {d["total"]}문항의 출처·영역별 구성, 난이도, 주목할 유형과 준비 방법을 수원 정자동 엠케이비젼학원이 정리했습니다.'

    # 있는 칸만 보인다(서논술형·풀이순서·대표 문항·솔루션·커리큘럼은 비워 둘 수 있다)
    essay = f'<div><dt>서논술형</dt><dd>{e(d["essay"][0])}' + (f'<small>{e(d["essay"][1])}</small>' if d['essay'][1] else '') + '</dd></div>' if d['essay'][0] else ''
    bars = ''.join(f'<tr{" class=on" if x["name"] != plain(x["name"]) else ""}><th scope="row">{e(plain(x["name"]))}</th><td><span><i style="width:{x["n"] / top["n"] * 100:.4g}%"></i>{x["n"]}문항</span></td></tr>' for x in d['area'])
    hint = '<p class="hint">출제 유형을 바탕으로 예상한 실수입니다.</p>'
    more = ''.join(f'<div><h3>{t}</h3>{h}{ul(d[k])}</div>' for t, k, h in (('풀이순서', 'order', ''), ('자주 하는 실수', 'mistakes', hint)) if d[k])
    more = f'\n    <div class="two">{more}</div>' if more else ''
    items = ''.join(f'''<div class="item"><p class="no">{e(x['no'])}{' · ' + e(x['pt']) if x['pt'] else ''}</p><h3>{rich(x['title'])}</h3><p>{rich(x['about'])}</p>
      <dl><dt>해설</dt><dd>{rich(x['answer'])}</dd><dt>강사의 코멘트</dt><dd>{rich(x['note'])}</dd></dl></div>''' for x in d['items'])
    items = f'  <section>\n    <h2>대표 문항</h2>\n    {items}\n  </section>\n' if items else ''
    road = lambda st: '<ol class="road">' + ''.join(f'<li><b>{e(plain(x["a"]))}</b>{rich(x["b"])}</li>' for x in st) + '</ol>'
    sols = ''.join(f'<details{" open" if k == 0 else ""}><summary>{e(plain(x["q"]))}</summary><div class="sol">{road(x["steps"])}<div>{para(x["text"])}</div></div></details>' for k, x in enumerate(d['solutions']))
    sols = f'  <section>\n    <h2>MK가 제안하는 솔루션</h2>\n    <div class="faq">{sols}</div>\n  </section>\n' if sols else ''
    prog = ''.join(f'<div><h3>{e(plain(x["title"]))}</h3>{ul(x["lines"])}</div>' for x in d['program'])
    prog = f'    <div class="two">{prog}</div>\n' if prog else ''

    body = f'''<main id="main" class="wrap ns">
  <a class="back" href="../../#archive">‹ 내신 분석지 찾기로 돌아가기</a>
  <div class="ns-h">
    <div><p>{e(d['exam'])}</p><h1>{e(school)} {e(d['grade'])}<br>{e(d['term'])} {e(d['subject'])} 내신 분석</h1></div>
    <dl class="kpi"><div><dt>총 문항</dt><dd>{d['total']}문항</dd></div>{essay}<div><dt>난이도</dt><dd>{e(d['level'])}<small>{level(d['level'])}</small></dd></div></dl>
  </div>
  <section>
    <h2>담당 강사의 한줄평</h2>
    <p class="say">{rich(d['review'])}</p>
    <div class="two"><div><h3>출제 범위</h3>{ul(d['range'])}</div><div><h3>출제된 주요 {'어법 ' if d['subject'] == '영어' else ''}개념</h3>{ul(d['grammar'])}</div></div>
  </section>
  <section>
    <h2>{rich(d['headline']) or f"{d['total']}문항 중 {top['n']}문항이 {e(plain(top['name']))}에서 나왔습니다"}</h2>
    <div class="mix">
      <div><h3>출처별 구성</h3>
        <div class="seg">{''.join(f'<span style="flex:{x["n"]}">{x["n"]}문항</span>' for x in d['source'])}</div>
        <p class="seg-k">{''.join(f'<span>{e(plain(x["name"]))}</span>' for x in d['source'])}</p></div>
      <div><h3 id="area">영역별 구성</h3>
        <table class="bars" aria-labelledby="area"><tbody>{bars}</tbody></table></div>
    </div>
    <div class="two"><div><h3>주목할 만한 유형</h3>{ul(d['types'])}</div><div><h3>필요했던 실력</h3>{ul(d['skills'])}</div></div>{more}
  </section>
{items}{sols}  <section>
    <h2>다음 시험은 MK와 함께하세요</h2>
{prog}    <div class="trial"><div><h3>{e(school)} 시험 대비 상담</h3><p>학년과 과목을 알려 주시면 지금 실력부터 무료 레벨테스트로 봅니다.</p></div>
      <div class="cta"><a class="btn pri" href="tel:0507-1483-0272" data-call>전화 상담</a><a class="btn" href="https://open.kakao.com/o/sVJfqnJh" target="_blank" rel="noopener">카톡 상담</a></div></div>
    <a class="back end" href="../../#archive">‹ 내신 분석지 찾기로 돌아가기</a>
  </section>
</main>'''

    # 머리: 첫 화면이 시안(noindex)이면 이 쪽도 시안으로, 정식이면 정식 주소·아이콘·정보표를 붙인다
    draft = 'content="noindex"' in idx
    org = {'@id': site + '#org', '@type': 'EducationalOrganization', 'name': '엠케이비젼학원'}
    ld = {'@context': 'https://schema.org', '@type': 'Article', 'headline': name, 'description': desc, 'inLanguage': 'ko', 'datePublished': d['date']}
    if DAY.fullmatch(d.get('updated', '')):
        ld['dateModified'] = d['updated']
    ld |= {'mainEntityOfPage': u, 'image': og, 'author': org | {'url': site}, 'publisher': org}
    seo = '' if draft else (f'<link rel="canonical" href="{u}">\n<link rel="icon" href="/favicon.ico" sizes="16x16 32x32 48x48">\n<link rel="icon" href="/icon-192.png" type="image/png" sizes="192x192">\n'
                            '<link rel="apple-touch-icon" href="/apple-touch-icon.png">\n<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace('</', '<\\/') + '</script>\n')
    robots = '<meta name="robots" content="noindex">\n' if draft else ''
    band = part('<p class="draft">', '</p>') + '\n' if draft else ''
    track = (re.search(r'<script src="https://brandrium\.kr/t\.js"[^>]*></script>\n?', idx) or [''])[0]
    return f'''<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(name)} | 엠케이비젼학원</title>
<meta name="description" content="{e(desc)}">
{robots}<meta property="og:type" content="article">
<meta property="og:site_name" content="{'브랜드리움' if draft else '엠케이비젼학원'}">
<meta property="og:title" content="{'[시안] ' if draft else ''}{e(name)} | 엠케이비젼학원">
<meta property="og:description" content="{'브랜드리움이 원장님 확인용으로 만든 시안이며 공식 페이지가 아닙니다. ' if draft else ''}{e(d['exam'])} {e(d['subject'])} {d['total']}문항 분석입니다.">
<meta property="og:url" content="{u}">
<meta property="og:image" content="{og}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:locale" content="ko_KR">
<meta name="twitter:card" content="summary_large_image">
{seo}{idx[idx.index('<link rel="preconnect"'):idx.index('<style>')]}{part('<style>', '</style>').replace('</style>', CSS + '</style>')}
</head>
<body>
<a class="skip" href="#main">본문 바로가기</a>
{band}{rel(part('<header class="top">', '</header>'))}
{body}
{rel(part('<footer class="foot">', '</footer>'))}
{rel(part('<nav class="dock"', '</nav>'))}
{track}</body>
</html>
'''


def fill(root, site, base, live, today):
    """첫 화면과 분석지 쪽을 다 만들어 본 뒤에 한꺼번에 적는다(중간에 멈추면 아무것도 안 바뀐다). 돌려주는 것: 사이트맵에 넣을 [쪽, 날짜]"""
    c = merge(base, live)
    idx = (root / 'index.html').read_text(encoding='utf-8')
    for k, v in {'notices': notices(c, today), 'posters': posters(c, today), 'lessons-영어': lessons(c, '영어'), 'lessons-수학': lessons(c, '수학'), 'schools': schools(c), 'found': found(c)}.items():
        a, b = f'<!--{k}-->', f'<!--/{k}-->'
        assert idx.count(a) == idx.count(b) == 1, k
        idx = idx[:idx.index(a) + len(a)] + v + idx[idx.index(b):]
    out, box = {}, root / 'naesin'
    for i, d in list(c['sheets'].items()):
        # 분석지마다 만든 미리보기 그림(og.jpg)은 우리가 생성기를 돌릴 때만 생긴다. 없으면 첫 화면 그림
        out[i] = sheet(idx, site, i, d, f'{site}naesin/{i}/og.jpg' if (box / i / 'og.jpg').exists() else site + 'og.jpg')
    for i, h in out.items():
        (box / i).mkdir(parents=True, exist_ok=True)
        (box / i / 'index.html').write_text(h, encoding='utf-8')
    for d in list(box.iterdir()) if box.exists() else []:  # 숨기거나 지운 분석지
        if d.is_dir() and d.name not in out and ID.fullmatch(d.name):
            shutil.rmtree(d)
    (root / 'index.html').write_text(idx, encoding='utf-8')
    return [[f'naesin/{i}/', d.get('updated') or d['date']] for i, d in c['sheets'].items()]


def main():
    root = Path(__file__).resolve().parent
    conf, base = (json.loads((root / f).read_text(encoding='utf-8')) for f in ('site.json', 'content.json'))
    keep = root / 'content-live.json'
    live = json.loads(keep.read_text(encoding='utf-8')) if keep.exists() else {}
    try:
        if sys.argv[1:2] == ['--live']:
            j = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
        else:
            with urllib.request.urlopen(urllib.request.Request(conf['content'], headers={'User-Agent': 'Mozilla/5.0 (brandrium site updater)'}), timeout=30) as r:
                j = json.loads(r.read(8_000_000))
        if not isinstance(j, dict) or j.get('ok') is not True or 'msg' in j:  # msg: 이 기능이 없는 옛 서버의 '작동 중' 답
            raise ValueError(str(j)[:80])
        live = {k: j[k] for k in ('notices', 'posters', 'schools', 'lessons', 'sheets') if k in j}
    except Exception as x:
        print('관리 페이지 내용을 못 읽어 지난 내용 유지:', x)
    conf['pages'] = fill(root, conf['site'], base, live, datetime.now(timezone(timedelta(hours=9))).strftime('%Y-%m-%d'))
    keep.write_text(json.dumps(live, ensure_ascii=False, indent=1), encoding='utf-8')
    (root / 'site.json').write_text(json.dumps(conf, ensure_ascii=False, indent=1), encoding='utf-8')
    print('관리 내용 채움: 분석지', len(conf['pages']), '· 학원이 고친 종류', ', '.join(live) or '없음')


if __name__ == '__main__':
    main()
