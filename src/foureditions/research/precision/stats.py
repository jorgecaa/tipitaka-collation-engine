"""Phase 7 of docs/planes/PLAN-precision-afirmaciones.md: statistics and report.

Every table comes from the versioned TSV/JSON of research/precision/ and from
nothing else (the plan's test):

- `sample.tsv` (stratum, witness of each claim);
- `copy_results.tsv` — verdict A, registered mode (matching.md §1–§7), the
  principal one; `copy_results_by_address.tsv` — mode by address (§8), as
  sensitivity, and its dated amendment `copy_results_by_address_bracket.tsv`
  (`bracket_check`: claims with no address read in their neighbours' bracket);
- `scan_results_ee.tsv` — verdict B for Eᵉ, registered; its dated amendment
  `scan_results_ee_amended.tsv` as sensitivity;
- `frame.json` (N_h, C0) and `frame_by_witness.json` (N_hw, C0);
- `sample_q.tsv` (the score `q` of each sampled claim's note).

The last two are written once by `--prepare` (from the frame at C0 through git
and from the study's XML, `dossier.STUDY_XML`).

Outcomes.  A: `match` = correct; `no match` and `E-CONV` = incorrect
(matching.md §6); anything else (`no unique site`, `no address`…) =
pending.  B: `match` = correct; `pending` and `no_scan` = pending (the AI never
says «incorrect»).  Each proportion is given three ways: among the
determinable (point estimate), pending counted incorrect (lower bound),
pending counted correct (upper bound).

    python -m foureditions.research.precision.stats --prepare   # once
    python -m foureditions.research.precision.stats            # tables + report
"""
import argparse
import collections
import csv
import json
import math
import os
import sys

import numpy as np
from scipy import stats as st

from foureditions.config.runtime import project_path
from foureditions.research.precision import sampling

OUT_DIR = sampling.OUT_DIR
REPORT = project_path('informes', 'INFORME-precision.md')
NUMBERS = os.path.join(OUT_DIR, 'stats.json')
FRAME_W = os.path.join(OUT_DIR, 'frame_by_witness.json')
SAMPLE_Q = os.path.join(OUT_DIR, 'sample_q.tsv')
C1 = '0ed48e6'
SIMULATIONS = 100_000
SEED = 20261114
ALPHA = 0.05
OK, WRONG, PENDING = 'ok', 'wrong', 'pending'
Q_GROUPS = [(0.0, 0.93, '< 0,93'), (0.93, 0.95, '0,93–0,95'), (0.95, 0.98, '0,95–0,98'),
            (0.98, 1.01, '≥ 0,98')]
WITNESSES = ('Ce', 'Ee', 'Se')
CATEGORIES = ('reading', 'addition', 'omission')
LEVELS = ('triple', 'double')
CAT_ES = {'reading': 'lectura', 'addition': 'adición', 'omission': 'omisión'}
LEVEL_ES = {'triple': 'triple (3/3)', 'double': 'doble (2/3)'}


# ─────────────────────────────────────────────── outcomes
def outcome_a(verdict):
    return OK if verdict == 'match' else WRONG if verdict in ('no match', 'E-CONV') else PENDING


def outcome_b(verdict):
    return OK if verdict == 'match' else WRONG if verdict == 'no match' else PENDING


# ─────────────────────────────────────────────── intervals
def clopper_pearson(x, n, alpha=ALPHA):
    if n == 0:
        return (math.nan, math.nan)
    lo = 0.0 if x == 0 else st.beta.ppf(alpha / 2, x, n - x + 1)
    hi = 1.0 if x == n else st.beta.ppf(1 - alpha / 2, x + 1, n - x)
    return (float(lo), float(hi))


