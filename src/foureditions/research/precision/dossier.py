"""Phase 6 of docs/planes/PLAN-precision-afirmaciones.md: one dossier per sampled claim.

Each dossier gathers, for one claim of the sample, what the study has said of
it, so that whoever reviews the residue reads one page:

- the claim as the study's XML writes it (visible note, unit, witness, page
  references, facsimile keys, word address), read from STUDY_XML — the
  commit whose XML phases 3 and D read: the sample's numbering, with `<app>`
  and the addresses (C0, `sampling.C0`, has neither);
- the VRI context, CONTEXT_WORDS base words on each side of the note
  (`copy_check._letter_words`, every note and tag removed);
- verdict A: the comparison against the digital copy (phase 3,
  `copy_results.tsv`: hypotheses, window, reason) and by word address
  (`copy_results_by_address.tsv`);
- verdict B: Eᵉ against the scan (phase 4, `scan_results_ee.tsv` and its dated
  amendment `scan_results_ee_amended.tsv`: engine, reason, transcription);
- phase 5's evidence for Cᵉ and Sᵉ (`existing_evidence.tsv`), and what became
  of the claim in the XML regenerated on 2026-11-14 (`remap.py`).

**Blind**: no stratum, concordance or score `q` is written (the plan's rule
for reviewing the residue); the index lists the claims in the sample's
random order.  The version of each verdict is the commit that wrote its file.

No image crop: the scans carry no word coordinates; the dossier names the
facsimile key (`facs`), which the review service resolves to the page.

    python -m foureditions.research.precision.dossier
"""
import argparse
import csv
import os
import re
import subprocess
import sys

from foureditions.apparatus import xml_notes
from foureditions.config.runtime import workspace_root
from foureditions.research.precision import copy_check as cc, remap, sampling

OUT_DIR = sampling.OUT_DIR
DOSSIERS = os.path.join(OUT_DIR, 'dossiers')
STUDY_XML = 'adb4234'
CONTEXT_WORDS = 15
REACH = 4000                  # plain characters read on each side for the context
SOURCES = {
    'A': 'copy_results.tsv',
    'A_address': 'copy_results_by_address.tsv',
    'B': 'scan_results_ee.tsv',
    'B_amended': 'scan_results_ee_amended.tsv',
    'phase5': 'existing_evidence.tsv',
    'remap': remap.SAMPLE_OUT,
}
WITNESS = {'Ce': 'Cᵉ (Buddha Jayanti, cingalesa)', 'Ee': 'Eᵉ (PTS)',
           'Se': 'Sᵉ (tailandesa)'}
_ATTR = re.compile(r'\s([\w-]+)="([^"]*)"')
VERDICT = {'match': 'coincide', 'no unique site': 'sin sitio único', 'no address': 'sin dirección',
           'E-CONV': 'solo notación', 'pending': 'pendiente', 'no_scan': 'sin escaneo',
           'no match': 'no coincide'}
REASON = {'context absent': 'el contexto no está en la ventana',
          'context repeated': 'el contexto se repite en la ventana',
          'both hypotheses present': 'están las dos hipótesis en la ventana',
          'omission': 'omisión: el testigo no imprime nada en ese sitio',
          'no address written': 'el XML no escribe dirección',
          'notation only': 'solo notación'}
ENGINE = {'T': 'Tesseract', 'M': 'Mistral OCR',
          'A': 'lectura del escaneo por la IA de la sesión (transcripción, no juicio)',
          'D': 'DeepSeek'}
REMAP = {'content+context': 'por contenido y contexto',
         'content+context, by order': 'por contenido y contexto, gemela por su orden',
         'removed from XML': 'ya no está en el XML',
         'content found, context differs': 'mismo contenido, contexto distinto',
         'ambiguous': 'ambiguo (gemelas en distinto número)'}


def _verdict(v, reason=''):
    out = f'**{VERDICT.get(v, v)}** (`{v}`)'
    if reason:
        out += f' — {REASON.get(reason, reason)}'
    return out


def _remap(label):
    renum = label.endswith(remap.RENUMBERED)
    base = label[:-len(remap.RENUMBERED)] if renum else label
    return REMAP.get(base, base) + (', con otro número de nota' if renum else '')


# ─────────────────────────────────────────────── inputs
def _rows(name):
    with open(os.path.join(OUT_DIR, name), encoding='utf-8') as fh:
        return list(csv.DictReader(fh, delimiter='\t'))


