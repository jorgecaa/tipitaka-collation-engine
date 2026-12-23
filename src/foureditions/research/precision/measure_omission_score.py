"""Does the score of an omission hold on units its table was not made with, and would any signal
divide it better? (docs/PLAN-omisiones.md, phase 4)

    PYTHONPATH=src python3 -m foureditions.research.precision.measure_omission_score [--old TABLE]

It fabricates the units of `calibration.HELD_OUT` with a seed of their own and scores their
omissions with the table in force (and with `--old`, another one), and prints for each what enters at
`collated.THRESHOLD`, how much of it is valid (the yardstick of the table, `calibration._valid`) and
how much is true (`_ground_truth`: the witness lacks those words). Then, for each signal, the groups
of the claims the table was made with (`fiabilidad-omisión.jsonl`), their score, and the same groups
held out: a group is worth a cell of its own only if it falls on the other side of the threshold.

Writes `research/precision/omission_score.json`."""
import argparse
import collections
import json
import multiprocessing as mp
import os

from foureditions.config.runtime import project_path, workspace_root

OUT = os.path.join(workspace_root(), 'research', 'precision', 'omission_score.json')
FITTED = project_path('informes', 'fiabilidad-omisión.jsonl')


def words(r: dict) -> str:
    n = r['palabras_lema']
    return '1' if n == 1 else '2-3' if n <= 3 else '4+'


def around(r: dict) -> str:
    """How like the base the witness is on the worse side of the lemma."""
    if not r['calor']:
        return 'no context'
    x = min(r['calor']['antes'], r['calor']['despues'])
    return '>= 0.95' if x >= .95 else '>= 0.80' if x >= .8 else '< 0.80'


SIGNALS = {'check alone': lambda r: '', 'words of the lemma': words,
           'note of the same witness beside it': lambda r: r['vecina'] or 'none',
           'neighbours like the base': around,
           'times the context appears': lambda r: '3+' if r['repite'] >= 3 else str(r['repite'])}


def share(rows: list) -> dict:
    n = len(rows)
    return {'n': n, 'valid': round(sum(r['valida'] for r in rows) / n, 4) if n else None,
            'true': round(sum(r['verdad'] for r in rows) / n, 4) if n else None}


def main(argv: list = None) -> None:
    from foureditions.apparatus import collated as cl
    from foureditions.verification import calibration as cal
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--old', help='another table, to compare')
    ap.add_argument('--procesos', type=int, default=3)
    a = ap.parse_args(argv)
    with mp.get_context('fork').Pool(a.procesos) as pool:
        rows = [f for r in pool.imap_unordered(cal.unit, [(u, cal.HELD_OUT_SEED) for u in cal.HELD_OUT])
                for f in r]
    errors = [f for f in rows if 'error' in f]
    held = [f for f in rows if f.get('clase') == 'omisión']
    with open(FITTED, encoding='utf-8') as fh:
        fitted = [json.loads(line) for line in fh]
    out = {'held out': {'units': len(cal.HELD_OUT), 'seed': cal.HELD_OUT_SEED, 'errors': errors,
                        **share(held)}, 'tables': {}, 'signals': {}}
    tables = {'in force': cl._reliability_table()}
    if a.old:
        with open(a.old, encoding='utf-8') as fh:
            tables['old'] = json.load(fh)
    for name, table in tables.items():
        score = {id(r): cl.puntaje(r['clase'], r['forma'], r['literal'], table) for r in held}
        out['tables'][name] = {
            'enter': share([r for r in held if score[id(r)] >= cl.THRESHOLD]),
            'stay out': share([r for r in held if score[id(r)] < cl.THRESHOLD]),
            'mean squared error': round(sum((score[id(r)] - r['valida']) ** 2 for r in held) / len(held), 4)}
    mean, k = tables['in force']['media'], tables['in force']['suavizado']
    for name, signal in SIGNALS.items():
        groups = collections.defaultdict(lambda: ([], []))
        for side, rs in enumerate((fitted, held)):
            for r in rs:
                groups[(r['literal'], signal(r))][side].append(r)
        out['signals'][name] = {
            ' | '.join(x for x in key if x): {
                'fitted': share(fit), 'held out': share(test),
                'score': round((sum(r['valida'] for r in fit) + k * mean) / (len(fit) + k), 3)
                if len(fit) >= cl.FEW else 'too few'}
            for key, (fit, test) in sorted(groups.items())}
    with open(OUT, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(json.dumps({x: out[x] for x in ('held out', 'tables')}, ensure_ascii=False, indent=1))
    for name, groups in out['signals'].items():
        print(f'-- {name}')
        for key, g in groups.items():
            print(f"   {key}: score {g['score']} · fitted {g['fitted']} · held out {g['held out']}")


if __name__ == '__main__':
    main()