def wilson(x, n, alpha=ALPHA):
    if n == 0:
        return (math.nan, math.nan)
    z = st.norm.ppf(1 - alpha / 2)
    p = x / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def newcombe(x1, n1, x2, n2, alpha=ALPHA):
    """Difference p1 − p2 with Newcombe's hybrid score interval (method 10)."""
    if not n1 or not n2:
        return (math.nan, math.nan, math.nan)
    p1, p2 = x1 / n1, x2 / n2
    l1, u1 = wilson(x1, n1, alpha)
    l2, u2 = wilson(x2, n2, alpha)
    d = p1 - p2
    return (d, d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2),
            d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2))


def cmh(tables):
    """Mantel–Haenszel over 2×2 tables [[a, b], [c, d]] (rows: group 1/2,
    columns: correct/incorrect): (chi-square with continuity correction,
    p-value, common odds ratio).  Tables with a zero margin are skipped."""
    num = den = var = or_n = or_d = 0.0
    used = 0
    for (a, b), (c, d) in tables:
        n = a + b + c + d
        r1, r2, c1, c2 = a + b, c + d, a + c, b + d
        if n < 2 or 0 in (r1, r2, c1, c2):
            continue
        used += 1
        num += a
        den += r1 * c1 / n
        var += r1 * r2 * c1 * c2 / (n * n * (n - 1))
        or_n += a * d / n
        or_d += b * c / n
    if not used or var == 0:
        return (math.nan, math.nan, math.nan)
    chi = (abs(num - den) - 0.5) ** 2 / var
    odds = or_n / or_d if or_d else math.inf
    return (chi, float(st.chi2.sf(chi, 1)), odds)


def jeffreys_weighted(cells, rng, sims=SIMULATIONS):
    """Weighted proportion Σ W_h p_h with p_h ~ Beta(x_h + ½, n_h − x_h + ½):
    (mean, 2.5th, 97.5th percentile).  `cells` = [(W_h, x_h, n_h)]; a cell with
    n_h = 0 is left out and the weights renormalised."""
    cells = [(w, x, n) for w, x, n in cells if n > 0 and w > 0]
    if not cells:
        return (math.nan, math.nan, math.nan)
    total = sum(w for w, _, _ in cells)
    draw = sum((w / total) * rng.beta(x + 0.5, n - x + 0.5, sims) for w, x, n in cells)
    return (float(draw.mean()), float(np.percentile(draw, 2.5)),
            float(np.percentile(draw, 97.5)))


def wald_stratified(cells, alpha=ALPHA):
    """Stratified Wald with finite-population correction: cells [(N_h, x_h, n_h)]."""
    cells = [(N, x, n) for N, x, n in cells if n > 0]
    if not cells:
        return (math.nan, math.nan, math.nan)
    total = sum(N for N, _, _ in cells)
    p = sum(N / total * x / n for N, x, n in cells)
    var = sum((N / total) ** 2 * (1 - n / N) * (x / n) * (1 - x / n) / max(n - 1, 1)
              for N, x, n in cells)
    z = st.norm.ppf(1 - alpha / 2)
    return (p, max(0.0, p - z * math.sqrt(var)), min(1.0, p + z * math.sqrt(var)))


MIN_EVENTS = 5               # fewer cases on either side: the fit says nothing


def weighted_logistic(x, y, w, iterations=50):
    """(intercept, slope) of a weighted logistic regression of y on x, or None
    when it does not converge or either outcome has fewer than MIN_EVENTS cases."""
    x, y, w = (np.asarray(v, float) for v in (x, y, w))
    if min(int((y == 1).sum()), int((y == 0).sum())) < MIN_EVENTS:
        return None
    X = np.column_stack([np.ones_like(x), x])
    beta = np.zeros(2)
    for _ in range(iterations):
        p = 1 / (1 + np.exp(-X @ beta))
        W = w * p * (1 - p)
        H = X.T @ (W[:, None] * X)
        g = X.T @ (w * (y - p))
        try:
            step = np.linalg.solve(H, g)
        except np.linalg.LinAlgError:
            return None
        beta += step
        if np.max(np.abs(step)) < 1e-8:
            return float(beta[0]), float(beta[1])
    return None


