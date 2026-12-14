from flask import Flask, render_template, request, redirect, url_for, flash, make_response, send_file
import sqlite3, json, csv, io, re
from pathlib import Path
from statistics import NormalDist
from markupsafe import Markup, escape

BASE = Path(__file__).resolve().parent
DB = BASE / 'proyek_rumah.db'
import os

app = Flask(__name__)
app.secret_key = os.environ.get(
    'SECRET_KEY',
    'kunci-lokal-untuk-pengembangan'
)
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024

SEED = [
    ('A','Persiapan lahan','-',2,1,2,3),
    ('B','Pembersihan lahan','A',3,2,3,4),
    ('C','Pengukuran dan pemasangan bouwplank','B',2,1,2,3),
    ('D','Penggalian pondasi','C',4,3,4,6),
    ('E','Pembuatan pondasi','D',7,5,7,10),
    ('F','Pemasangan sloof','E',4,3,4,6),
    ('G','Pemasangan kolom','F',5,4,5,7),
    ('H','Pemasangan dinding','G',10,8,10,14),
    ('I','Pemasangan ring balok','H',4,3,4,6),
    ('J','Pemasangan rangka atap','I',5,4,5,7),
    ('K','Pemasangan penutup atap','J',4,3,4,6),
    ('L','Instalasi listrik','H',5,3,5,8),
    ('M','Pemasangan pintu dan jendela','K',3,2,3,5),
    ('N','Pemasangan lantai dan plafon','K,L',8,6,8,11),
    ('O','Pengecatan dan finishing','M,N',7,5,7,10),
]

def bulat(x):
    """Bulatkan ke bilangan bulat terdekat (0,5 ke atas dibulatkan naik)."""
    import math
    return int(math.floor(float(x) + 0.5))

app.jinja_env.filters['bulat'] = bulat

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute('''CREATE TABLE IF NOT EXISTS project (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT,
            start_date TEXT, target_days INTEGER NOT NULL DEFAULT 70, unit TEXT DEFAULT 'hari')''')
        con.execute('''CREATE TABLE IF NOT EXISTS activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL, predecessors TEXT DEFAULT '', duration REAL NOT NULL,
            a REAL NOT NULL, m REAL NOT NULL, b REAL NOT NULL)''')
        if con.execute('SELECT COUNT(*) FROM project').fetchone()[0] == 0:
            con.execute('INSERT INTO project(name,description,start_date,target_days,unit) VALUES(?,?,?,?,?)',
                ('Pembangunan Rumah Tinggal Sederhana','Pembangunan satu unit rumah tinggal sederhana. Data awal dapat disesuaikan dengan kondisi proyek.','2026-11-12',70,'hari'))
        if con.execute('SELECT COUNT(*) FROM activity').fetchone()[0] == 0:
            con.executemany('INSERT INTO activity(code,name,predecessors,duration,a,m,b) VALUES(?,?,?,?,?,?,?)', SEED)


def get_project():
    with db() as con:
        return con.execute('SELECT * FROM project ORDER BY id LIMIT 1').fetchone()

def get_activities():
    with db() as con:
        rows = con.execute('SELECT * FROM activity ORDER BY code').fetchall()
    return [dict(r) for r in rows]

def parse_preds(value):
    return [x.strip().upper() for x in (value or '').replace(';', ',').split(',') if x.strip() and x.strip() != '-']

def topo_sort(acts):
    by = {a['code']: a for a in acts}
    indeg = {c: 0 for c in by}; succ = {c: [] for c in by}
    for a in acts:
        for p in parse_preds(a['predecessors']):
            if p not in by: raise ValueError(f"Predecessor {p} pada aktivitas {a['code']} tidak ditemukan.")
            indeg[a['code']] += 1; succ[p].append(a['code'])
    queue = [c for c in by if indeg[c] == 0]; order = []
    while queue:
        c = queue.pop(0); order.append(c)
        for s in succ[c]:
            indeg[s] -= 1
            if indeg[s] == 0: queue.append(s)
    if len(order) != len(by): raise ValueError('Hubungan predecessor membentuk siklus. Periksa kembali data aktivitas.')
    return by, succ, order

