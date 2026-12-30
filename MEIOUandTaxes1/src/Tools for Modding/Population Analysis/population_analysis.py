"""Population of a savegame by continent, region group, superregion, region and province, compared to history.

Usage (from anywhere, needs only Python 3):
    python population_analysis.py                     newest savegame
    python population_analysis.py Observer1720_02_01  a savegame by name, or a full path
    python population_analysis.py A B C               several, one report each

Writes to output/<savegame>/: report.html (read this one), groups.csv, continents.csv, game_continents.csv,
superregions.csv, regions.csv, provinces.csv. Ironman (binary) saves cannot be read.

Historical values: historical_groups.csv (edit the ranges there) and hyde_population.csv.
"""
import csv
import html
import io
import re
import sys
import zipfile
from bisect import bisect_right
from collections import Counter, defaultdict
from math import log2
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent.parent
SAVES = Path.home() / 'Documents/Paradox Interactive/Europa Universalis IV/save games'
REF_YEAR = 1720  # year of the ranges in historical_groups.csv
CLASSES = ['SF_Total', 'NM_Total', 'RE_Total', 'NO_Total', 'BG_Total', 'CL_Total']  # LT_Total is not part of Class_Total
KEYS = CLASSES + ['Class_Total', 'Class_Urban']
SUMS = ('game', 'provinces', 'urban', 'hyde_m', 'low', 'best', 'high')


def read_blocks(path):
    """name -> words inside its braces, for the map files"""
    text = re.sub(r'#.*', '', path.read_text(encoding='latin-1'))
    blocks = re.findall(r'(\w+)\s*=\s*\{((?:[^{}]|\{[^{}]*\})*)\}', text)
    return {n: re.findall(r'\w+', re.sub(r'color\s*=\s*\{[^}]*\}|areas\s*=', '', b)) for n, b in blocks}


def read_map():
    areas, regions, supers, conts = (read_blocks(SRC / 'map' / f'{n}.txt')
                                     for n in ('area', 'region', 'superregion', 'continent'))
    region = {int(p): r for r, al in regions.items() for a in al for p in areas.get(a, []) if p.isdigit()}
    superregion = {r: s for s, rl in supers.items() for r in rl}
    cont = {}
    for c, pl in conts.items():
        for p in pl:
            cont.setdefault(int(p), c)
    return region, superregion, cont


def open_save(path):
    if zipfile.is_zipfile(path):
        return io.TextIOWrapper(zipfile.ZipFile(path).open('gamestate'), encoding='latin-1')
    return open(path, encoding='latin-1')


def read_save(path):
    codes = dict(re.findall(r'^(\S+) : (\w+)', (SRC / 'keys.txt').read_text(encoding='latin-1'), re.M))
    wanted = {codes[k]: k for k in KEYS}
    provs, cur, in_vars, inside, date = {}, None, False, False, None
    if zipfile.is_zipfile(path):
        meta = zipfile.ZipFile(path).read('meta').decode('latin-1')
        date = re.search(r'^date=(\S+)', meta, re.M)[1]
    with open_save(path) as f:
        if not f.readline().startswith('EU4txt'):
            sys.exit(f'{path.name}: not a plain text save (ironman saves cannot be read)')
        for line in f:
            if not inside:
                if date is None and line.startswith('date='):
                    date = line.strip()[5:]
                inside = line.startswith('provinces={')
            elif line.startswith('countries={'):
                break
            elif line.startswith('-') and line.endswith('={\n'):
                cur = provs[int(line[1:-3])] = defaultdict(float, name='', owner='')
                in_vars = False
            elif cur is None:
                continue
            elif line.startswith('\t\tvariables={'):
                in_vars = True
            elif line.startswith('\t\t}'):
                in_vars = False
            elif in_vars:
                key, _, val = line.strip().partition('=')
                if key in wanted:
                    cur[wanted[key]] = float(val)
            elif line.startswith(('\t\tname=', '\t\towner=')):
                key, _, val = line.strip().partition('=')
                cur[key] = val.strip('"')
    total = sum(p['Class_Total'] for p in provs.values())
    parts = sum(p[k] for p in provs.values() for k in CLASSES)
    if not total or abs(total - parts) > total * 0.001:
        sys.exit(f'{path.name}: Class_Total ({total:.0f}) is not the sum of the classes ({parts:.0f}). '
                 'The save was probably made with another version of keys.txt.')
    return date, {i: p for i, p in provs.items() if p['Class_Total'] > 0}


