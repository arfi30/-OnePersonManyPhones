#!/usr/bin/env python3
"""PS-02 ring view: one screen per flagged ring, for an analyst.

    python run.py --input testcases/applications.csv --output scores.csv --rings rings.json
    python ringview/make_ring_view.py --applications testcases/applications.csv \
           --rings rings.json --output ringview/ring_view.html

Writes one self-contained HTML file (no internet needed). Open it in any browser, pick a ring
on the left, and read: why it was flagged, the key numbers, the applications on the left
joined to the things they share on the right, when they applied, and the rows themselves.
"""
import argparse
import csv
import json

LABELS = {'account': 'Payout account', 'device': 'Phone', 'sim': 'SIM',
          'person': 'Same person, changed details'}

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ring view</title>
<style>
  :root { --bg:#f7f6f2; --card:#ffffff; --text:#1f1f1d; --muted:#6b6a65; --line:#dddbd2;
          --account:#c2491f; --device:#5a50c4; --sim:#0f7f5f; --person:#9a6208; --pick:#ecebe4; }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#191918; --card:#232322; --text:#eeeeea; --muted:#a3a29b; --line:#3a3a37;
            --account:#f0997b; --device:#afa9ec; --sim:#5dcaa5; --person:#efb04a; --pick:#30302e; } }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--text); font:15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
  .wrap { display:grid; grid-template-columns:260px minmax(0,1fr); gap:20px; max-width:1180px; margin:0 auto; padding:20px; }
  @media (max-width: 820px) { .wrap { grid-template-columns:minmax(0,1fr); } }
  h1 { font-size:22px; font-weight:600; margin:0; }
  h2 { font-size:14px; font-weight:600; margin:22px 0 8px; color:var(--muted); }
  .list { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:8px; align-self:start; max-height:92vh; overflow:auto; }
  .list p { margin:6px 8px 8px; font-size:13px; color:var(--muted); }
  .list button { display:block; width:100%; text-align:left; background:none; border:0; border-radius:8px; padding:8px 10px; color:var(--text); font:inherit; cursor:pointer; }
  .list button:hover, .list button[aria-current="true"] { background:var(--pick); }
  .list small { display:block; color:var(--muted); font-size:12.5px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:20px 22px; }
  .head { display:flex; justify-content:space-between; align-items:baseline; gap:12px; flex-wrap:wrap; }
  .badge { font-size:13px; padding:3px 10px; border-radius:8px; border:1px solid var(--account); color:var(--account); }
  .why { font-size:18px; margin:10px 0 16px; }
  .tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:10px; }
  .tile { background:var(--bg); border-radius:8px; padding:10px 12px; }
  .tile span { display:block; font-size:12.5px; color:var(--muted); }
  .tile b { font-size:22px; font-weight:600; }
  .legend { font-size:13px; color:var(--muted); margin:6px 0 0; }
  .legend i { display:inline-block; width:26px; border-top:3px solid; vertical-align:middle; margin:0 5px 0 12px; }
  svg { width:100%; height:auto; display:block; }
  svg text { fill:var(--text); font-size:12.5px; }
  svg .sub { fill:var(--muted); font-size:11.5px; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th, td { text-align:left; padding:5px 8px; border-bottom:1px solid var(--line); white-space:nowrap; }
  th { color:var(--muted); font-weight:500; }
  .scroll { overflow-x:auto; }
  .empty { color:var(--muted); }
</style>
</head>
<body>
<div class="wrap">
  <nav class="list" id="list" aria-label="Flagged rings"><p id="count"></p></nav>
  <main class="card" id="main"></main>
</div>
<script id="data" type="application/json">__DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById('data').textContent);
const LABELS = DATA.labels, NS = 'http://www.w3.org/2000/svg';
const DASH = {account:'', device:'7 4', sim:'2 4', person:'12 3 2 3'};
const LEGEND = {account:'payout account', device:'phone', sim:'SIM', person:'same person, changed details'};
const el = (tag, props, kids) => { const e = document.createElement(tag); Object.assign(e, props || {}); (kids || []).forEach(k => e.append(k)); return e; };
const sv = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
const short = id => '\u2022\u2022' + String(id).slice(-4);
const rupees = n => '\u20B9' + Math.round(n).toLocaleString('en-IN');
function spanText(a, b) { const h = (b - a) / 36e5; return h < 2 ? Math.round(h * 60) + ' minutes' : h < 48 ? Math.round(h) + ' hours' : Math.round(h / 24) + ' days'; }