def analyze(acts, duration_key='duration'):
    if not acts: return {'rows': [], 'duration': 0, 'critical': [], 'paths': [], 'error': 'Belum ada aktivitas.'}
    by, succ, order = topo_sort(acts)
    rnd = bulat if duration_key == 'duration' else (lambda x: round(float(x), 4))
    dv = (lambda v: bulat(v)) if duration_key == 'duration' else (lambda v: float(v))
    es, ef = {}, {}
    for c in order:
        preds = parse_preds(by[c]['predecessors'])
        es[c] = max([ef[p] for p in preds], default=0)
        ef[c] = es[c] + dv(by[c][duration_key])
    total = max(ef.values())
    lf, ls = {}, {}
    for c in reversed(order):
        lf[c] = min([ls[s] for s in succ[c]], default=total)
        ls[c] = lf[c] - dv(by[c][duration_key])
    rows=[]
    for c in order:
        a=by[c]; slack=ls[c]-es[c]
        rows.append({**a,'duration':rnd(a[duration_key]),'es':rnd(es[c]),'ef':rnd(ef[c]),'ls':rnd(ls[c]),'lf':rnd(lf[c]),'slack':rnd(slack),'critical':abs(slack)<1e-7})
    critical_codes={r['code'] for r in rows if r['critical']}
    # Build all complete critical paths through critical activities.
    starts=[c for c in order if c in critical_codes and not any(p in critical_codes for p in parse_preds(by[c]['predecessors']))]
    paths=[]
    def walk(c,path):
        nxt=[s for s in succ[c] if s in critical_codes and abs(es[s]-ef[c])<1e-7]
        if not nxt:
            if abs(ef[c]-total)<1e-7: paths.append(path+[c])
        else:
            for s in nxt: walk(s,path+[c])
    for s in starts: walk(s,[])
    return {'rows':rows,'duration':rnd(total),'critical':sorted(critical_codes),'paths':paths,'order':order,'successors':succ}

def pert_analysis(acts, target):
    pert=[]
    for a in acts:
        te=(float(a['a'])+4*float(a['m'])+float(a['b']))/6
        var=((float(a['b'])-float(a['a']))/6)**2
        pert.append({**a,'te':te,'variance':var,'sd':var**0.5})
    result=analyze(pert,'te')
    by={a['code']:a for a in pert}
    critical=result.get('critical',[])
    variance=sum(by[c]['variance'] for c in critical)
    sd=variance**0.5
    z=(float(target)-result['duration'])/sd if sd else (float('inf') if target>=result['duration'] else float('-inf'))
    prob=NormalDist().cdf(z) if abs(z)!=float('inf') else (1.0 if z>0 else 0.0)
    return result,pert,variance,sd,z,prob


def fmt(v):
    """Format angka: bulat tanpa desimal, selain itu maksimal 2 desimal."""
    v = float(v)
    if abs(v - round(v)) < 1e-9: return str(int(round(v)))
    return ('%.2f' % v).rstrip('0').rstrip('.')

app.jinja_env.filters['fmt'] = fmt

def safe_analyze(acts, key='duration'):
    try: return analyze(acts, key)
    except ValueError as e: return {'rows': [], 'duration': 0, 'critical': [], 'paths': [], 'error': str(e)}

def pert_acts(acts):
    out = []
    for a in acts:
        te = (float(a['a']) + 4 * float(a['m']) + float(a['b'])) / 6
        var = ((float(a['b']) - float(a['a'])) / 6) ** 2
        out.append({**a, 'te': te, 'variance': var, 'sd': var ** 0.5})
    return out