def interpolate(points, year):
    years = sorted(points)
    if year <= years[0]:
        return points[years[0]]
    if year >= years[-1]:
        return points[years[-1]]
    i = bisect_right(years, year)
    a, b = years[i - 1], years[i]
    return points[a] + (points[b] - points[a]) * (year - a) / (b - a)


def read_csv(name):
    with open(HERE / name, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader((line for line in f if not line.startswith('#')), delimiter=';'))


def read_groups(year):
    """groups with their historical range moved to the year of the save, and region -> group"""
    hyde = defaultdict(dict)
    for r in read_csv('hyde_population.csv'):
        hyde[r['country']][int(r['year'])] = float(r['population']) / 1e6
    groups, group_of, used = [], {}, Counter()
    for g in read_csv('historical_groups.csv'):
        parts = []
        for part in g['hyde'].split('+'):
            country, _, share = part.partition('*')
            if country not in hyde or min(hyde[country]) > REF_YEAR:
                sys.exit(f'historical_groups.csv: no HYDE data for "{country}"')
            parts.append((country, float(share or 1)))
            used[country] += float(share or 1)
        g['hyde_m'], ref = (sum(interpolate(hyde[c], y) * s for c, s in parts) for y in (year, REF_YEAR))
        for k in ('low', 'best', 'high'):
            g[k] = float(g[k]) * g['hyde_m'] / ref
        if not g['low'] <= g['best'] <= g['high']:
            sys.exit(f'historical_groups.csv: low, best, high out of order in {g["group"]}')
        for r in g['regions'].split():
            if r + '_region' in group_of:
                sys.exit(f'historical_groups.csv: {r} is in two groups')
            group_of[r + '_region'] = g['group']
        groups.append(g)
    over = [c for c, s in used.items() if s > 1.001]
    if over:
        sys.exit(f'historical_groups.csv: shares add up to more than 1 for {over}')
    return groups, group_of


def read_mod_history(year):
    """province -> population (thousands) in the mod's own province history, which covers most of Europe"""
    out = {}
    for f in (SRC / 'history/provinces').glob('*.txt'):
        pid = re.match(r'\d+', f.name)
        points = defaultdict(float)
        for y, v in re.findall(r'^[^#\n]*starting_(?:rural|urban)_pop_(\d+)\s+value\s*=\s*([\d.]+)',
                               f.read_text(encoding='latin-1'), re.M):
            points[int(y)] += float(v)
        if pid and len(points) > 2:  # the full series from 1300 to 1850, not just a start value
            out[int(pid[0])] = interpolate(points, year)
    return out


def tally(provs, key):
    t = defaultdict(lambda: dict(provinces=0, pop=0.0, urban=0.0, mod=0.0, covered=0.0))
    for i, p in provs.items():
        r = t[key(i)]
        r['provinces'] += 1
        r['pop'] += p['Class_Total'] / 1000
        r['urban'] += p['Class_Urban'] / 1000
        if p['mod'] is not None:
            r['mod'] += p['mod'] / 1000
            r['covered'] += p['Class_Total'] / 1000
    for r in t.values():  # the mod's own figure only counts where it covers nearly everything
        if r['covered'] < 0.97 * r['pop']:
            r['mod'] = None
    return dict(sorted(t.items()))


def write(path, header, rows):
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(header)
        w.writerows([round(v, 3) if isinstance(v, float) else v for v in row] for row in rows)


def verdict(g):
    return 'too low' if g['game'] < g['low'] else 'too high' if g['game'] > g['high'] else 'in range'