# ─────────────────────────────────────────────── inputs
def _tsv(path):
    with open(path, encoding='utf-8') as fh:
        return list(csv.DictReader(fh, delimiter='\t'))


def prepare():
    """Write `frame_by_witness.json` (N_hw at C0) and `sample_q.tsv`."""
    rows, _ = sampling.read_frame()
    counts = collections.Counter((r['stratum'], r['witness']) for r in rows)
    out = {'c0_commit': sampling.C0, 'frame_file': sampling.FRAME_FILE,
           'strata_by_witness': {s: {w: counts[(s, w)] for w in WITNESSES}
                                 for s in sampling.STRATA}}
    with open(FRAME_W, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    from foureditions.research.precision import dossier, remap
    study, unit_file = dossier.StudyXML(), remap._unit_files()
    lines = ['key\tq']
    for r in _tsv(os.path.join(OUT_DIR, 'sample.tsv')):
        c, _ = study.claim(unit_file[r['unit']], r['unit'], r['note'], r['witness'])
        lines.append(f"{r['key']}\t{c['q'] if c else ''}")
    with open(SAMPLE_Q, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')


def load(out_dir=OUT_DIR):
    """Everything the tables use, read from the versioned files."""
    def path(name):
        return os.path.join(out_dir, name)
    sample = _tsv(path('sample.tsv'))
    with open(path('frame.json'), encoding='utf-8') as fh:
        frame = json.load(fh)
    with open(path(os.path.basename(FRAME_W)), encoding='utf-8') as fh:
        frame_w = json.load(fh)['strata_by_witness']
    verdicts = {}
    for name, fn, file in (('A', outcome_a, 'copy_results.tsv'),
                           ('A_address', outcome_a, 'copy_results_by_address.tsv'),
                           ('A_bracket', outcome_a, 'copy_results_by_address_bracket.tsv'),
                           ('B', outcome_b, 'scan_results_ee.tsv'),
                           ('B_amended', outcome_b, 'scan_results_ee_amended.tsv')):
        verdicts[name] = {r['key']: (fn(r['verdict']), r['verdict'], r.get('reason', ''))
                          for r in _tsv(path(file))}
    q = {r['key']: float(r['q']) for r in _tsv(path(os.path.basename(SAMPLE_Q))) if r['q']}
    return {'sample': sample, 'N': frame['strata'], 'N_w': frame_w, 'verdicts': verdicts,
            'q': q, 'c0': frame['c0_commit']}


# ─────────────────────────────────────────────── the estimates
def tally(rows, verdicts):
    c = collections.Counter(verdicts[r['key']][0] for r in rows if r['key'] in verdicts)
    return c[OK], c[WRONG], c[PENDING]


def three_ways(ok, wrong, pending):
    n = ok + wrong + pending
    return {'determinable': (ok, ok + wrong), 'pending_wrong': (ok, n),
            'pending_right': (ok + pending, n)}


def stratum_table(data, which='A', witness=None):
    out = {}
    for s in sampling.STRATA:
        rows = [r for r in data['sample'] if r['stratum'] == s
                and (witness is None or r['witness'] == witness)]
        ok, wrong, pending = tally(rows, data['verdicts'][which])
        row = {'n': ok + wrong + pending, 'ok': ok, 'wrong': wrong, 'pending': pending}
        for k, (x, n) in three_ways(ok, wrong, pending).items():
            row[k] = {'p': x / n if n else math.nan, 'cp': clopper_pearson(x, n),
                      'wilson': wilson(x, n)}
        out[s] = row
    return out


def weighted(data, table, strata, weight, rng):
    """Jeffreys posterior and stratified Wald over `strata`, weights `weight(s)`."""
    out = {}
    for k in ('determinable', 'pending_wrong', 'pending_right'):
        cells = []
        for s in strata:
            row = table[s]
            x = row['ok'] + (row['pending'] if k == 'pending_right' else 0)
            n = row['ok'] + row['wrong'] + (0 if k == 'determinable' else row['pending'])
            cells.append((weight(s), x, n))
        live = [(w, x, n) for w, x, n in cells if n]
        tw = sum(w for w, _, _ in live)
        out[k] = {'point': sum(w / tw * x / n for w, x, n in live) if live else math.nan,
                  'jeffreys': jeffreys_weighted(cells, rng),
                  'wald_fpc': wald_stratified([(w, x, n) for w, x, n in cells])}
    return out


def by_witness(data, rng, which='A'):
    out = {}
    for w in WITNESSES:
        table = stratum_table(data, which, w)
        out[w] = {'table': table,
                  'estimate': weighted(data, table, sampling.STRATA,
                                       lambda s, w=w: data['N_w'][s][w], rng)}
    pairs = {}
    for a, b in (('Ce', 'Ee'), ('Ce', 'Se'), ('Ee', 'Se')):
        tables = []
        for s in sampling.STRATA:
            ta, tb = out[a]['table'][s], out[b]['table'][s]
            tables.append(((ta['ok'], ta['wrong']), (tb['ok'], tb['wrong'])))
        pairs[f'{a}-{b}'] = cmh(tables)
    return out, pairs


def concordance(data, table):
    """Triple − double per category, among the determinable (Newcombe), and
    the common odds ratio over categories (CMH)."""
    out, tables = {}, []
    for c in CATEGORIES:
        t, d = table[f'{c}-triple'], table[f'{c}-double']
        out[c] = newcombe(t['ok'], t['ok'] + t['wrong'], d['ok'], d['ok'] + d['wrong'])
        tables.append(((t['ok'], t['wrong']), (d['ok'], d['wrong'])))
    out['cmh'] = cmh(tables)
    return out


def calibration(data, which='A'):
    """`q` against the determinable outcome A, claims weighted by N_h / n_h."""
    n_h = collections.Counter(r['stratum'] for r in data['sample'])
    pts = []
    for r in data['sample']:
        o = data['verdicts'][which].get(r['key'], (PENDING,))[0]
        if o == PENDING or r['key'] not in data['q']:
            continue
        pts.append((data['q'][r['key']], 1.0 if o == OK else 0.0,
                    data['N'][r['stratum']] / n_h[r['stratum']]))
    groups = []
    total_w = sum(w for _, _, w in pts)
    ece = 0.0
    for lo, hi, label in Q_GROUPS:
        g = [p for p in pts if lo <= p[0] < hi]
        wsum = sum(w for _, _, w in g)
        if not g:
            groups.append({'group': label, 'n': 0})
            continue
        mq = sum(q * w for q, _, w in g) / wsum
        ph = sum(y * w for _, y, w in g) / wsum
        ece += wsum / total_w * abs(mq - ph)
        groups.append({'group': label, 'n': len(g), 'mean_q': mq, 'p_hat': ph,
                       'q_minus_p': mq - ph})
    brier = sum(w * (q - y) ** 2 for q, y, w in pts) / total_w if pts else math.nan
    logit = [math.log(q / (1 - q)) if q < 1 else 10.0 for q, _, _ in pts]
    fit = weighted_logistic(logit, [y for _, y, _ in pts], [w for _, _, w in pts])
    return {'n': len(pts), 'groups': groups, 'brier': brier, 'ece': ece, 'logistic': fit}


def compute(data, seed=SEED):
    rng = np.random.default_rng(seed)
    res = {}
    for which in MODES_A:
        table = stratum_table(data, which)
        groups = {'global': sampling.STRATA}
        groups.update({f'level:{lv}': [s for s in sampling.STRATA if s.endswith(lv)]
                       for lv in LEVELS})
        groups.update({f'category:{c}': [s for s in sampling.STRATA if s.startswith(c)]
                       for c in CATEGORIES})
        est = {g: weighted(data, table, ss, lambda s: data['N'][s], rng)
               for g, ss in groups.items()}
        wit, pairs = by_witness(data, rng, which)
        res[which] = {'table': table, 'estimates': est, 'witness': wit,
                      'witness_cmh': pairs, 'concordance': concordance(data, table),
                      'calibration': calibration(data, which),
                      'not_matching': [(r['key'], data['verdicts'][which][r['key']][1:])
                                       for r in data['sample']
                                       if data['verdicts'][which].get(r['key'],
                                                                      (None,))[0] == WRONG]}
    for which in ('B', 'B_amended'):
        table = stratum_table(data, which, 'Ee')
        reasons = collections.Counter(data['verdicts'][which][r['key']][1]
                                      for r in data['sample'] if r['witness'] == 'Ee')
        res[which] = {'table': table, 'verdicts': dict(reasons),
                      'estimate': weighted(data, table, sampling.STRATA,
                                           lambda s: data['N_w'][s]['Ee'], rng)}
    return res


# ─────────────────────────────────────────────── the report
def pct(p):
    return '—' if p is None or (isinstance(p, float) and math.isnan(p)) \
        else f'{100 * p:.1f}'.replace('.', ',') + ' %'


def iv(t):
    return f'{pct(t[0])} – {pct(t[1])}'


def _strata_md(table):
    head = ('| Estrato | n | coincide | no coincide | pendiente | P̂ entre determinables '
            '(CP 95 %) | cota inferior (CP) | cota superior (CP) | Wilson, determinables |')
    out = [head, '|' + '---|' * 9]
    for s, r in table.items():
        c, lv = s.split('-')
        d, lo, hi = r['determinable'], r['pending_wrong'], r['pending_right']
        out.append(f"| {CAT_ES[c]}, {LEVEL_ES[lv]} | {r['n']} | {r['ok']} | {r['wrong']} | "
                   f"{r['pending']} | {pct(d['p'])} ({iv(d['cp'])}) | {pct(lo['p'])} "
                   f"({iv(lo['cp'])}) | {pct(hi['p'])} ({iv(hi['cp'])}) | {iv(d['wilson'])} |")
    return out


def num(x, d=2):
    return '—' if x is None or math.isnan(x) else f'{x:.{d}f}'.replace('.', ',')


def _est_md(est, label):
    out = [f'| {label} | entre determinables | pendientes = incorrectas | '
           'pendientes = correctas | Wald estratificado (determinables) |', '|---|---|---|---|---|']
    for g, e in est.items():
        cells = []
        for k in ('determinable', 'pending_wrong', 'pending_right'):
            m, a, b = e[k]['jeffreys']
            cells.append(f"{pct(e[k]['point'])}; Jeffreys {pct(a)} – {pct(b)}")
        p, a, b = e['determinable']['wald_fpc']
        name = {'global': 'global'}.get(g, g.replace('level:', 'nivel ').replace(
            'category:', ''))
        for k, v in {**CAT_ES, **LEVEL_ES}.items():
            name = name.replace(k, v) if name.endswith(k) else name
        out.append(f'| {name} | ' + ' | '.join(cells) + f' | {pct(p)} ({pct(a)} – {pct(b)}) |')
    return out


MODES_A = ('A', 'A_address', 'A_bracket')
TITLES_A = {'A': 'modo registrado', 'A_address': 'por dirección',
            'A_bracket': 'por dirección, con tramo acotado (enmienda del 2026-11-14)'}


def report(data, res):
    a, aa = res['A'], res['A_address']
    n_frame = sum(data['N'].values())
    L = ['# Precisión de las afirmaciones publicadas', '',
         f'Fecha: 2026-11-14. Plan: `docs/planes/PLAN-precision-afirmaciones.md`, fase 7. '
         f'Generado por `python -m foureditions.research.precision.stats` desde los '
         f'ficheros de `research/precision/`, sin otra entrada.', '',
         '## Antes de leer', '',
         '- **Conflicto de interés.** El sistema que construyó la cadena de cotejo, '
         'filtro y verificación es el mismo que escribió el comparador de este estudio. '
         'El comparador no importa las decisiones del cotejo ni de `verify`, pero comparte '
         'con ellos los módulos que leen cada edición y la notación común.',
         '- **Qué estima cada cifra.** *P_copia*: proporción de afirmaciones cuya lectura '
         'está, letra a letra y en su sitio, en la copia digital del testigo con que se '
         'cotejó. Es una **cota superior** de la precisión frente a esa copia, por lo '
         'compartido arriba. *P_libro (Eᵉ)*: lo mismo frente al escaneo del libro impreso '
         'de la PTS (capa B). *P_libro de Cᵉ: no medida* (fase 5: evidencia parcial). '
         '*P_libro de Sᵉ: no medible* (decisión de Jorge, 2026-11-14): no hay escaneo de la '
         'edición tailandesa con que medirla; la precisión publicada de Sᵉ descansa en que la '
         'copia (`Canonical/`, de tipitaka.rte) y su lectura —el módulo `se` y sus parsers— '
         'sean fieles. Lo comprobado: la copia contra la extracción de la que sale, en las '
         'páginas de la muestra (fase 5); la cadena desde BUDSIR no.',
         f'- **Población**: las {n_frame:_} afirmaciones de Cᵉ, Eᵉ y Sᵉ de '.replace('_', '.')
         + '`CONCORDANCIA.tsv` en C0 (sin la Mahāsaṅgīti). Muestra: 300, 50 por estrato '
         '(clase × concordancia). Pesos W_h = N_h/N del marco.',
         '- **Cómo leer las estimaciones ponderadas**: primero la estimación puntual '
         '(Σ W_h · p̂_h), luego el intervalo del 95 % de la posterior de Jeffreys por estrato '
         + f'({SIMULATIONS:_} simulaciones). '.replace('_', '.') + 'Con todos los casos '
         'de un estrato correctos, la estimación puntual es 100 % y el intervalo de Jeffreys '
         'no llega a 100 %: es el reparto a priori, no un error observado. El Wald estratificado (con '
         'corrección de población finita) va como sensibilidad: con estratos en 100 % su '
         'intervalo se cierra en un punto, que no es certeza sino el defecto conocido de Wald.',
         f'- **Procedencia**: C0 `{data["c0"]}`, C1 (muestra y reglas) `{C1}`. Una afirmación '
         'por expediente en `research/precision/dossiers/` (cegados: sin estrato, '
         'concordancia ni q).',
         '- **Pendiente** no es «incorrecta»: la regla automática solo dice «coincide» '
         'cuando lee la afirmación una vez y la base ninguna; si no, deja pendiente. '
         'Por eso cada cifra va de tres maneras: entre los casos determinables, y con los '
         'pendientes contados como incorrectos (cota inferior) o como correctos (cota '
         'superior).', '']
    L += ['## 1. P_copia, modo registrado (contexto en la ventana)', '',
          'Recuentos y Clopper–Pearson al 95 % por estrato:', '']
    L += _strata_md(a['table'])
    L += ['', 'Estimación ponderada por el marco:', '']
    L += _est_md(a['estimates'], 'Grupo')
    L += ['', '## 2. P_copia, modo por dirección de palabra (enmienda del 2026-11-13)', '',
          'Mismo comparador, leyendo la afirmación en la dirección que el XML escribe. Ya no '
          'mide si el sitio se encuentra sin el cotejo (matching.md §8); las omisiones no '
          'llevan dirección y quedan pendientes.', '']
    L += _strata_md(aa['table'])
    L += ['']
    L += _est_md(aa['estimates'], 'Grupo')
    ab = res['A_bracket']
    L += ['', '### 2 bis. Por dirección, con tramo acotado (enmienda fechada, 2026-11-14)', '',
          'Las afirmaciones que el modo por dirección deja sin dirección (las omisiones y 5 '
          'adiciones) se leen, con la misma regla de la fase 2, en el tramo de la copia del '
          'testigo comprendido entre las direcciones de la afirmación anterior y la siguiente '
          'del mismo testigo y unidad (`bracket_check.py`). Las direcciones vienen del cotejo, '
          'como en el modo por dirección. Control negativo: cada afirmación leída en el tramo '
          'de otras cinco, 0 «coincide» en 490.', '']
    L += _strata_md(ab['table'])
    L += ['']
    L += _est_md(ab['estimates'], 'Grupo')
    L += ['', '## 3. Por testigo', '',
          'Pesos N_hw/N_w dentro de cada testigo (el testigo es un dominio, no un estrato: '
          'unos 17 casos por celda; solo se ven diferencias de 13–15 puntos o más).', '']
    for which, title in TITLES_A.items():
        L += [f'**{title.capitalize()}**', '',
              '| Testigo | n | coincide | no coincide | pendiente | entre determinables | '
              'cota inferior | cota superior |', '|---|---|---|---|---|---|---|---|']
        for w, e in res[which]['witness'].items():
            t = e['table']
            ok = sum(r['ok'] for r in t.values())
            wr = sum(r['wrong'] for r in t.values())
            pe = sum(r['pending'] for r in t.values())
            cells = [f"{pct(e['estimate'][k]['jeffreys'][0])} "
                     f"({pct(e['estimate'][k]['jeffreys'][1])} – "
                     f"{pct(e['estimate'][k]['jeffreys'][2])})"
                     for k in ('determinable', 'pending_wrong', 'pending_right')]
            cells = [f"{pct(e['estimate'][k]['point'])}; Jeffreys "
                     f"{pct(e['estimate'][k]['jeffreys'][1])} – "
                     f"{pct(e['estimate'][k]['jeffreys'][2])}"
                     for k in ('determinable', 'pending_wrong', 'pending_right')]
            L.append(f'| {w} | {ok + wr + pe} | {ok} | {wr} | {pe} | ' + ' | '.join(cells) + ' |')
        L += ['', 'Comparación entre testigos, Mantel–Haenszel estratificado (entre '
              'determinables): ' + '; '.join(
                  f'{k}: χ² {num(v[0])}, p {num(v[1], 3)}' if not math.isnan(v[0])
                  else f'{k}: no estimable (sin «no coincide» en los dos lados)'
                  for k, v in res[which]['witness_cmh'].items()), '']
    L += ['## 4. Concordancia triple frente a doble', '',
          'Diferencia triple − doble entre determinables, intervalo de Newcombe. Las rutas '
          'de la verificación no son independientes (comparten página, texto y lema): '
          'la concordancia no es una probabilidad de acierto.', '']
    for which, title in ((k, v[0].upper() + v[1:]) for k, v in TITLES_A.items()):
        con = res[which]['concordance']
        parts = [f'{CAT_ES[c]} {pct(con[c][0])} ({pct(con[c][1])} – {pct(con[c][2])})'
                 for c in CATEGORIES]
        chi, p, odds = con['cmh']
        tail = (f'; prueba CMH p {num(p, 3)}, razón de odds común '
                + (num(odds) if math.isfinite(odds) else
                   'no finita (ningún «no coincide» en el nivel triple)')
                if not math.isnan(chi) else '; razón de odds común: no estimable (ningún estrato tiene «no coincide» '
                'y «coincide» en las dos filas)')
        L += [f'- {title}: ' + '; '.join(parts) + tail]
    L += ['', '## 5. Los «no coincide»', '',
          'Sin causa asignada: los códigos E-LOC/E-WIT/E-TXT/E-EXT/E-CAT solo se asignaban '
          'tras la revisión humana (fase 8, cerrada sin hacerse). E-CONV lo asigna la regla '
          '(matching.md §6).', '']
    for which, title in ((k, v[0].upper() + v[1:]) for k, v in TITLES_A.items()):
        items = res[which]['not_matching']
        L += [f'- {title}: {len(items)}' + (': ' + '; '.join(
            f'{k} ({v[0]}{", " + v[1] if v[1] else ""})' for k, v in items) if items else '')]
    L += ['', '## 6. P_libro de Eᵉ: el escaneo de la PTS', '',
          'Capa B (fase 4): regla estricta, la IA solo transcribe; «pendiente» incluye las '
          'páginas sin escaneo. Pesos N_h,Eᵉ.', '']
    for which, title in (('B', 'Registrado'), ('B_amended', 'Enmendado (fechado, 2026-11-14)')):
        b = res[which]
        L += [f'**{title}** — veredictos: ' + ', '.join(f'{k} {v}' for k, v in
                                                        sorted(b['verdicts'].items())), '']
        L += _strata_md(b['table'])
        e = b['estimate']
        L += ['', 'Ponderado: ' + '; '.join(
            f"{lbl} {pct(e[k]['point'])} (Jeffreys {pct(e[k]['jeffreys'][1])} – "
            f"{pct(e[k]['jeffreys'][2])})" for k, lbl in
            (('determinable', 'entre determinables'), ('pending_wrong', 'cota inferior'),
             ('pending_right', 'cota superior'))), '']
    L += ['## 7. Calibración de q', '',
          'La puntuación `q` es de la **nota** (la menor de sus afirmaciones), no de la '
          'afirmación; se compara con el resultado A entre determinables, cada afirmación '
          'pesada por N_h/n_h. Sin recalibrar.', '']
    for which, title in ((k, v[0].upper() + v[1:]) for k, v in TITLES_A.items()):
        cal = res[which]['calibration']
        L += [f'**{title}** (n = {cal["n"]})', '',
              '| Grupo de q | n | q media | P̂ | q − P̂ |', '|---|---|---|---|---|']
        for g in cal['groups']:
            if not g['n']:
                L.append(f"| {g['group']} | 0 | — | — | — |")
                continue
            L.append(f"| {g['group']} | {g['n']} | {g['mean_q']:.3f} | {pct(g['p_hat'])} | "
                     f"{100 * g['q_minus_p']:+.1f} pp |".replace('.', ','))
        fit = cal['logistic']
        wrong = sum(1 for k, v in data['verdicts'][which].items() if v[0] == WRONG)
        L += ['', f"Brier ponderado {num(cal['brier'], 4)}; ECE {num(cal['ece'], 4)}; "
              "logística ponderada de P̂ sobre logit(q): " + (
                  f'intercepto {num(fit[0])}, pendiente {num(fit[1])}' if fit else
                  f'no estimable ({wrong} «no coincide» en la muestra; hacen falta al menos '
                  f'{MIN_EVENTS} de cada lado)'),
              'Con P̂ ≈ 100 % en todos los grupos, q − P̂ negativo dice que q queda por '
              'debajo de lo observado contra la copia (q no es una probabilidad sobre la '
              'copia: se midió contra verdad fabricada).', '']
    L += ['## 8. Lo que este informe no dice', '',
          '- Nada de la fidelidad al libro de Cᵉ ni de Sᵉ.',
          '- P_copia es una cota superior; el comparador no es independiente del filtro.',
          '- Con 50 por estrato y ~17 por testigo y estrato, solo se ven diferencias grandes.',
          '- El diagrama de fiabilidad va como tabla (§7), sin figura.',
          '- Ninguna afirmación se corrigió ni se quitó del XML por este estudio.', '']
    return '\n'.join(L)


def _jsonable(o):
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, float) and math.isnan(o):
        return None
    return o


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--prepare', action='store_true',
                        help='write frame_by_witness.json and sample_q.tsv first')
    args = parser.parse_args(argv)
    if args.prepare:
        prepare()
    data = load()
    res = compute(data)
    with open(NUMBERS, 'w', encoding='utf-8') as fh:
        json.dump(_jsonable(res), fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, 'w', encoding='utf-8') as fh:
        fh.write(report(data, res))
    print(REPORT, NUMBERS)
    return 0


if __name__ == '__main__':
    sys.exit(main())