def delay_simulation(acts, key, delayed_code, delay_days):
    """Simulasi keterlambatan mulai aktivitas tertentu sebesar delay_days hari."""
    base = analyze(acts, key)
    by, succ, order = topo_sort(acts)
    rnd = bulat if key == 'duration' else (lambda x: round(float(x), 4))
    dv = (lambda v: bulat(v)) if key == 'duration' else (lambda v: float(v))
    base_map = {r['code']: r for r in base['rows']}

    nes, nef = {}, {}
    for c in order:
        preds = parse_preds(by[c]['predecessors'])
        earliest = max([nef[p] for p in preds], default=0)
        if c == delayed_code:
            earliest += dv(delay_days)
        nes[c] = earliest
        nef[c] = nes[c] + dv(by[c][key])

    new_total = max(nef.values())
    nlf, nls = {}, {}
    for c in reversed(order):
        nlf[c] = min([nls[s] for s in succ[c]], default=new_total)
        nls[c] = nlf[c] - dv(by[c][key])

    rows, new_crit, impacted = [], [], []
    for c in order:
        b = base_map[c]
        nslack = nls[c] - nes[c]
        ncrit = abs(nslack) < 1e-7
        if ncrit:
            new_crit.append(c)
        shift = nes[c] - float(b['es'])
        if c != delayed_code and shift > 1e-7:
            impacted.append(c)
        rows.append({
            'code': c,
            'name': by[c]['name'],
            'duration': b['duration'],
            'es': b['es'],
            'ef': b['ef'],
            'nes': rnd(nes[c]),
            'nef': rnd(nef[c]),
            'shift': rnd(shift),
            'slack': b['slack'],
            'nslack': rnd(nslack),
            'critical': b['critical'],
            'ncritical': ncrit,
        })

    old_total = float(base['duration'])
    new_total_r = rnd(new_total)
    delta = rnd(float(new_total_r) - old_total)
    changed = abs(float(new_total_r) - old_total) > 1e-7
    target_row = base_map[delayed_code]
    slack_awal = float(target_row['slack'])

    if target_row['critical']:
        kind = 'kritis'
        why = f"Aktivitas {delayed_code} berada di jalur kritis (slack = 0), sehingga penundaan {fmt(delay_days)} hari langsung menambah total durasi proyek sebesar {fmt(delta)} hari."
    elif float(delay_days) <= slack_awal + 1e-7:
        kind = 'dalam_slack'
        why = f"Aktivitas {delayed_code} memiliki slack {fmt(slack_awal)} hari, sedangkan penundaan hanya {fmt(delay_days)} hari (masih dalam batas slack), sehingga total waktu selesai proyek tetap {fmt(old_total)} hari."
    else:
        kind = 'lewat_slack'
        why = f"Aktivitas {delayed_code} memiliki slack {fmt(slack_awal)} hari, tetapi ditunda {fmt(delay_days)} hari (melebihi slack sebesar {fmt(float(delay_days) - slack_awal)} hari), sehingga total durasi proyek mundur menjadi {fmt(new_total_r)} hari."

    return {
        'old': base['duration'],
        'new': new_total_r,
        'delta': delta,
        'changed': changed,
        'kind': kind,
        'why': why,
        'slack': target_row['slack'],
        'old_critical': base['critical'],
        'new_critical': sorted(new_crit),
        'impacted': impacted,
        'rows': rows,
    }

def pick_presets(acts, key):
    """Sediakan 3 contoh skenario otomatis: kritis, dalam slack, dan lewat slack."""
    res = safe_analyze(acts, key)
    rows = res.get('rows') or []
    crit = [r for r in rows if r.get('critical')]
    non_crit = [r for r in rows if not r.get('critical') and float(r.get('slack', 0)) >= 1]
    presets = []
    if crit:
        presets.append({'kind': 'kritis', 'code': crit[0]['code'], 'delay': 2})
    if non_crit:
        s1 = max(1, int(float(non_crit[0]['slack'])))
        presets.append({'kind': 'dalam_slack', 'code': non_crit[0]['code'], 'delay': s1})
        s2 = int(float(non_crit[-1]['slack'])) + 2
        presets.append({'kind': 'lewat_slack', 'code': non_crit[-1]['code'], 'delay': s2})
    return presets