def analyse(path):
    date, provs = read_save(path)
    year = int(date.split('.')[0])
    region, superregion, cont = read_map()
    groups, group_of = read_groups(year)
    mod = read_mod_history(year)
    for i, p in provs.items():
        p['region'] = region.get(i, 'none')
        p['super'] = superregion.get(p['region'], 'none')
        p['group'] = group_of.get(p['region'])
        p['cont'] = cont.get(i, 'none')
        p['mod'] = mod.get(i)
    lost = Counter(p['region'] for p in provs.values() if not p['group'])
    if lost:
        sys.exit(f'Populated regions missing in historical_groups.csv: {dict(lost)}')

    by_group = tally(provs, lambda i: provs[i]['group'])
    none = dict(provinces=0, pop=0.0, urban=0.0, mod=None)
    conts = {}
    for g in groups:
        r = by_group.get(g['group'], none)
        g.update(game=r['pop'], provinces=r['provinces'], urban=r['urban'], mod=r['mod'])
        c = conts.setdefault(g['continent'], dict(group=g['continent'], **dict.fromkeys(SUMS, 0)))
        for k in SUMS:
            c[k] += g[k]
    conts = list(conts.values())
    world = dict(group='World', **{k: sum(c[k] for c in conts) for k in SUMS})

    out = HERE / 'output' / path.stem
    out.mkdir(parents=True, exist_ok=True)
    head = ['name', 'provinces', 'game_m', 'urban_share', 'low_m', 'best_m', 'high_m', 'hyde_m', 'game_vs_best', 'verdict']

    def row(g):
        return [g['group'], g['provinces'], g['game'], g['urban'] / g['game'] if g['game'] else 0.0,
                g['low'], g['best'], g['high'], g['hyde_m'], g['game'] / g['best'], verdict(g)]
    write(out / 'continents.csv', head, [row(c) for c in conts + [world]])
    write(out / 'groups.csv', ['continent'] + head + ['mod_history_m', 'confidence', 'source'],
          [[g['continent']] + row(g) + [g['mod'], g['confidence'], g['source']] for g in groups])
    for name, key in (('game_continents', 'cont'), ('superregions', 'super')):
        write(out / f'{name}.csv', ['name', 'provinces', 'game_m', 'urban_share', 'mod_history_m'],
              [[k, r['provinces'], r['pop'], r['urban'] / r['pop'], r['mod']]
               for k, r in tally(provs, lambda i: provs[i][key]).items()])
    regs = tally(provs, lambda i: (provs[i]['group'], provs[i]['super'], provs[i]['region']))
    write(out / 'regions.csv', ['group', 'superregion', 'region', 'provinces', 'game_m', 'urban_share', 'mod_history_m'],
          [[*k, r['provinces'], r['pop'], r['urban'] / r['pop'], r['mod']] for k, r in regs.items()])
    write(out / 'provinces.csv',
          ['id', 'name', 'owner', 'game_continent', 'superregion', 'region', 'group', 'pop_k', 'urban_k', 'mod_history_k'],
          [[i, p['name'], p['owner'], p['cont'], p['super'], p['region'], p['group'], p['Class_Total'], p['Class_Urban'],
            p['mod']] for i, p in sorted(provs.items())])
    (out / 'report.html').write_text(report(path.stem, date, year, world, conts, groups, regs, provs), encoding='utf-8')

    print(f'\n{path.name}, {date}: {world["game"]:.1f} million people in {len(provs)} provinces\n')
    print(f'{"millions":32}{"game":>8}{"low":>8}{"best":>8}{"high":>8}   game/best')
    for g in [world] + conts + [None] + groups:
        print(f'{g["group"]:32}{g["game"]:8.1f}{g["low"]:8.1f}{g["best"]:8.1f}{g["high"]:8.1f}   '
              f'{g["game"] / g["best"]:<7.2f}{verdict(g)}' if g else '')
    print(f'\nReport: {out / "report.html"}')


CSS = '''body{font:15px/1.5 system-ui,sans-serif;max-width:1080px;margin:2rem auto;padding:0 1rem;background:#fff;color:#1c1f23}
h1{font-size:1.5rem;margin-bottom:.2rem}h2{font-size:1.15rem;margin-top:2.2rem}.note{color:#59626c}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:.3rem .5rem;border-bottom:1px solid #dfe3e7;text-align:right;white-space:nowrap}
th{position:sticky;top:0;background:#fff}th:first-child,td:first-child,.l{text-align:left}.src td{white-space:normal}
tr.c td{font-weight:600;background:#f3f5f7}.low{color:#a34a00}.high{color:#1f5fa8}.ok{color:#4c565f}svg{display:block}
@media(prefers-color-scheme:dark){body,th{background:#16191c;color:#e4e7ea}th,td{border-color:#333a41}
tr.c td{background:#20252a}.note,.ok{color:#a3adb7}.low{color:#f0a060}.high{color:#86b8f2}}'''
COLOR = {'too low': 'low', 'too high': 'high', 'in range': 'ok'}


