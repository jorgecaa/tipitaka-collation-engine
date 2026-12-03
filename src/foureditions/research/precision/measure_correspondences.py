"""Does reading each witness's words against the base's (Jorge's A, `correspondences.py`) take
away the dependence on what Cᵉ reads? The claims of the other editions with the Sinhala BJT as
it was at 07:32 and as it is now, without the prototype and with it.

    BJT_ESTADO=antes python3 -m foureditions.research.precision.measure_correspondences --out antes.json
    BJT_ESTADO=ahora python3 -m foureditions.research.precision.measure_correspondences --out ahora.json
    python3 -m foureditions.research.precision.measure_correspondences --compare antes.json ahora.json
"""
import argparse
import contextlib
import io
import json
import multiprocessing
import os
import sys


def _switch(estado):
    """The Sinhala BJT as it was (`antes`): corpus and layers of the copy taken before the update."""
    if estado != 'antes':
        return
    from foureditions.sources import bjt as _b
    b = '/tmp/verif-cobertura/fuentes-antes'
    _b.CORPUS = f'{b}/data/raw/bjt-roman'
    for name, file in (('LAYER', 'capa.json'), ('DHP_LAYER', 'dhp-capa.json'), ('DN_LAYER', 'dn-capa.json'),
                       ('MN_LAYER', 'mn-capa.json'), ('SENT_LAYER', 'enviadas-capa.json'),
                       ('MN_ALONE_LAYER', 'mn-ce-sola-capa.json'), ('AN_ALONE_LAYER', 'an-ce-sola-capa.json'),
                       ('KN_ALONE_LAYER', 'kn-ce-sola-capa.json'), ('SN_ALONE_LAYER', 'sn-ce-sola-capa.json'),
                       ('KN2_ALONE_LAYER', 'kn2-ce-sola-capa.json'), ('VIN_ALONE_LAYER', 'vin-ce-sola-capa.json'),
                       ('ABH_ALONE_LAYER', 'abh-ce-sola-capa.json')):
        setattr(_b, name, f'{b}/editorial/bjt/{file}')


def _unit(uid):
    """`{witness: {(last word, lemma): reading}}` of `uid` without the prototype and with it."""
    os.environ.setdefault('FOUREDITIONS_SALIDAS', '/tmp/verif-cobertura/repro')
    os.environ.pop('COLACIONADA_CACHE', None)
    import contextlib as c
    from foureditions.alignment import collate as co
    from foureditions.research.precision import correspondences as cc
    out = {}
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        try:
            U = co._units()
            report, sheets = {}, {}
            txt = co.texts(U, co.locate(U, uid), report, sheets=sheets)
            cotejo = co._collate

            def con_desplazamiento(*a, **k):
                cc.SHIFT = a[5] if name == 'A' else 0
                return cotejo(*a, **k)
            co._collate = con_desplazamiento
            try:
                for name, context in (('hoy', c.nullcontext()), ('A', cc.correspondences_first())):
                    cc.CORRESPONDENCES.clear()
                    with context:
                        vs = co.variantes(txt, report, sheets, collated=[])
                    out[name] = {}
                    for v in vs:
                        for s, r in (v.readings or {}).items():
                            out[name].setdefault(s, {})[f'{v.position}|{v.base}'] = r
                    if name == 'A':
                        out['correspondencias'] = {s: {str(k): v for k, v in d.items()}
                                                   for s, d in cc.CORRESPONDENCES.items()}
            finally:
                co._collate = cotejo
        except Exception as e:
            out['error'] = f'{type(e).__name__}: {e}'[:200]
    return uid, out


def compare(before, after):
    """What the other editions' claims lost and gained with the Sinhala update, today and with A."""
    print(f"{'testigo':8s} {'hoy: cambian':>12s} {'con A: cambian':>14s} {'hoy: afirmaciones':>17s}")
    total = [0, 0]
    for s in sorted({s for u in after.values() for s in u.get('hoy', {})} - {'Ce'}):
        def changed(name):
            n = 0
            for uid in after:
                a, b = before.get(uid, {}).get(name, {}).get(s, {}), after[uid].get(name, {}).get(s, {})
                n += sum(1 for k in set(a) | set(b) if a.get(k) != b.get(k))
            return n
        hoy, con_a = changed('hoy'), changed('A')
        total[0] += hoy
        total[1] += con_a
        size = sum(len(after[u].get('hoy', {}).get(s, {})) for u in after)
        print(f'{s:8s} {hoy:12d} {con_a:14d} {size:17d}')
    print('TOTAL', total)
    for label, kind in (('correspondencias', 'correspondencias'),):
        n = sum(1 for uid in after for s in after[uid].get(kind, {}) if s != 'Ce'
                for k in set(after[uid][kind][s]) | set(before.get(uid, {}).get(kind, {}).get(s, {}))
                if before.get(uid, {}).get(kind, {}).get(s, {}).get(k) != after[uid][kind][s].get(k))
        total_c = sum(len(d) for uid in after for s, d in after[uid].get(kind, {}).items() if s != 'Ce')
        print(f'correspondencias palabra por palabra de Sᵉ, Kᵉ, Eᵉ y Mᵉ leídas por A: {total_c}; cambian con el cingalés: {n}')
        for uid in after:
            for s in after[uid].get(kind, {}):
                if s == 'Ce':
                    continue
                a = before.get(uid, {}).get(kind, {}).get(s, {})
                b = after[uid][kind][s]
                diff = [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
                if diff:
                    print(f'   {uid} · {s}: {len(diff)} · p. ej. {diff[:3]}')
    changed_units = sorted(uid for uid in after
                           if any(before.get(uid, {}).get('A', {}).get(s, {}) != after[uid].get('A', {}).get(s, {})
                                  for s in after[uid].get('A', {}) if s != 'Ce'))
    print(f'unidades donde con A cambia algo de Sᵉ, Kᵉ, Eᵉ o Mᵉ: {len(changed_units)} de {len(after)}')
    for uid in changed_units[:12]:
        for s in sorted(after[uid].get('A', {})):
            if s == 'Ce':
                continue
            a, b = before.get(uid, {}).get('A', {}).get(s, {}), after[uid].get('A', {}).get(s, {})
            diff = [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
            if diff:
                print(f'   {uid} · {s}: {len(diff)} · p. ej. {diff[:2]}')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('units', nargs='*')
    ap.add_argument('--json')
    ap.add_argument('--compare', nargs=2)
    ap.add_argument('--workers', type=int, default=1)
    a = ap.parse_args(argv)
    if a.compare:
        compare(*[json.load(open(p)) for p in a.compare])
        return 0
    _switch(os.environ.get('BJT_ESTADO', 'ahora'))
    units = a.units or json.load(open('/tmp/verif-cobertura/unidades60.json'))
    if a.workers > 1:
        with multiprocessing.Pool(a.workers) as pool:
            results = pool.map(_unit, units, chunksize=1)
    else:
        results = [_unit(u) for u in units]
    out = dict(results)
    if a.json:
        json.dump(out, open(a.json, 'w'), ensure_ascii=False)
    errors = [u for u, d in out.items() if 'error' in d]
    print(f'{len(out)} unidades, {len(errors)} con error: {errors[:8]}; escrito {a.json}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
