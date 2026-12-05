#!/usr/bin/env python3
"""Draws the live GitHub cards for the profile README, in the portfolio's theme.

Usage:
  GH_TOKEN=... GH_USER=name python scripts/profile_cards.py     # fetch from GitHub, then draw
  python scripts/profile_cards.py data.json                     # draw from a saved snapshot

Writes assets/gh-overview.svg, assets/gh-activity.svg, assets/gh-repos.svg and refreshes the
pinned links between the <!-- pinned:start --> and <!-- pinned:end --> markers in README.md.
Standard library only.
"""
import json, math, os, re, sys, textwrap, urllib.request
from collections import Counter
from datetime import datetime, timezone
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, 'assets')
README = os.path.join(ROOT, 'README.md')
FONT = "Geist,Inter,-apple-system,'Segoe UI','Helvetica Neue',Arial,sans-serif"
EASE = 'cubic-bezier(.22,1,.36,1)'

# Used only when a repo has no description on GitHub. Add a description on GitHub and it wins.
FALLBACK = {
    'datascience-portofolio': 'Jupyter notebooks on machine learning, data cleaning and analysis.',
    'portfolio-prototype': 'My portfolio website.',
}

QUERY = '''query($login:String!){user(login:$login){
 followers{totalCount}
 repositories(first:100,ownerAffiliations:OWNER,isFork:false,orderBy:{field:PUSHED_AT,direction:DESC}){nodes{name url description stargazerCount pushedAt primaryLanguage{name}}}
 pinnedItems(first:6,types:REPOSITORY){nodes{... on Repository{name}}}
 contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}}}'''
LEVELS = {'NONE': 0, 'FIRST_QUARTILE': 1, 'SECOND_QUARTILE': 2, 'THIRD_QUARTILE': 3, 'FOURTH_QUARTILE': 4}


# ---------------------------------------------------------------- data
def from_graphql(resp, login):
    u = resp['data']['user']
    cal = u['contributionsCollection']['contributionCalendar']
    return {
        'login': login,
        'followers': u['followers']['totalCount'],
        'repos': [{'name': r['name'], 'url': r['url'], 'description': r['description'] or '',
                   'language': (r['primaryLanguage'] or {}).get('name'), 'stars': r['stargazerCount'],
                   'pushed': r['pushedAt']} for r in u['repositories']['nodes']],
        'pinned': [n['name'] for n in u['pinnedItems']['nodes'] if n],
        'total': cal['totalContributions'],
        'weeks': [[[d['date'], d['contributionCount'], LEVELS[d['contributionLevel']]] for d in w['contributionDays']]
                  for w in cal['weeks']],
        'updated': datetime.now(timezone.utc).isoformat(),
    }


def fetch(login, token):
    req = urllib.request.Request(
        'https://api.github.com/graphql',
        data=json.dumps({'query': QUERY, 'variables': {'login': login}}).encode(),
        headers={'Authorization': f'bearer {token}', 'User-Agent': 'profile-cards'})
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.load(r)
    if resp.get('errors') or not resp.get('data', {}).get('user'):
        raise SystemExit(f'GitHub API error: {resp.get("errors")}')
    return from_graphql(resp, login)


# ---------------------------------------------------------------- drawing helpers
STAR = 'M36.23 0.00 L38.99 30.50 L13.74 12.88 L0.00 37.12 L27.54 50.00 L0.00 62.83 L13.74 87.06 L38.93 69.44 L36.23 99.94 L63.77 99.94 L61.01 69.50 L86.20 87.12 L100.00 62.83 L72.46 49.94 L100.00 37.12 L86.26 12.88 L61.07 30.56 L63.77 0.00Z'
TW = 'M50 0C51.5 38 62 48.5 100 50C62 51.5 51.5 62 50 100C48.5 62 38 51.5 0 50C38 48.5 48.5 38 50 0Z'
PATHS = {'star': STAR, 'twinkle': TW}
CSS = f'''
text{{font-family:{FONT}}}
.spin{{transform-box:fill-box;transform-origin:center;animation:spin 60s linear infinite}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}
.tw{{transform-box:fill-box;transform-origin:center;animation:tw 2.6s ease-in-out infinite}}
@keyframes tw{{0%,100%{{opacity:.3;transform:scale(.65)}}50%{{opacity:1;transform:scale(1)}}}}
.rise{{animation:rise .9s {EASE} both}}
@keyframes rise{{from{{opacity:0;transform:translateY(24px)}}}}
.fade{{animation:fade .6s ease-out both}}
@keyframes fade{{from{{opacity:0}}}}
.bar{{transform-box:fill-box;transform-origin:left center;animation:grow 1s {EASE} both}}
@keyframes grow{{from{{transform:scaleX(0)}}}}
.pop{{transform-box:fill-box;transform-origin:center;animation:pop .85s cubic-bezier(.34,1.56,.64,1) both}}
@keyframes pop{{from{{opacity:0;transform:scale(.6) rotate(-10deg) translateY(24px)}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
'''
DEFS = '''
<linearGradient id="gl" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="100" y2="100"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#8d8d8d"/></linearGradient>
<linearGradient id="gt" x1="0" y1="0" x2="0" y2="1"><stop offset=".25" stop-color="#fff"/><stop offset="1" stop-color="#8d8d8d"/></linearGradient>
<linearGradient id="st" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".07"/><stop offset="1" stop-color="#fff" stop-opacity=".015"/></linearGradient>
<linearGradient id="bar" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#8d8d8d"/><stop offset="1" stop-color="#f4f4f4"/></linearGradient>
<linearGradient id="c0" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#c9c9c9"/></linearGradient>
<linearGradient id="c1" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#303030"/><stop offset="1" stop-color="#121212"/></linearGradient>
'''


def svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img">'
            f'<title>{escape(title)}</title><defs>{DEFS}<style>{CSS}</style></defs>'
            f'<rect width="{w}" height="{h}" fill="#0a0a0a"/><rect width="{w}" height="{h}" fill="url(#st)"/>{body}</svg>')


def shape(kind, x, y, size, fill='url(#gl)', spin=0, tw=False, op=1, delay=0):
    cls = 'spin' if spin else ('tw' if tw else '')
    style = f'animation-duration:{spin}s;' if spin else (f'animation-delay:{delay}s;' if tw else '')
    return (f'<g transform="translate({x} {y}) scale({size/100})" opacity="{op}" fill="{fill}">'
            f'<g class="{cls}" style="{style}"><path d="{PATHS[kind]}"/></g></g>')


def short(n):
    return f'{n/1000:.1f}k'.replace('.0k', 'k') if n >= 1000 else str(n)


def save(name, text):
    os.makedirs(ASSETS, exist_ok=True)
    with open(os.path.join(ASSETS, name), 'w', encoding='utf8') as f:
        f.write(text)


# ---------------------------------------------------------------- overview: numbers + languages
def overview(d):
    repos = [r for r in d['repos'] if r['name'] != d['login']]
    stats = [(len(d['repos']), 'public repositories'), (sum(r['stars'] for r in d['repos']), 'stars earned'),
             (d['followers'], 'followers'), (d['total'], 'contributions in the last year')]
    body = ''
    for i, (n, label) in enumerate(stats):
        x = 48 + i * 205
        body += (f'<text class="rise" style="animation-delay:{i*.1:.1f}s" x="{x}" y="84" font-size="56" font-weight="800" '
                 f'letter-spacing="-3" fill="url(#gt)">{short(n)}</text>')
        for j, line in enumerate(textwrap.wrap(label, 18)):
            body += f'<text x="{x}" y="{112+j*18}" font-size="14" fill="#8a8a8a">{escape(line)}</text>'
    body += '<rect x="48" y="156" width="804" height="1" fill="#fff" opacity=".1"/>'
    langs = Counter(r['language'] for r in repos if r['language'])
    total = sum(langs.values()) or 1
    top = langs.most_common(5)
    body += '<text x="48" y="190" font-size="14" fill="#8a8a8a">Languages, by repository</text>'
    peak = top[0][1] if top else 1
    for i, (name, n) in enumerate(top):
        y = 218 + i * 30
        w = max(8, 560 * n / peak)
        body += (f'<text x="48" y="{y+5}" font-size="15" fill="#f4f4f4">{escape(name)}</text>'
                 f'<rect x="200" y="{y-4}" width="560" height="8" rx="4" fill="#fff" opacity=".07"/>'
                 f'<rect class="bar" style="animation-delay:{.3+i*.1:.1f}s" x="200" y="{y-4}" width="{w:.0f}" height="8" rx="4" fill="url(#bar)"/>'
                 f'<text x="852" y="{y+5}" font-size="14" fill="#8a8a8a" text-anchor="end">{round(100*n/total)}%</text>')
    h = 218 + max(len(top), 1) * 30 + 24
    stamp = datetime.fromisoformat(d['updated']).strftime('%b %-d, %Y')
    body += (f'<text x="852" y="{h-14}" font-size="12" fill="#5c5c5c" text-anchor="end">Updated {stamp}</text>'
             + shape('twinkle', 836, 16, 22, tw=True) + shape('star', 794, 20, 22, spin=50, op=.9))
    summary = ', '.join(f'{short(n)} {l}' for n, l in stats)
    save('gh-overview.svg', svg(900, h, body, f'GitHub overview: {summary}'))


