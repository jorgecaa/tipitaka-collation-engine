#!/usr/bin/env python3
"""senala — the DeepSeek API, surgical, to SITE what the reviewer does not site.

It is the first application of Jorge's rule of 2026-10-06 (`CLAUDE.md`): the API
is used **outside the road**, **never as a verdict**, and with **questions of
pointing, not of judging**.

**The job, and why this one.** The reviewer leaves unconcluded the claims whose
lemma it cannot site: in the five units that have been composed they are **44 of 351**.
The cause is measured —the 8+8-word context does not tell which of the
twenty-odd occurrences of a formula the note refers to— and it is long-range:
everything the project has for siting is local (suffix array, `_bound`, the
siter). And reweighing the local evidence was already measured and moves nothing (`idf`,
p ≈ 0.56). This does not reweigh: **it reads the whole unit**.

**The question is one of pointing.** It is given the witness's text —the whole unit,
which fits easily— and the base passage with its note, and it is asked for **the fragment
of the witness corresponding to that note**, with context, plus a single label: whether
there the witness `lee`, `abrevia` or `no_trae`. Never "is this apparatus right?": that
turns an opinion in good prose into a datum.

**The index is computed by this module, not by the model.** Counting is what a model
does badly and an exact search does well: the returned fragment's
position in the witness's window is searched, with the reviewer's SITING yardstick
(`_for_locating`), and if the fragment appears more than once **none is chosen**: it is
declared ambiguous. So the arithmetic does not leave the repository.

**And the verdict is not given by the model.** It contributes the SITE; the
`confirmada/desmentida/no concluyente` is still given by the calibrated rules of
`revision` on that site. The model sees further; it decides the same as always.

**And it is not given the candidate occurrences** even if the siter has them: that would
impose on it the hypothesis being tested —that the site is among those that
tied—, and if that set were incomplete the model could not escape from
it.

**Everything is frozen.** Each answer is kept with model, date, prompt and
parameters in a JSON (`senala-<unidad>.json`), and what the pipeline reads some day
will be that JSON, never the API. Determinism and harness intact.

Usage:
    python3 senala.py --seco MN-1.acta.json      # shows the prompt, does not call
    python3 senala.py MN-1.acta.json             # calls (needs the key)
    python3 senala.py MN-1.acta.json --limite 3  # only three cases, to try
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
import datetime
import hashlib
import json
import os
import sys

pass  # Package imports do not depend on the workspace directory.

from foureditions.apparatus import revision as R                                             # noqa: E402

#: The model. **Always `deepseek-flash`, never `deepseek-v4-pro`** (Jorge,
#: 2026-10-06): "if a question is not answered by the cheap model, the expensive one is not
#: asked, it is measured why it is not answered". `test_senala.py` fails if
#: any other model name appears in the repository.
MODEL = 'deepseek-flash'
BASE_URL = 'https://api.deepseek.com'
#: The model's thinking mode. **Off** (Jorge, 2026-10-06: "so that it works
#: faster, you can deactivate thinking"). The task is pointing to a passage, not
#: reasoning about it, and thinking mode costs seconds per case.
#:
#: And there is one more reason, which the API documentation says and this module
#: checked without knowing it: **in thinking mode `temperature` has no effect**. The
#: `temperature=0` that was here fixed nothing, and that is why the same case gave
#: site 712 in one run and 658 in another, with an identical prompt. With thinking
#: off, the temperature rules again.
THINK = False
#: How much it is let think when it thinks. `high` is the API's default value
#: and with 44 cases in one call what it costs was measured: **65,536 output
#: tokens —the cap— spent on the reasoning chain and ZERO characters of
#: answer** (2026-10-06, 4 min 25 s for nothing). With `low` it thinks less and gets
#: to answer.
EFFORT = 'low'

#: Where the key lives. The environment first —which is what the rule commands— and if not,
#: a file outside the repository, so as never to have it in the history.
KEY_ROUTES = ('~/.config/deepseek.key', '~/.deepseek-api-key')
WIDTH = 8            # context words on each side of the lemma, like the reviewer
LINE = 20           # words per line when numbering the witness
MARGIN = 25          # how much the region the model bounds is widened, on each side
GROUND_TRUTH_LENGTH = 24    # context with which the known truth is fabricated


def clave() -> str:
    """The key, from the environment or from the file. Never from the repository."""
    v = os.environ.get('DEEPSEEK_API_KEY')
    if v:
        return v.strip()
    for path in KEY_ROUTES:
        r = os.path.expanduser(path)
        if os.path.exists(r):
            with open(r) as fh:
                return fh.read().strip()
    raise SystemExit('falta DEEPSEEK_API_KEY (entorno o ~/.config/deepseek.key)')


def casos(acta_path: str) -> list:
    """The claims the reviewer leaves UNCONCLUDED, with what is needed
    to ask about them: the lemma, its context, the claim and the witness."""
    record = json.load(open(acta_path))
    words, crudos = R._windows(record)
    base = [str(p) for p in (record.get('lema_base') or [])]
    r = R.review(record)
    por_id = {n['id']: n for n in r['notas']}
    excluded = []
    for note in (record.get('notas') or []):
        if note.get('remite'):
            continue
        seen = por_id.get(note['id'], {}).get('veredictos', [])
        for v in seen:
            if v['veredicto'] != 'no concluyente':
                continue
            witness = v['testigo']
            edition = R._EDITION.get(witness, witness.lower())
            window = words.get(edition)
            if not window:
                continue
            lemma = R._words(note.get('lema') or '')
            position = int(note.get('posicion') or 0)
            start = max(0, position - len(lemma))
            left = base[max(0, start - WIDTH):start]
            right = base[position:position + WIDTH]
            excluded.append({
                'clave': note['clave'], 'id': note['id'], 'testigo': witness,
                'edicion': edition, 'lema': lemma,
                'base_antes': left, 'base_despues': right,
                'ancla': note.get('ancla'), 'afirmado': v['afirmado'],
                'etiqueta': v['etiqueta'], 'clase': v['clase'],
                'motivo': v['detalle'], 'ventana': window,
                'cita': (record.get('loci') or {}).get(edition, {}),
            })
    return excluded


def _numbered(window: list) -> str:
    """The witness's text in lines of `LINE` words, numbered.

    The numbering is not for the model to count —we compute the index
    ourselves— but so that it can CITE without copying wrongly: it can say "line 12" and
    we check that what it says is there.
    """
    lines = []
    for i in range(0, len(window), LINE):
        chunk = ' '.join(window[i:i + LINE])
        lines.append(f'{i + 1:>5}  {chunk}')
    return '\n'.join(lines)


INSTRUCTION = """Trabajas como Helmer Smith: colacionas cuatro ediciones del Canon \
Pāli —la birmana (VRI/CST), la tailandesa (Se), la de la PTS (Ee) y la singalesa \
(BJT)— y tu oficio es decir DÓNDE está un pasaje en un testigo. No si la edición \
acierta: eso no se te pregunta.