def network_svg(result, unit='hari'):
    """Diagram AON melingkar empat kuadran: ES, EF, LS, LF."""
    rows = result.get('rows') or []
    if not rows:
        return Markup('<p class="muted">Belum ada aktivitas.</p>')

    by = {r['code']: r for r in rows}
    order = result.get('order') or list(by)
    preds = {c: [p for p in parse_preds(by[c].get('predecessors')) if p in by] for c in by}
    succ = {c: [] for c in by}
    for c in order:
        for p in preds[c]:
            succ[p].append(c)

    # Level setiap aktivitas ditentukan dari predecessor terpanjang.
    level = {}
    for c in order:
        level[c] = max((level[p] + 1 for p in preds[c]), default=0)

    layers = {}
    for c in order:
        layers.setdefault(level[c] + 1, []).append(c)  # kolom 0 disediakan untuk Start
    finish_col = max(layers, default=1) + 1
    layers[0] = ['__START__']
    layers[finish_col] = ['__FINISH__']

    R = 49
    col_gap = 218
    row_gap = 158
    pad_x = 92
    pad_y = 88
    cols = sorted(layers)
    max_count = max(len(layers[k]) for k in cols)
    width = max(760, pad_x * 2 + (len(cols) - 1) * col_gap)
    height = max(430, pad_y * 2 + (max_count - 1) * row_gap)

    pos = {}
    for idx, col in enumerate(cols):
        items = layers[col]
        # Posisi vertikal setiap kolom ditengahkan agar diagram seimbang.
        block_h = (len(items) - 1) * row_gap
        top = (height - block_h) / 2
        for j, code in enumerate(items):
            pos[code] = (pad_x + idx * col_gap, top + j * row_gap)

    starts = [c for c in order if not preds[c]]
    ends = [c for c in order if not succ[c]]
    start_node = {'code': '__START__', 'duration': 0, 'es': 0, 'ef': 0, 'ls': 0, 'lf': 0, 'slack': 0, 'critical': True}
    finish_node = {'code': '__FINISH__', 'duration': 0, 'es': result.get('duration', 0), 'ef': result.get('duration', 0), 'ls': result.get('duration', 0), 'lf': result.get('duration', 0), 'slack': 0, 'critical': True}
    node_data = {'__START__': start_node, '__FINISH__': finish_node, **by}
    critical = {r['code'] for r in rows if r.get('critical')}

    o = [f'<svg class="net-svg aon-circle-svg" xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Diagram jaringan proyek {escape(unit)}">']
    o.append("""<defs>
      <marker id="aon-arrow-normal" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 1 L9 5 L0 9 Z" fill="#e8edf3"/></marker>
      <marker id="aon-arrow-critical" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 1 L9 5 L0 9 Z" fill="#e5484d"/></marker>
    </defs>""")

    def add_edge(a, b, is_critical=False):
        x1, y1 = pos[a]
        x2, y2 = pos[b]
        dx, dy = x2 - x1, y2 - y1
        dist = max((dx * dx + dy * dy) ** 0.5, 1)
        ux, uy = dx / dist, dy / dist
        sx, sy = x1 + ux * (R + 3), y1 + uy * (R + 3)
        ex, ey = x2 - ux * (R + 10), y2 - uy * (R + 10)
        bend = dx * 0.44
        cls = 'aon-edge critical' if is_critical else 'aon-edge'
        marker = 'aon-arrow-critical' if is_critical else 'aon-arrow-normal'
        return f'<path class="{cls}" d="M{sx:.1f},{sy:.1f} C{sx+bend:.1f},{sy:.1f} {ex-bend:.1f},{ey:.1f} {ex:.1f},{ey:.1f}" marker-end="url(#{marker})"/>'

    # Garis normal digambar dahulu, lalu jalur kritis agar tetap terlihat jelas.
    normal_edges, critical_edges = [], []
    for c in starts:
        is_k = c in critical and abs(float(by[c]['es'])) < 1e-7
        (critical_edges if is_k else normal_edges).append(add_edge('__START__', c, is_k))
    for c in ends:
        is_k = c in critical and abs(float(by[c]['ef']) - float(result['duration'])) < 1e-7
        (critical_edges if is_k else normal_edges).append(add_edge(c, '__FINISH__', is_k))
    for c in order:
        for p in preds[c]:
            is_k = p in critical and c in critical and abs(float(by[c]['es']) - float(by[p]['ef'])) < 1e-7
            (critical_edges if is_k else normal_edges).append(add_edge(p, c, is_k))
    o.extend(normal_edges)
    o.extend(critical_edges)

    def sector(cx, cy, start_deg, end_deg, color):
        import math
        def point(rad, deg):
            ang = math.radians(deg - 90)
            return cx + rad * math.cos(ang), cy + rad * math.sin(ang)
        x1, y1 = point(R, start_deg); x2, y2 = point(R, end_deg)
        xi2, yi2 = point(23, end_deg); xi1, yi1 = point(23, start_deg)
        return (f'<path d="M{x1:.2f},{y1:.2f} A{R},{R} 0 0 1 {x2:.2f},{y2:.2f} '
                f'L{xi2:.2f},{yi2:.2f} A23,23 0 0 0 {xi1:.2f},{yi1:.2f} Z" fill="{color}" stroke="#ffffff" stroke-width="1.5"/>')

    for code in ['__START__'] + order + ['__FINISH__']:
        x, y = pos[code]
        r = node_data[code]
        is_milestone = code.startswith('__')
        label = 'Start' if code == '__START__' else ('Finish' if code == '__FINISH__' else code)
        ring = '#e5484d' if (is_milestone or r.get('critical')) else '#48b99b'
        o.append(f'<g class="aon-circle-node"><title>{escape(label)} · Durasi {fmt(r.get("duration", 0))} {escape(unit)} · Slack {fmt(r.get("slack", 0))}</title>')
        o.append(sector(x, y, 270, 360, '#79c7ed'))  # ES kiri atas
        o.append(sector(x, y, 0, 90, '#f3c653'))    # EF kanan atas
        o.append(sector(x, y, 180, 270, '#f08b78')) # LS kiri bawah
        o.append(sector(x, y, 90, 180, '#79d1b3'))  # LF kanan bawah
        o.append(f'<circle cx="{x}" cy="{y}" r="23" fill="#f8fafc" stroke="#ffffff" stroke-width="1.5"/>')
        o.append(f'<circle cx="{x}" cy="{y}" r="{R}" fill="none" stroke="{ring}" stroke-width="4"/>')
        o.append(f'<text class="aon-qval" x="{x-29}" y="{y-24}">{fmt(r.get("es", 0))}</text>')
        o.append(f'<text class="aon-qval" x="{x+29}" y="{y-24}">{fmt(r.get("ef", 0))}</text>')
        o.append(f'<text class="aon-qval" x="{x-29}" y="{y+29}">{fmt(r.get("ls", 0))}</text>')
        o.append(f'<text class="aon-qval" x="{x+29}" y="{y+29}">{fmt(r.get("lf", 0))}</text>')
        if is_milestone:
            o.append(f'<text class="aon-center-code milestone" x="{x}" y="{y-4}">{label}</text>')
            o.append(f'<text class="aon-center-dur" x="{x}" y="{y+12}">0</text>')
        else:
            o.append(f'<text class="aon-center-code" x="{x}" y="{y-4}">{escape(label)}</text>')
            o.append(f'<text class="aon-center-dur" x="{x}" y="{y+12}">{fmt(r.get("duration", 0))}</text>')
        o.append(f'<text class="aon-slack" x="{x}" y="{y+R+21}">Slack = {fmt(r.get("slack", 0))}</text>')
        o.append('</g>')
    o.append('</svg>')
    return Markup(''.join(o))