# ---------------------------------------------------------------- contribution calendar
def activity(d):
    cell, pitch, x0, y0 = 11, 14, 84, 52
    fills = ['#1f1f1f', '#3d3d3d', '#6e6e6e', '#a9a9a9', '#f4f4f4']
    body, last_month = '', None
    for wi, week in enumerate(d['weeks']):
        x = x0 + wi * pitch
        m = datetime.fromisoformat(week[0][0]).strftime('%b')
        ahead = d['weeks'][min(wi + 2, len(d['weeks']) - 1)][0][0]
        if m != last_month and datetime.fromisoformat(ahead).strftime('%b') == m:
            body += f'<text x="{x}" y="38" font-size="12" fill="#8a8a8a">{m}</text>'
        last_month = m
        cells = ''.join(f'<rect x="{x}" y="{y0+di*pitch}" width="{cell}" height="{cell}" rx="2.5" fill="{fills[lvl]}"/>'
                        for di, (_, _, lvl) in enumerate(week))
        body += f'<g class="fade" style="animation-delay:{wi*.02:.2f}s">{cells}</g>'
    for di, lab in ((1, 'Mon'), (3, 'Wed'), (5, 'Fri')):
        body += f'<text x="48" y="{y0+di*pitch+cell-1}" font-size="12" fill="#8a8a8a">{lab}</text>'
    base = y0 + 7 * pitch + 28
    body += f'<text x="48" y="{base}" font-size="15" fill="#f4f4f4">{d["total"]} contributions in the last year</text>'
    lx = 852 - 5 * 15 - 70
    body += f'<text x="{lx}" y="{base}" font-size="12" fill="#8a8a8a" text-anchor="end">Less</text>'
    for i, f in enumerate(fills):
        body += f'<rect x="{lx+8+i*15}" y="{base-10}" width="{cell}" height="{cell}" rx="2.5" fill="{f}"/>'
    body += f'<text x="{lx+8+5*15+4}" y="{base}" font-size="12" fill="#8a8a8a">More</text>'
    body += shape('twinkle', 836, 8, 20, tw=True, delay=1)
    save('gh-activity.svg', svg(900, base + 28, body, f'{d["total"]} GitHub contributions in the last year'))


# ---------------------------------------------------------------- featured repositories
def featured(d):
    by_name = {r['name']: r for r in d['repos']}
    picks = [by_name[n] for n in d['pinned'] if n in by_name]
    if len(picks) < 2:
        picks = [r for r in d['repos'] if r['name'] != d['login']][:6]
    picks = picks[:6]
    cw, ch, gap = 396, 116, 12
    rows = math.ceil(len(picks) / 2)
    h = 40 + rows * ch + (rows - 1) * gap + 40
    body = ''
    for i, r in enumerate(picks):
        row, col = divmod(i, 2)
        x, y = 48 + col * (cw + gap), 40 + row * (ch + gap)
        light = i == 0
        ink, mute = ('#0a0a0a', '#4a4a4a') if light else ('#f4f4f4', '#8a8a8a')
        name = r['name'] if len(r['name']) <= 30 else r['name'][:29] + '…'
        desc = r['description'] or FALLBACK.get(r['name'], '')
        lines = textwrap.wrap(desc, 54)[:2]
        if len(textwrap.wrap(desc, 54)) > 2:
            lines[1] = lines[1][:51] + '…'
        t = (f'<text x="{x+18}" y="{y+34}" font-size="17" font-weight="700" letter-spacing="-.3" fill="{ink}">{escape(name)}</text>'
             + ''.join(f'<text x="{x+18}" y="{y+56+j*18}" font-size="13" fill="{mute}">{escape(l)}</text>' for j, l in enumerate(lines)))
        foot = []
        if r['language']:
            foot.append(f'<circle cx="{x+22}" cy="{y+ch-18}" r="4" fill="{mute}"/>'
                        f'<text x="{x+34}" y="{y+ch-14}" font-size="12" fill="{mute}">{escape(r["language"])}</text>')
        if r['stars']:
            foot.append(shape('twinkle', x + 150, y + ch - 24, 12, fill=mute) +
                        f'<text x="{x+168}" y="{y+ch-14}" font-size="12" fill="{mute}">{r["stars"]}</text>')
        when = datetime.fromisoformat(r['pushed'].replace('Z', '+00:00')).strftime('%b %Y')
        foot.append(f'<text x="{x+cw-18}" y="{y+ch-14}" font-size="12" fill="{mute}" text-anchor="end">Updated {when}</text>')
        dist = math.hypot(col - .5, (row - (rows - 1) / 2) * 1.2) * .1
        body += (f'<g class="pop" style="animation-delay:{.15+dist:.2f}s"><rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="12" '
                 f'fill="url(#c{0 if light else 1})"/>{t}{"".join(foot)}</g>')
    save('gh-repos.svg', svg(900, h, body, 'Featured repositories: ' + ', '.join(r['name'] for r in picks)))
    return picks


def update_readme(picks, login):
    if not os.path.exists(README):
        return
    text = open(README, encoding='utf8').read()
    def link(r):
        url = r.get('url') or 'https://github.com/' + login + '/' + r['name']
        return '[' + r['name'] + '](' + url + ')'
    links = ' · '.join(link(r) for r in picks)
    block = f'<!-- pinned:start -->\n{links}\n<!-- pinned:end -->'
    new = re.sub(r'<!-- pinned:start -->.*?<!-- pinned:end -->', lambda _: block, text, flags=re.S)
    if new != text:
        open(README, 'w', encoding='utf8').write(new)


def main():
    if len(sys.argv) > 1:
        d = json.load(open(sys.argv[1], encoding='utf8'))
    else:
        d = fetch(os.environ['GH_USER'], os.environ['GH_TOKEN'])
    overview(d)
    activity(d)
    update_readme(featured(d), d['login'])


if __name__ == '__main__':
    main()