def _by_key(name):
    return {r['key']: r for r in _rows(name)}


def _commit_of(name):
    path = os.path.relpath(os.path.join(OUT_DIR, name), workspace_root())
    out = subprocess.run(['git', '-C', workspace_root(), 'log', '-1', '--format=%h %ad',
                          '--date=short', '--', path], capture_output=True, text=True)
    return out.stdout.strip() or 'sin versionar'


def file_name(key: str) -> str:
    """`Tha-ap 104|6|Ee` → `Tha-ap-104_6_Ee.md`."""
    return re.sub(r'\s+', '-', key.replace('|', '_')) + '.md'


# ─────────────────────────────────────────────── the claim in the study's XML
class StudyXML:
    def __init__(self, commit=STUDY_XML):
        self.commit = commit
        self.files = {}

    def file(self, name):
        if name not in self.files:
            raw = sampling._git_bytes(f'outputs/tipitaka-collated/{name}.mul.xml',
                                      commit=self.commit).decode('utf-16')
            index = {}
            for c in xml_notes.population_of(name + '.mul.xml', raw):
                if not c['aparato']:
                    index.setdefault((c['unidad'], c['nota'], c['edicion']), []).append(c)
            self.files[name] = (raw, index, *cc._plain(raw))
        return self.files[name]

    def claim(self, name, unit, note, witness):
        raw, index, plain, starts = self.file(name)
        found = index.get((unit, int(note), witness), [])
        if len(found) != 1:
            return None, None
        c = found[0]
        a, b = cc._to_plain(starts, c['_ini']), cc._to_plain(starts, c['_fin'])
        left = cc._letter_words(plain[max(0, a - REACH):a])[-CONTEXT_WORDS:]
        right = cc._letter_words(plain[b:b + REACH])[:CONTEXT_WORDS]
        return c, {'left': ' '.join(left), 'right': ' '.join(right),
                   'attrs': dict(_ATTR.findall(raw[c['_ini']:raw.index('>', c['_ini'])]))}


# ─────────────────────────────────────────────── the page
def _field(label, value):
    return f'- **{label}:** {value}' if value not in (None, '') else f'- **{label}:** —'