def network_context(acts):
    cpm=safe_analyze(acts); pres=safe_analyze(pert_acts(acts),'te')
    return {'cpm':cpm,'pert_res':pres,'cpm_svg':network_svg(cpm) if cpm['rows'] else Markup(''),'pert_svg':network_svg(pres) if pres['rows'] else Markup('')}

@app.route('/')
def dashboard():
    project=get_project(); acts=get_activities(); cpm=analyze(acts)
    pert, pacts, variance, sd, z, prob=pert_analysis(acts, project['target_days'])
    return render_template('dashboard.html',project=project,acts=acts,cpm=cpm,pert=pert,prob=prob,z=z)

@app.route('/project', methods=['GET','POST'])
def project_page():
    project=get_project()
    if request.method=='POST':
        name=request.form.get('name','').strip(); desc=request.form.get('description','').strip(); start=request.form.get('start_date',''); target=request.form.get('target_days','70')
        if not name or not target.isdigit() or int(target)<=0:
            flash('Nama proyek wajib diisi dan target hari harus berupa angka positif.','error')
        else:
            with db() as con: con.execute('UPDATE project SET name=?,description=?,start_date=?,target_days=?,unit=? WHERE id=?',(name,desc,start,int(target),request.form.get('unit','hari'),project['id']))
            flash('Informasi proyek berhasil disimpan.','success'); return redirect(url_for('project_page'))
    return render_template('project.html',project=project)