function graph(ring) {
  const apps = ring.rows, ents = ring.shared, top = 30;
  const rowH = Math.max(26, Math.min(64, ents.length * 48 / apps.length));   // stretch the left column when many things are shared
  const y = {}; apps.forEach((a, i) => y[a.application_id] = top + i * rowH + rowH / 2);
  ents.forEach(e => e.y = e.application_ids.reduce((s, id) => s + y[id], 0) / e.application_ids.length);
  ents.sort((a, b) => a.y - b.y);
  const boxH = 40, gap = 8; let last = top - gap;
  ents.forEach(e => { e.y = Math.max(e.y, last + gap + boxH / 2); last = e.y + boxH / 2; });
  const H = Math.max(top + apps.length * rowH, last) + 16, W = 900;
  const svg = sv('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Applications on the left joined to what they share on the right'});
  svg.append(sv('text', {x: 0, y: 14, class: 'sub'}, 'Applications, earliest first'), sv('text', {x: 610, y: 14, class: 'sub'}, 'What they share'));
  ents.forEach(e => e.application_ids.forEach(id => svg.append(sv('line', {x1: 300, y1: y[id], x2: 606, y2: e.y, stroke: `var(--${e.type})`, 'stroke-width': 1.3, 'stroke-dasharray': DASH[e.type], opacity: 0.75}))));
  apps.forEach(a => {
    svg.append(sv('rect', {x: 0, y: y[a.application_id] - 10, width: 296, height: 20, rx: 6, fill: 'var(--bg)', stroke: 'var(--line)'}));
    svg.append(sv('text', {x: 8, y: y[a.application_id] + 4}, a.name.slice(0, 26)));
    svg.append(sv('text', {x: 288, y: y[a.application_id] + 4, 'text-anchor': 'end', class: 'sub'}, a.application_id));
  });
  ents.forEach(e => {
    svg.append(sv('rect', {x: 610, y: e.y - boxH / 2, width: 290, height: boxH, rx: 8, fill: 'var(--card)', stroke: `var(--${e.type})`, 'stroke-width': 1.5}));
    svg.append(sv('text', {x: 622, y: e.y - 3, style: 'font-weight:600'}, LABELS[e.type] + (e.type === 'person' ? '' : ' ' + short(e.id))));
    svg.append(sv('text', {x: 622, y: e.y + 13, class: 'sub'}, 'used by ' + e.application_ids.length + ' of these applications'));
  });
  return svg;
}