def render(key, claim, ctx, results, versions):
    """The dossier of one claim, as Markdown.  `results` maps each SOURCES name
    to that file's row for the claim (or None)."""
    unit, note, wit = key.split('|')
    out = [f'# {key}', '']
    out += ['## Afirmación', '']
    if claim is None:
        out += [f'No hallada una sola vez en el XML del estudio ({STUDY_XML}).', '']
    else:
        attrs = ctx['attrs']
        refs = ', '.join(f'{k} {v}' for k, v in claim['referencias'].items())
        facs = ', '.join(f'{k} `{v}`' for k, v in attrs.items() if k.endswith('-facs'))
        d = claim.get('direccion') or {}
        out += [_field('Unidad', unit), _field('Nota', note), _field('Testigo', WITNESS[wit]),
                _field('Nota visible', f'«{claim["texto"]}»'),
                _field('Cláusula del testigo', f'«{claim["clausula"]}»'),
                _field('Clase', claim['clase']),
                _field('Lectura completa', claim.get('lectura')),
                _field('Páginas citadas', refs), _field('Escaneo', facs),
                _field('Dirección de palabra', f"`{d['at']}` ({d.get('at-check', '')})"
                       if d.get('at') else None),
                _field('Forma impresa en la hoja', d.get('raw')), '']
        out += ['## Contexto de la VRI', '',
                f'… {ctx["left"]} **⟦nota⟧** {ctx["right"]} …', '']
    a = results['A']
    out += ['## Veredicto A — contra la copia digital', '']
    if a:
        out += [f'Por ventana ({versions["A"]}): ' + _verdict(a['verdict'], a['reason']), '',
                _field('Lema', a['lemma']), _field('Contenido afirmado', a['content']),
                _field('Contexto (2 palabras)', f'{a["left"]} ⟦…⟧ {a["right"]}'),
                _field('Hipótesis de la afirmación', f'`{a["claim_hypothesis"]}`'
                       if a['claim_hypothesis'] else None),
                _field('Hipótesis de la base', f'`{a["base_hypothesis"]}`'
                       if a['base_hypothesis'] else None),
                _field('Ventana del testigo', a['window']),
                _field('SHA-256 de la ventana', f'`{a["window_sha256"]}`'
                       if a['window_sha256'] else None), '']
    aa = results['A_address']
    if aa:
        out += [f'Por dirección de palabra ({versions["A_address"]}): '
                + _verdict(aa['verdict'], aa['reason']), '',
                _field('Palabras en la dirección', aa['words_at']),
                _field('Forma impresa', aa['raw']), '']
    out += ['## Veredicto B — contra el escaneo', '']
    if wit != 'Ee':
        out += ['No hay capa B para este testigo (el plan la limita a Eᵉ); ver la fase 5.', '']
    for name, label in (('B', 'registrado'), ('B_amended', 'enmendado, fechado')):
        b = results[name]
        if not b:
            continue
        engine = ENGINE.get(b['engine'], b['engine'])
        out += [f'{label.capitalize()} ({versions[name]}), motor: {engine}. '
                + _verdict(b['verdict'], b['reason']), '',
                _field('Páginas del escaneo', f"{b['volume']} {b['pages']}".strip()
                       if b['pages'] else None),
                _field('Transcripción', b['transcription'])]
        if name == 'B_amended':
            wl, wr = b['witness_left'], b['witness_right']
            out += [_field('Contexto en la copia del testigo',
                           f'{wl} ⟦…⟧ {wr}' if wl or wr else None),
                    _field('Enmienda', b['amended'])]
        out += ['']
    r = results['remap']
    out += ['## Tras la regeneración del 2026-11-14', '']
    if r:
        out += [_field('Emparejamiento por contenido', _remap(r['remap'])),
                _field('Clave actual', r['key'] if r['remap'].startswith(remap.CONTENT)
                       else None)]
    p5 = results['phase5']
    if wit in ('Ce', 'Se'):
        out += ['', f'Evidencia existente, fase 5 ({versions["phase5"]}):', '']
        if p5:
            out += [_field('Estado', p5['status']), _field('Tipo de diferencia', p5['kind']),
                    _field('Toca la palabra', p5['touches']), _field('Fuente', p5['source']),
                    _field('Detalle', p5['detail'])]
        else:
            out += ['—']
    out += ['', '## Procedencia', '',
            _field('Marco y muestra (C0)', f'`{sampling.C0}`'),
            _field('XML del estudio', f'`{STUDY_XML}`')]
    return '\n'.join(out).rstrip() + '\n'


def build():
    sample = _rows('sample.tsv')
    sample.sort(key=lambda r: int(r['order']))
    tables = {k: _by_key(v) for k, v in SOURCES.items() if k != 'remap'}
    remapped = {r['c0_note'] and f"{r['unit']}|{r['c0_note']}|{r['witness']}": r
                for r in _rows(SOURCES['remap'])}
    versions = {k: _commit_of(v) for k, v in SOURCES.items()}
    unit_file = remap._unit_files()
    study = StudyXML()
    os.makedirs(DOSSIERS, exist_ok=True)
    index = ['# Expedientes del estudio de precisión', '',
             'Un expediente por afirmación de la muestra, en el orden aleatorio del sorteo. '
             'Sin estrato, concordancia ni puntuación.', '']
    missing = 0
    for r in sample:
        key = r['key']
        name = unit_file.get(r['unit'])
        claim, ctx = study.claim(name, r['unit'], r['note'], r['witness']) if name \
            else (None, None)
        missing += claim is None
        rem = remapped.get(key)
        results = {k: tables[k].get(key) for k in ('A', 'A_address', 'B', 'B_amended')}
        results['remap'] = rem
        results['phase5'] = tables['phase5'].get(rem['key']) if rem and \
            rem['remap'].startswith(remap.CONTENT) else None
        with open(os.path.join(DOSSIERS, file_name(key)), 'w', encoding='utf-8') as fh:
            fh.write(render(key, claim, ctx, results, versions))
        index.append(f'{r["order"]}. [{key}]({file_name(key)})')
    with open(os.path.join(DOSSIERS, 'index.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(index) + '\n')
    return len(sample), missing


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args(argv)
    n, missing = build()
    print(f'{n} expedientes, {missing} sin afirmación hallada en el XML del estudio')
    return 0


if __name__ == '__main__':
    sys.exit(main())