Tres cosas de este oficio, y son las que deciden:

1. Cada edición tiene su ortografía y su división de palabra. `paṭhaviṃ` y \
`pathaviṃ`, `mā abhinandī` y `mābhinandi`, `dhammaṃ` y `dhammaṁ` son el mismo \
pasaje escrito de dos maneras. Al copiar, respeta lo que el testigo imprime: no lo \
corrijas, no lo normalices, no lo completes.
2. Un testigo que no repite una fórmula la abrevia con sus propias marcas \
—puntos suspensivos, `pe`, `la`, `pa`, una remisión, un peyyāla—. Eso NO es que le \
falte el pasaje: es que lo abrevia, y son dos cosas distintas que hay que distinguir.
3. En texto formulario la misma frase aparece muchas veces. Sitúa por lo que la \
rodea, no por la frase; y si lo que la rodea tampoco basta, dilo en vez de elegir.

**LA REGLA QUE MANDA SOBRE TODAS: el fragmento se COPIA, no se compone.** Tiene que \
poder encontrarse palabra por palabra en el texto del testigo que se te ha dado, \
seguido y sin saltos. El repositorio lo comprueba literalmente: si no aparece, la \
respuesta se descarta y el trabajo se pierde. Así que:

- **No empalmes trozos de sitios distintos.** Si el testigo no trae el pasaje, \
copia las palabras que están JUSTO ANTES y JUSTO DESPUÉS del hueco, tal como se \
imprimen, y nada más: no rellenes el hueco con lo que la base dice allí.
- **No parafrasees ni normalices.** Copia con su ortografía, su división de palabra \
y sus marcas.
- **Si no puedes copiar un fragmento literal, responde "ambiguo".** Es una respuesta \
buena: vale más que un fragmento inventado, que se descarta y no sitúa nada.