function timeline(ring) {
  const t = ring.rows.map(a => Date.parse(a.ts)), a = Math.min(...t), b = Math.max(...t), W = 900;
  const svg = sv('svg', {viewBox: `0 0 ${W} 46`, role: 'img', 'aria-label': 'When the applications were made'});
  svg.append(sv('line', {x1: 10, y1: 16, x2: W - 10, y2: 16, stroke: 'var(--line)', 'stroke-width': 2}));
  t.forEach(x => svg.append(sv('circle', {cx: 10 + (b > a ? (x - a) / (b - a) : 0.5) * (W - 20), cy: 16, r: 5, fill: 'var(--account)', opacity: 0.6})));
  const fmt = x => new Date(x).toLocaleString('en-IN', {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'});
  svg.append(sv('text', {x: 10, y: 40, class: 'sub'}, fmt(a)), sv('text', {x: W - 10, y: 40, 'text-anchor': 'end', class: 'sub'}, fmt(b)));
  return svg;
}

function show(ring) {
  const main = document.getElementById('main'); main.replaceChildren();
  const t = ring.rows.map(a => Date.parse(a.ts));
  const hard = ring.shared.filter(e => e.type !== 'person').length;
  const tile = (label, value) => el('div', {className: 'tile'}, [el('span', {textContent: label}), el('b', {textContent: value})]);
  main.append(
    el('div', {className: 'head'}, [el('h1', {textContent: 'Ring ' + ring.ring_id}), el('span', {className: 'badge', textContent: 'Ring score ' + ring.cluster_score.toFixed(2) + ' of 1'})]),
    el('p', {className: 'why', textContent: 'Why flagged: ' + ring.reason + '.'}),
    el('div', {className: 'tiles'}, [
      tile('Applications', ring.rows.length), tile('Different names', new Set(ring.rows.map(a => a.name.toLowerCase())).size),
      tile('Shared phones, SIMs, accounts', hard), tile('First to last', spanText(Math.min(...t), Math.max(...t))),
      tile('Total requested', rupees(ring.rows.reduce((s, a) => s + Number(a.amount), 0)))]),
    el('h2', {textContent: 'Who shares what'}));
  if (ring.shared.length) {
    main.append(graph(ring));
    const legend = el('p', {className: 'legend', textContent: 'Each line joins an application to something it shares:'});
    for (const k of ['account', 'device', 'sim', 'person']) if (ring.shared.some(e => e.type === k)) {
      const i = el('i'); i.style.borderTopColor = `var(--${k})`; i.style.borderTopStyle = k === 'account' ? 'solid' : 'dashed';
      legend.append(i, LEGEND[k]);
    }
    main.append(legend);
  } else main.append(el('p', {className: 'empty', textContent: 'These applications share no phone, SIM, account or identity. They were flagged only because so many arrived at once.'}));
  main.append(el('h2', {textContent: 'When they applied'}), timeline(ring), el('h2', {textContent: 'The applications'}));
  const cols = [['ts', 'Time'], ['application_id', 'Application'], ['name', 'Name'], ['dob', 'Date of birth'], ['pin_code', 'Pin code'], ['amount', 'Amount'], ['channel', 'Channel'], ['fraud_score', 'Fraud score']];
  const table = el('table', {}, [el('tr', {}, cols.map(c => el('th', {textContent: c[1]})))]);
  ring.rows.forEach(a => table.append(el('tr', {}, cols.map(c => el('td', {textContent: c[0] === 'amount' ? rupees(a.amount) : c[0] === 'ts' ? a.ts.replace('T', ' ') : (a[c[0]] ?? '')})))));
  main.append(el('div', {className: 'scroll'}, [table]));
  document.querySelectorAll('#list button').forEach(b => b.setAttribute('aria-current', b.dataset.id === ring.ring_id));
}

const list = document.getElementById('list');
document.getElementById('count').textContent = DATA.rings.length + ' rings flagged in ' + DATA.total.toLocaleString('en-IN') + ' applications, strongest first';
DATA.rings.forEach(r => { const b = el('button', {}, ['Ring ' + r.ring_id, el('small', {textContent: r.rows.length + ' applications \u00B7 score ' + r.cluster_score.toFixed(2)})]); b.dataset.id = r.ring_id; b.onclick = () => show(r); list.append(b); });
if (DATA.rings.length) show(DATA.rings[0]); else document.getElementById('main').append(el('p', {className: 'empty', textContent: 'No rings were flagged in this file.'}));
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--applications', required=True)
    ap.add_argument('--rings', required=True, help='the file written by run.py --rings')
    ap.add_argument('--scores', help='optional scores.csv, to show each fraud_score')
    ap.add_argument('--output', default='ring_view.html')
    a = ap.parse_args()

    with open(a.applications, encoding='utf-8-sig', newline='') as f:
        apps = {r['application_id']: r for r in csv.DictReader(f)}
    scores = {}
    if a.scores:
        with open(a.scores, encoding='utf-8', newline='') as f:
            scores = {r['application_id']: r['fraud_score'] for r in csv.DictReader(f)}
    with open(a.rings, encoding='utf-8') as f:
        rings = json.load(f)

    keep = ('application_id', 'ts', 'name', 'dob', 'pin_code', 'amount', 'channel')
    out = []
    for r in sorted(rings, key=lambda r: -r['cluster_score']):
        rows = sorted((apps[i] for i in r['application_ids']), key=lambda x: x['ts'])
        out.append({'ring_id': r['ring_id'], 'cluster_score': r['cluster_score'], 'reason': r['reason'],
                    'rows': [dict({k: x[k] for k in keep}, fraud_score=scores.get(x['application_id'], ''))
                             for x in rows],
                    'shared': [{'type': s['type'], 'id': s['id'], 'application_ids': s['application_ids']}
                               for s in r['shared_entities']]})
    data = json.dumps({'rings': out, 'total': len(apps), 'labels': LABELS}).replace('</', '<\\/')
    with open(a.output, 'w', encoding='utf-8') as f:
        f.write(PAGE.replace('__DATA__', data))
    print('%d rings written to %s' % (len(out), a.output))


if __name__ == '__main__':
    main()