@app.route('/activities', methods=['GET','POST'])
def activities_page():
    if request.method=='POST':
        code=request.form.get('code','').strip().upper(); name=request.form.get('name','').strip(); pred=request.form.get('predecessors','').strip().upper(); vals=[]
        try:
            vals=[float(request.form[k]) for k in ('duration','a','m','b')]
            if not code or not name or any(v<=0 for v in vals): raise ValueError('Semua durasi harus lebih dari nol.')
            if not (vals[1] <= vals[2] <= vals[3]): raise ValueError('Estimasi harus memenuhi a ≤ m ≤ b.')
            existing=get_activities()
            if any(x['code']==code for x in existing): raise ValueError('Kode aktivitas sudah digunakan.')
            test=existing+[{'code':code,'name':name,'predecessors':pred,'duration':vals[0],'a':vals[1],'m':vals[2],'b':vals[3]}]
            topo_sort(test)
            with db() as con: con.execute('INSERT INTO activity(code,name,predecessors,duration,a,m,b) VALUES(?,?,?,?,?,?,?)',(code,name,pred, *vals))
            flash('Aktivitas berhasil ditambahkan.','success'); return redirect(url_for('activities_page'))
        except Exception as e: flash(str(e),'error')
    acts=get_activities(); nets=network_context(acts)
    return render_template('activities.html',acts=acts,**nets)

@app.post('/activities/delete/<int:aid>')
def delete_activity(aid):
    with db() as con:
        row=con.execute('SELECT code FROM activity WHERE id=?',(aid,)).fetchone()
        if row:
            code=row['code']; con.execute('DELETE FROM activity WHERE id=?',(aid,))
            # Remove deleted code from predecessor fields to avoid dangling references.
            rows=con.execute('SELECT id,predecessors FROM activity').fetchall()
            for r in rows:
                preds=[p for p in parse_preds(r['predecessors']) if p!=code]
                con.execute('UPDATE activity SET predecessors=? WHERE id=?',(','.join(preds),r['id']))
    flash('Aktivitas dihapus. Periksa kembali ketergantungan aktivitas berikutnya.','success')
    return redirect(url_for('activities_page'))

# ===================== Import / Template Excel =====================
HEADER_ALIASES = {
    'code': {'id', 'kode', 'code', 'kodeaktivitas'},
    'name': {'aktivitas', 'namaaktivitas', 'nama', 'pekerjaan', 'activity', 'name'},
    'predecessors': {'predecessor', 'predecessors', 'pendahulu', 'aktivitaspendahulu'},
    'a': {'a', 'aoptimis', 'aoptimistis', 'optimis', 'optimistis'},
    'm': {'m', 'mmodus', 'mpalingmungkin', 'modus', 'palingmungkin'},
    'b': {'b', 'bpesimis', 'bpesimistis', 'pesimis', 'pesimistis'},
    'duration': {'durasicpm', 'durasi', 'duration', 'durasihari'},
}

def _norm_header(v):
    return re.sub(r'[^a-z0-9]', '', str(v or '').lower())

def _to_number(v):
    if v is None or (isinstance(v, str) and not v.strip()): return None
    if isinstance(v, (int, float)): return float(v)
    return float(str(v).strip().replace(',', '.'))