def bar(g):
    """game / best on a log scale from 1/8 to 8, over a grey band for the historical range"""
    def x(v):
        return 90 + 30 * max(-3, min(3, log2(v / g['best']))) if v > 0 else 0
    v, lo, hi = x(g['game']), x(g['low']), x(g['high'])
    return (f'<svg class="{COLOR[verdict(g)]}" width="180" height="16" aria-hidden="true">'
            f'<rect x="{lo:.0f}" width="{max(hi - lo, 2):.0f}" height="16" fill="#8a949e" opacity=".35"/>'
            f'<line x1="90" x2="90" y2="16" stroke="currentColor"/>'
            f'<rect x="{min(v, 90):.0f}" y="5" width="{abs(v - 90):.0f}" height="6" fill="currentColor"/></svg>')


def report(name, date, year, world, conts, groups, regs, provs):
    e = html.escape

    def num(v, digits=1):
        return '' if v is None else f'{v:.{digits}f}'

    def tr(g, c=''):
        v = verdict(g)
        return (f'<tr class="{c}"><td>{e(g["group"])}</td><td>{num(g["game"])}</td><td>{num(g["best"])}</td>'
                f'<td>{num(g["low"])}–{num(g["high"])}</td><td>{num(g["hyde_m"])}</td><td>{num(g.get("mod"))}</td>'
                f'<td>{g["game"] / g["best"]:.2f}</td><td>{bar(g)}</td><td class="l {COLOR[v]}">{v}</td>'
                f'<td>{g.get("confidence", "")}</td></tr>')

    def short(region):
        return e(region.replace('_region', ''))
    main = tr(world, 'c') + ''.join(
        tr(c, 'c') + ''.join(tr(g) for g in groups if g['continent'] == c['group']) for c in conts)
    scaled = ''
    if year != REF_YEAR:
        scaled = f' The ranges were set for {REF_YEAR} and moved to {year} with the HYDE trend of each group.'
        if abs(year - REF_YEAR) > 50:
            scaled += ' That is a long way, so treat them as rough.'
    region_rows = ''.join(
        f'<tr><td>{short(k[2])}</td><td class="l">{e(k[0])}</td><td>{r["provinces"]}</td><td>{r["pop"]:.2f}</td>'
        f'<td>{num(r["mod"], 2)}</td><td>{r["urban"] / r["pop"]:.0%}</td></tr>' for k, r in regs.items())
    top = sorted(provs.items(), key=lambda x: -x[1]['Class_Total'])[:25]
    top_rows = ''.join(f'<tr><td>{e(p["name"])} ({i})</td><td class="l">{short(p["region"])}</td>'
                       f'<td>{p["Class_Total"]:.0f}</td></tr>' for i, p in top)
    sources = ''.join(f'<tr><td>{e(g["group"])}</td><td class="l">{e(g["source"])}</td></tr>' for g in groups)
    return f'''<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Population in {e(name)}</title><style>{CSS}</style>
<h1>Population in {e(name)}</h1>
<p class="note">{e(date)}: {world["game"]:.1f} million people in {len(provs)} provinces.
Historical estimate: {world["best"]:.0f} million ({world["low"]:.0f}–{world["high"]:.0f}).</p>
<h2>Continents and region groups</h2>
<p class="note">Millions of people. In the chart, the grey band is the historical range and the line is the best estimate.
Mod data is the population in the mod's own province history, shown where it covers the whole group.
Confidence goes from A (sources agree) to C (rough guess).{scaled}</p>
<table><tr><th>Group</th><th>Game</th><th>History</th><th>Range</th><th>HYDE</th><th>Mod data</th><th>Game ÷ history</th>
<th class="l">⅛ to 8 times</th><th class="l">Verdict</th><th>Confidence</th></tr>{main}</table>
<h2>Game regions</h2>
<table><tr><th>Region</th><th class="l">Group</th><th>Provinces</th><th>Game, millions</th><th>Mod data, millions</th><th>Urban</th></tr>{region_rows}</table>
<h2>Largest provinces</h2>
<table><tr><th>Province</th><th class="l">Region</th><th>Thousands</th></tr>{top_rows}</table>
<h2>Basis of the historical ranges</h2><p class="note">Millions of people.</p>
<table class="src">{sources}</table></html>'''


def find(arg):
    for p in (Path(arg), SAVES / arg, SAVES / f'{arg}.eu4'):
        if p.is_file():
            return p
    sys.exit(f'Savegame not found: {arg}')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    for save in [find(a) for a in sys.argv[1:]] or [max(SAVES.glob('*.eu4'), key=lambda p: p.stat().st_mtime)]:
        analyse(save)