Tu tarea, y solo esta: LOCALIZAR el punto del testigo que corresponde al lema de \
la nota. Las cuatro etiquetas, y hay que elegir UNA:

- "lee": el testigo trae ahí palabras propias donde la base trae el lema.
- "abrevia": el testigo NO repite la fórmula, sino que la abrevia o remite a ella \
(puntos suspensivos, `pe`, `la`, `pa`, una remisión). **Es corriente: no la \
confundas con "lee" sólo porque alrededor haya texto.**
- "no_trae": el testigo no trae nada correspondiente a ese punto, ni el lema ni una \
marca de abreviación.
- "ambiguo": no se puede situar sin ambigüedad, o no se puede copiar un fragmento \
literal.

NO juzgues si el aparato acierta o se equivoca. No es tu tarea y no te la pedimos. \
Solo sitúa.

Responde SOLO con un objeto JSON. Un caso suelto:
{"fragmento": "...", "linea": <número de la línea donde empieza el fragmento>, \
"etiqueta": "lee|abrevia|no_trae|ambiguo", "motivo": "una frase corta"}
Varios casos a la vez:
{"respuestas": [{"id": "<el id del caso>", "fragmento": "...", "linea": <n>, \
"etiqueta": "lee|abrevia|no_trae|ambiguo", "motivo": "una frase corta"}, ...]}"""


def question(caso: dict) -> str:
    """The user message: the note, the base passage and the whole witness."""
    before = ' '.join(caso['base_antes'])
    after = ' '.join(caso['base_despues'])
    lemma = ' '.join(caso['lema'])
    if caso['clase'] == 'lectura':
        claim = (f'El aparato atribuye a {caso["testigo"]} la lectura '
                  f'«{caso["afirmado"]}» en ese punto.')
    else:
        claim = (f'El aparato dice que {caso["testigo"]} NO trae ahí el lema '
                  f'(lo marca como «{caso["etiqueta"]}»).')
    return f"""UNIDAD: {caso.get('unidad') or ''} · TESTIGO: {caso['testigo']} \
(edición {caso['edicion']}) · cita: {caso.get('cita')}

PASAJE DE LA BASE, con el lema de la nota entre dobles corchetes:
... {before} [[{lemma}]] {after} ...

LO QUE AFIRMA EL APARATO SOBRE ESTE TESTIGO: {claim}

TEXTO DEL TESTIGO, entero y numerado por líneas (la numeración es la posición de \
la primera palabra de cada línea):
{_numbered(caso['ventana'])}