def _read_sheet_rows(file_storage):
    """Baca baris dari file Excel (.xlsx/.xlsm via openpyxl, .xls via xlrd bila terpasang)."""
    filename = (file_storage.filename or '').lower()
    data = file_storage.read()
    if filename.endswith('.xls'):
        try:
            import xlrd
        except ImportError:
            raise ValueError('Format .xls lama belum didukung di server ini. Simpan ulang file sebagai .xlsx lalu unggah kembali.')
        try:
            sheet = xlrd.open_workbook(file_contents=data).sheet_by_index(0)
        except Exception:
            raise ValueError('File .xls tidak dapat dibaca. Pastikan file tidak rusak.')
        return [tuple(sheet.row_values(i)) for i in range(sheet.nrows)]
    try:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        return [tuple(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
    except ImportError:
        raise ValueError('Library openpyxl belum terpasang. Jalankan: pip install -r requirements.txt')
    except Exception:
        raise ValueError('File Excel tidak dapat dibaca. Pastikan formatnya .xlsx dan tidak rusak.')

def parse_activity_excel(file_storage, use_pert):
    rows = _read_sheet_rows(file_storage)
    # cari baris header (maksimal 10 baris pertama)
    header_idx, cols = None, {}
    for i, row in enumerate(rows[:10]):
        found = {}
        for j, cell in enumerate(row):
            n = _norm_header(cell)
            for key, aliases in HEADER_ALIASES.items():
                if n in aliases and key not in found: found[key] = j
        if 'code' in found and 'name' in found:
            header_idx, cols = i, found; break
    if header_idx is None:
        raise ValueError('Baris header tidak ditemukan. Pastikan ada kolom "ID" dan "Aktivitas" (unduh template untuk contoh).')
    need = ['a', 'm', 'b'] + ([] if use_pert else ['duration'])
    missing = [k for k in need if k not in cols]
    if missing:
        label = {'a': 'a (Optimis)', 'm': 'm (Modus)', 'b': 'b (Pesimis)', 'duration': 'Durasi CPM'}
        raise ValueError('Kolom wajib tidak ditemukan: ' + ', '.join(label[k] for k in missing) + '.')

    def cell(row, key):
        j = cols.get(key)
        return row[j] if j is not None and j < len(row) else None

    acts, errors, seen = [], [], set()
    for i, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        if all(c is None or str(c).strip() == '' for c in row): continue  # lewati baris kosong
        code = str(cell(row, 'code') or '').strip().upper()
        name = str(cell(row, 'name') or '').strip()
        preds = ','.join(parse_preds(str(cell(row, 'predecessors') or '')))
        try:
            if not code or not name: raise ValueError('ID dan Aktivitas wajib diisi')
            if len(code) > 8: raise ValueError(f'ID "{code}" terlalu panjang (maks. 8 karakter)')
            if code in seen: raise ValueError(f'ID "{code}" duplikat')
            try:
                a, m, b = (_to_number(cell(row, k)) for k in ('a', 'm', 'b'))
                dur = None if use_pert else _to_number(cell(row, 'duration'))
            except ValueError:
                raise ValueError('nilai durasi harus berupa angka')
            if a is None or m is None or b is None: raise ValueError('a, m, dan b wajib diisi')
            if not use_pert and dur is None: raise ValueError('Durasi CPM wajib diisi')
            if min(a, m, b) <= 0 or (dur is not None and dur <= 0): raise ValueError('durasi harus lebih dari nol')
            if not (a <= m <= b): raise ValueError('harus memenuhi a ≤ m ≤ b')
            if use_pert: dur = bulat((a + 4 * m + b) / 6)
        except ValueError as e:
            errors.append(f'Baris {i}: {e}.'); continue
        seen.add(code)
        acts.append({'code': code, 'name': name, 'predecessors': preds, 'duration': bulat(dur), 'a': bulat(a), 'm': bulat(m), 'b': bulat(b)})

    if errors:
        more = f' (+{len(errors) - 5} kesalahan lain)' if len(errors) > 5 else ''
        raise ValueError(' '.join(errors[:5]) + more)
    if not acts: raise ValueError('Tidak ada data aktivitas pada file Excel.')
    topo_sort(acts)  # validasi predecessor & siklus
    return acts

@app.post('/activities/import')
def import_activities():
    f = request.files.get('file')
    if not f or not f.filename:
        flash('Pilih file Excel terlebih dahulu.', 'error'); return redirect(url_for('activities_page'))
    if not f.filename.lower().endswith(('.xlsx', '.xlsm', '.xls')):
        flash('Format file tidak didukung. Gunakan file .xlsx atau .xls.', 'error'); return redirect(url_for('activities_page'))
    try:
        acts = parse_activity_excel(f, use_pert=bool(request.form.get('use_pert')))
    except ValueError as e:
        flash('Import dibatalkan, data lama tidak berubah. ' + str(e), 'error'); return redirect(url_for('activities_page'))
    with db() as con:
        con.execute('DELETE FROM activity')
        con.executemany('INSERT INTO activity(code,name,predecessors,duration,a,m,b) VALUES(:code,:name,:predecessors,:duration,:a,:m,:b)', acts)
    flash(f'Import berhasil: {len(acts)} aktivitas dimuat dari "{f.filename}".', 'success')
    return redirect(url_for('activities_page'))

@app.get('/activities/template.xlsx')
def download_template():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    wb = Workbook(); ws = wb.active; ws.title = 'Aktivitas'
    headers = ['ID', 'Aktivitas', 'Predecessor', 'a (Optimis)', 'm (Modus)', 'b (Pesimis)', 'Durasi CPM']
    ws.append(headers)
    for code, name, pred, dur, a, m, b in SEED: ws.append([code, name, '' if pred == '-' else pred, a, m, b, dur])
    side = Side(style='thin', color='E3E9EE')
    for c in ws[1]:
        c.font = Font(bold=True, color='FFFFFF'); c.fill = PatternFill('solid', fgColor='0D9488')
        c.alignment = Alignment(horizontal='center', vertical='center')
    for row in ws.iter_rows(min_row=1):
        for c in row: c.border = Border(top=side, bottom=side, left=side, right=side)
    for col, w in zip('ABCDEFG', (8, 38, 14, 13, 13, 13, 13)): ws.column_dimensions[col].width = w
    ws.row_dimensions[1].height = 24; ws.freeze_panes = 'A2'
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    return send_file(buf, as_attachment=True, download_name='template_aktivitas.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@app.errorhandler(413)
def too_large(e):
    flash('Ukuran file terlalu besar (maksimal 5 MB).', 'error'); return redirect(url_for('activities_page'))

@app.route('/cpm')
def cpm_page():
    try: result=analyze(get_activities()); return render_template('cpm.html',result=result)
    except Exception as e: flash(str(e),'error'); return redirect(url_for('activities_page'))

@app.route('/pert')
def pert_page():
    project=get_project(); result,acts,var,sd,z,prob=pert_analysis(get_activities(),project['target_days'])
    return render_template('pert.html',result=result,acts=acts,variance=var,sd=sd,z=z,prob=prob,project=project)

@app.route('/network')
def network_page():
    acts=get_activities()
    return render_template('network.html',acts=acts,**network_context(acts))

@app.route('/gantt')
def gantt_page():
    acts=get_activities()
    cpm=safe_analyze(acts); pres=safe_analyze(pert_acts(acts),'te')
    return render_template('gantt.html',cpm=cpm,pert_res=pres)

@app.route('/simulation', methods=['GET','POST'])
def simulation_page():
    acts=get_activities(); method=(request.values.get('method') or 'cpm').lower()
    if method not in ('cpm','pert'): method='cpm'
    key='duration' if method=='cpm' else 'te'
    work=acts if method=='cpm' else pert_acts(acts)
    base=safe_analyze(work,key); sim=None
    selected=request.values.get('code',''); delay=2
    if request.values.get('code'):
        try:
            delay=bulat(request.values.get('delay',2))
            if delay<=0: raise ValueError('Keterlambatan harus lebih dari 0 hari.')
            if selected not in {a['code'] for a in acts}: raise ValueError('Aktivitas tidak ditemukan.')
            sim=delay_simulation(work,key,selected,delay)
        except ValueError as e:
            flash(str(e),'error')
    return render_template('simulation.html',acts=acts,base=base,sim=sim,selected=selected,delay=delay,method=method,presets=pick_presets(work,key))

@app.route('/report')
def report_page():
    project=get_project(); acts=get_activities(); cpm=analyze(acts); pert,pacts,var,sd,z,prob=pert_analysis(acts,project['target_days'])
    return render_template('report.html',project=project,cpm=cpm,pert=pert,pacts=pacts,var=var,sd=sd,z=z,prob=prob)

@app.route('/export.csv')
def export_csv():
    result=analyze(get_activities()); output=io.StringIO(); writer=csv.writer(output)
    writer.writerow(['Kode','Nama Aktivitas','Predecessor','Durasi','ES','EF','LS','LF','Slack','Kritis'])
    for r in result['rows']: writer.writerow([r['code'],r['name'],r['predecessors'],r['duration'],r['es'],r['ef'],r['ls'],r['lf'],r['slack'],'Ya' if r['critical'] else 'Tidak'])
    response=make_response('\ufeff'+output.getvalue()); response.headers['Content-Type']='text/csv; charset=utf-8'; response.headers['Content-Disposition']='attachment; filename=laporan_proyek_rumah.csv'; return response

@app.route('/reset',methods=['POST'])
def reset_data():
    with db() as con:
        con.execute('DELETE FROM activity'); con.executemany('INSERT INTO activity(code,name,predecessors,duration,a,m,b) VALUES(?,?,?,?,?,?,?)',SEED)
    flash('Data contoh 15 aktivitas berhasil dikembalikan.','success'); return redirect(url_for('activities_page'))

@app.context_processor
def inject_globals(): return {'project_name':get_project()['name']}

init_db()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001, debug=False)