Sitúa el punto en el testigo y responde con el JSON pedido."""


def map_over(fragment: str, window: list):
    """Where the returned fragment falls, in the witness's words.

    It is computed by this module and not by the model: the fragment is searched with the reviewer's
    SITING yardstick. If it appears more than once it returns None — none is chosen—, and
    if it does not appear, too: a fragment that is not there sites nothing.
    """
    f = [R._for_locating(p) for p in R._words(fragment or '')]
    v = [R._for_locating(p) for p in window]
    if not f or len(f) > len(v):
        return None
    sites = [i for i in range(len(v) - len(f) + 1) if v[i:i + len(f)] == f]
    if len(sites) != 1:
        return None
    return sites[0], len(f)


def _summary_prompt(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _ground_truth_site(window: list, context: list):
    """Where the lemma falls according to the LONG context, if that site is unique.

    It is the same truth by construction that `medir_idf.py` uses —and the reason
    this is a measure and not an opinion—: where the long context does not tie, it is
    known which was the right site, and the model is scored against that.
    """
    c = [R._for_locating(p) for p in context]
    anchors = [R._for_locating(p) for p in window]
    if not c or len(anchors) < len(c):
        return None
    count = collections.Counter(anchors)
    best, sites = 0.0, []
    for i in range(len(anchors) - len(c) + 1):
        points = sum(R._weigh(w, count, 'local')
                     for k, w in enumerate(c) if anchors[i + k] == w)
        if points > best + 1e-9:
            best, sites = points, [i]
        elif abs(points - best) <= 1e-9 and points:
            sites.append(i)
    if len(sites) != 1:
        return None
    return sites[0] if sum(1 for k, w in enumerate(c)
                            if anchors[sites[0] + k] == w) >= R.MINIMUM else None


def score(senala_path: str, record_path: str) -> dict:
    """Scores what the model sited: verdict by the rules, and truth beside it.

    **The model's fragment is NOT the lemma's site, and confusing them was the
    first error of this module** (2026-10-06, seen in the first three cases:
    two «site ≠ truth» by 5 and 2 words that were really the same site, and
    three `confirmada` confirming by accident because the anchor fell a few words
    before). The fragment is a **window of 6–12 words**, so it serves to
    BOUND: from the whole unit to ~60 words. And **inside that region the usual
    siter chooses**, which is the one that knows how to count. The model contributes what it knows how to
    do —find the passage in formulaic text— and the rules what they know how to
    do.

    Two different things, and they should not be confused:

    - **The verdict is given by the reviewer's calibrated rules** on the site.
    - **The truth by construction** (`_ground_truth_site`, long context) says, where
      it exists, whether the site was the right one — and also whether it fell inside the region
      the model bounded, which is its own merit.
    """
    frozen = json.load(open(senala_path))
    record = json.load(open(record_path))
    words, crudos = R._windows(record)
    base = [str(p) for p in (record.get('lema_base') or [])]
    por_clave = {n['clave']: n for n in record['notas']}
    c = collections.Counter()
    rows = []
    for caso in frozen['casos']:
        note = por_clave.get(caso['clave'])
        if note is None:
            continue
        edition = R._EDITION.get(caso['testigo'], caso['testigo'].lower())
        window = words.get(edition) or []
        lemma = R._words(note.get('lema') or '')
        position = int(note.get('posicion') or 0)
        start = max(0, position - len(lemma))
        left_c = base[max(0, start - WIDTH):start]
        context_c = left_c + base[position:position + WIDTH]
        before = len(left_c)
        left_l = base[max(0, start - GROUND_TRUTH_LENGTH):start]
        context_l = left_l + base[position:position + GROUND_TRUTH_LENGTH]

        witness_claim = caso.get('respuesta') or {}
        model_label = str(witness_claim.get('etiqueta', '')).strip()
        frag = map_over(witness_claim.get('fragmento', ''), window)
        ground_truth = _ground_truth_site(window, context_l)
        ground_truth = None if ground_truth is None else ground_truth + len(left_l)
        c['casos'] += 1
        row = {'clave': caso['clave'], 'testigo': caso['testigo'],
                'etiqueta_modelo': model_label, 'sitio': None,
                'verdad': ground_truth, 'verdad_en_region': None,
                'veredicto': '', 'motivo': ''}
        if model_label == 'ambiguo':
            row['veredicto'] = 'el modelo se calla'
            c['el modelo se calla'] += 1
            rows.append(row)
            continue
        if frag is None:
            row['veredicto'] = 'fragmento no localizable'
            c['fragmento no localizable'] += 1
            rows.append(row)
            continue
        a = max(0, frag[0] - MARGIN)
        b = min(len(window), frag[0] + frag[1] + MARGIN)
        if ground_truth is not None:
            en_region = a <= ground_truth < b
            row['verdad_en_region'] = en_region
            c['verdad en la región' if en_region else 'verdad FUERA de la región'] += 1
        s = R._place(context_c, window[a:b], R.MINIMUM, 'local')
        if s is None:
            row['veredicto'] = 'no concluyente'
            row['motivo'] = 'el contexto no se sitúa ni dentro de la región'
            c['no concluyente'] += 1
            rows.append(row)
            continue
        startup = a + s[0] + before
        row['sitio'] = startup
        span = window[startup:startup + len(lemma)]
        if note.get('testigos', {}).get(caso['testigo'], {}).get('lectura'):
            reading = note['testigos'][caso['testigo']]['lectura']
            verdict, reason = R._judge_reading(
                reading, lemma, window, startup, True, False)
        else:
            label = note['testigos'][caso['testigo']].get('silencio') or 'om.'
            verdict, reason = R._judge_silence(
                lemma, span, label, caso['testigo'], startup,
                crudos.get(edition, ''), window, True, False)
        row['veredicto'], row['motivo'] = verdict, reason
        c[verdict] += 1
        if ground_truth is not None:
            c['sitio = verdad' if startup == ground_truth else 'sitio ≠ verdad'] += 1
        rows.append(row)
    return {'cuentas': dict(c), 'filas': rows}


def batch_prompt(por_unidad: dict, cases_: list) -> str:
    """The user message with ALL the cases: the witnesses once, and the list.

    **Why it is grouped by witness and the text is not repeated in each case**: the
    same unit appears in several claims, and its whole text weighs ~3,000
    tokens. Sending it once per unit instead of once per case is the
    difference between 44 windows and 5 — and the model does not need to read the same thing
    twice to answer two questions about it.
    """
    parts = ['TEXTOS DE LOS TESTIGOS (numerados por líneas; el número es la '
              'posición de la primera palabra de la línea). Cada caso dice a cuál '
              'de ellos se refiere.']
    for (unit, edition), window in sorted(por_unidad.items()):
        parts.append(f'\n--- TESTIGO: unidad {unit} · edición {edition} ---\n'
                      + _numbered(window))
    parts.append('\nCASOS A SITUAR (cada uno es una nota del aparato sobre un '
                  'testigo). El lema va entre dobles corchetes dentro de su '
                  'contexto de la base:')
    for c in cases_:
        before = ' '.join(c['base_antes'])
        after = ' '.join(c['base_despues'])
        lemma = ' '.join(c['lema'])
        if c['clase'] == 'lectura':
            claim = (f'el aparato atribuye a {c["testigo"]} la lectura '
                      f'«{c["afirmado"]}»')
        else:
            claim = (f'el aparato dice que {c["testigo"]} NO trae ahí el lema '
                      f'(lo marca como «{c["etiqueta"]}»)')
        parts.append(
            f'\n- id: {c["id_lote"]}\n'
            f'  unidad: {c["unidad"]} · testigo: {c["testigo"]} '
            f'(edición {c["edicion"]}) · cita: {c.get("cita")}\n'
            f'  base: ... {before} [[{lemma}]] {after} ...\n'
            f'  afirma: {claim}')
    parts.append(
        '\nVienen VARIOS casos a la vez: devuelve UNA respuesta por caso, con su '
        'id, y no omitas ninguna. Responde SOLO con:\n'
        '{"respuestas": [{"id": "<el id del caso>", "fragmento": "...", '
        '"etiqueta": "lee|abrevia|no_trae|ambiguo", "motivo": "una frase corta"}]}')
    return '\n'.join(parts)


def batch(routes: list) -> dict:
    """The cases of several actas in ONE single call, distributed to their files.

    One call instead of 44: it is what Jorge asked for (2026-10-06) so that this
    runs in one go. What must be watched, and is watched, is the COVERAGE —that
    as many answers come back as cases—: a model asked for 44
    answers at once may leave one out, and a missing answer is not a
    «no concluyente», it is a case not asked.
    """
    from openai import OpenAI
    todo, por_unidad = [], {}
    for path in routes:
        record = json.load(open(path))
        for c in casos(path):
            c['unidad'] = record.get('unidad')
            c['id_lote'] = f'{c["unidad"]}|{c["clave"]}|{c["testigo"]}'
            c['acta'] = path
            todo.append(c)
            por_unidad[(c['unidad'], c['edicion'])] = c['ventana']
    print(f'{len(todo)} casos de {len(routes)} unidades · '
          f'{len(por_unidad)} textos de testigo · una sola llamada')
    cli = OpenAI(api_key=clave(), base_url=BASE_URL)
    message = [{'role': 'system', 'content': INSTRUCTION},
           {'role': 'user', 'content': batch_prompt(por_unidad, todo)}]
    # **In the batch thinking is ON** (Jorge, 2026-10-06: "if you send only 1
    # group, then activate thinking"): a single call can afford
    # to think, and it is where thinking pays —choosing among four labels and copying
    # literally—. In series it is off, which is what makes it fast.
    resp = cli.chat.completions.create(
        model=MODEL, messages=message, temperature=0,
        reasoning_effort=EFFORT,
        response_format={'type': 'json_object'},
        extra_body={'thinking': {'type': 'enabled'}})
    message_resp = resp.choices[0].message
    text = message_resp.content or ''
    razon = getattr(message_resp, 'reasoning_content', None) or ''
    use = getattr(resp, 'usage', None)
    use = ({'entrada': getattr(use, 'prompt_tokens', None),
            'salida': getattr(use, 'completion_tokens', None)} if use else None)
    print(f'respuesta: {len(text)} caracteres · razonamiento: {len(razon)} '
          f'caracteres · uso {use}')
    if not text.strip():
        print('  AVISO: el modelo no devolvió respuesta (se lo gastó pensando)')
    try:
        witness_claim = json.loads(text)
    except Exception:                                          # noqa: BLE001
        print('la respuesta no es JSON; se guarda en crudo')
        witness_claim = {}
    dichas = {r.get('id'): r for r in (witness_claim.get('respuestas') or [])
              if isinstance(r, dict)}
    missing = [c['id_lote'] for c in todo if c['id_lote'] not in dichas]
    print(f'cobertura: {len(dichas)}/{len(todo)} respuestas'
          + (f' · FALTAN {len(missing)}: {missing[:5]}' if missing else ''))

    por_acta = {}
    for c in todo:
        r = dichas.get(c['id_lote'])
        por_acta.setdefault(c['acta'], []).append({
            'clave': c['clave'], 'testigo': c['testigo'],
            'afirmado': c['afirmado'], 'etiqueta': c['etiqueta'],
            'respuesta': r, 'crudo': json.dumps(r, ensure_ascii=False) if r else '',
            'uso': None})
    for path, cs in por_acta.items():
        record = json.load(open(path))
        target = os.path.splitext(path)[0].replace('.acta', '') + '.senala.json'
        with open(target, 'w') as fh:
            json.dump({'unidad': record.get('unidad'), 'modelo': MODEL,
                       'fecha': datetime.date.today().isoformat(),
                       'parametros': {'temperature': 0, 'thinking': True,
                                      'response_format': 'json_object',
                                      'lote': True, 'esfuerzo': EFFORT,
                                      'casos_en_la_llamada': len(todo)},
                       'instruccion': INSTRUCTION, 'uso': use,
                       'prompt_sha': _summary_prompt(INSTRUCTION),
                       'casos': cs}, fh, ensure_ascii=False, indent=1)
        print(f'  {target}: {len(cs)} casos')
    return {'casos': len(todo), 'respuestas': len(dichas), 'faltan': missing,
            'uso': use}


def llama(caso: dict, system: str) -> tuple:
    """One call, temperature 0, JSON output. Returns (answer, raw)."""
    from openai import OpenAI
    cli = OpenAI(api_key=clave(), base_url=BASE_URL)
    message = [{'role': 'system', 'content': system},
           {'role': 'user', 'content': question(caso)}]
    resp = cli.chat.completions.create(
        model=MODEL, messages=message, temperature=0,
        response_format={'type': 'json_object'},
        extra_body={'thinking': {'type': 'enabled' if THINK else 'disabled'}})
    text = resp.choices[0].message.content
    use = getattr(resp, 'usage', None)
    use = ({'entrada': getattr(use, 'prompt_tokens', None),
            'salida': getattr(use, 'completion_tokens', None)} if use else None)
    try:
        return json.loads(text), text, use
    except Exception:                                          # noqa: BLE001
        return None, text, use


def main(argv: list[str]) -> int:
    if '--lote' in argv:
        routes = [a for a in argv if a.endswith('.acta.json')]
        if not routes:
            print('hace falta al menos un acta: python3 senala.py --lote '
                  'MN-1.acta.json MN-14.acta.json ...')
            return 2
        batch(routes)
        return 0
    if '--puntua' in argv:
        i = argv.index('--puntua')
        frozen = argv[i + 1]
        actas = [a for a in argv if a.endswith('.json') and a != frozen]
        if not actas:
            print('hace falta el acta: python3 senala.py MN-1.acta.json '
                  '--puntua MN-1.senala.json')
            return 2
        r = score(frozen, actas[0])
        print(f'== {frozen} contra {actas[0]}')
        for k in sorted(r['cuentas']):
            print(f'   {k}: {r["cuentas"][k]}')
        print()
        for f in r['filas']:
            ground_truth = '—' if f['verdad'] is None else str(f['verdad'])
            mark = ('=' if f['verdad'] is not None and f['sitio'] == f['verdad']
                     else '≠' if f['verdad'] is not None else ' ')
            site = '  —  ' if f['sitio'] is None else f"{f['sitio']:>5}"
            print(f"   [{f['clave']:>8}] {f['testigo']}: modelo dice "
                  f"{f['etiqueta_modelo']:<8} · sitio {site} {mark} "
                  f"verdad {ground_truth:>5} · reglas: {f['veredicto']} {f['motivo']}")
        return 0
    dry = '--seco' in argv
    limite = None
    if '--limite' in argv:
        limite = int(argv[argv.index('--limite') + 1])
    routes = [a for a in argv if a.endswith('.json')]
    if not routes:
        print('hace falta un acta: python3 senala.py MN-1.acta.json')
        return 2
    path = routes[0]
    record = json.load(open(path))
    todo = casos(path)
    for c in todo:
        c['unidad'] = record.get('unidad')
    if limite:
        todo = todo[:limite]
    print(f"{record.get('unidad')}: {len(todo)} afirmaciones sin concluir, "
          f"a situar por señalar\n")

    if dry:
        c = todo[0]
        print('=' * 78)
        print('INSTRUCCIÓN DE SISTEMA\n')
        print(INSTRUCTION)
        print('=' * 78)
        print(f'MENSAJE DE USUARIO (caso {c["clave"]}, {c["testigo"]})\n')
        print(question(c))
        print('=' * 78)
        print(f'\n(tokens aproximados por caso: '
              f'{len(question(c).split()) * 2 + len(INSTRUCTION.split()) * 2} '
              f'· casos: {len(todo)})')
        return 0

    output = {'unidad': record.get('unidad'), 'modelo': MODEL,
              'fecha': datetime.date.today().isoformat(),
              # What was really asked. `temperature` only rules if thinking
              # is off: in thinking mode the API ignores it, and recording it as if
              # it fixed something would be lying in the artefact.
              'parametros': {'temperature': 0, 'thinking': THINK,
                             'response_format': 'json_object'},
              # The WHOLE prompt, not only its fingerprint: an artefact that does not say with
              # what it was produced cannot be compared with another. The fingerprint stays
              # to compare at a glance.
              'instruccion': INSTRUCTION,
              'prompt_sha': _summary_prompt(INSTRUCTION), 'casos': []}
    for c in todo:
        witness_claim, raw, use = llama(c, INSTRUCTION)
        m = map_over((witness_claim or {}).get('fragmento', ''), c['ventana'])
        output['casos'].append({
            'clave': c['clave'], 'testigo': c['testigo'],
            'afirmado': c['afirmado'], 'etiqueta': c['etiqueta'],
            'respuesta': witness_claim, 'crudo': raw, 'uso': use,
            'sitio': None if m is None else m[0],
            'palabras_fragmento': None if m is None else m[1],
        })
        print(f"  [{c['clave']}] {c['testigo']}: "
              f"{(witness_claim or {}).get('etiqueta', '¿?')} · "
              f"sitio {'calculado en ' + str(m[0]) if m else 'NO calculable'}"
              f" · {(witness_claim or {}).get('motivo', '')[:60]}")
    target = os.path.splitext(path)[0].replace('.acta', '') + '.senala.json'
    with open(target, 'w') as fh:
        json.dump(output, fh, ensure_ascii=False, indent=1)
    print(f'\ncongelado en {target} — {len(output["casos"])} respuestas, '
          f'modelo {MODEL}, {output["fecha"]}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
