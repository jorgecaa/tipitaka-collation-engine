"""Non-invasive tracing of the engine stages behind `variantes`.

The engine is not modified. The functions `variantes` calls are wrapped for the
duration of one run; every wrapper delegates to the original and records its
arguments and result. The artifacts are written under `build/05-engine/`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from . import paths


@dataclass
class Tracer:
    engine: Any
    texts: dict[str, str]
    for_collation: list[dict] = field(default_factory=list)
    auxiliary_calls: int = 0
    windows: list[dict] = field(default_factory=list)
    blocks: list[dict] = field(default_factory=list)
    collate_calls: list[dict] = field(default_factory=list)
    tables: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    _originals: dict = field(default_factory=dict)
    _seen_forms: set = field(default_factory=set)
    _call_stack: list[dict] = field(default_factory=list)

    #: Row-level helpers whose input and output are compared. Every helper
    #: mutates `rows` in place or returns the rows it decided not to print;
    #: wrapping them records the decision without changing it.
    ROW_RULES = (
        '_merge_orphans', '_a_correspondences', '_split_order', '_class_b',
        '_additions', '_pull', '_split_at_mark', '_uncross_at_mark',
    )
    #: Post-collation filters over the variant list.
    VARIANT_RULES = ('_junta_ms', '_note_exceptions', '_coherence', '_withdraw_truncated')

    def install(self) -> None:
        engine = self.engine
        self._originals['_for_collation'] = engine._for_collation
        self._originals['trim_window'] = engine.trim_window
        self._originals['blocks'] = engine.blocks
        self._originals['_collate'] = engine._collate

        engine._for_collation = self._wrap_for_collation(self._originals['_for_collation'])
        engine.trim_window = self._wrap_trim(self._originals['trim_window'])
        engine.blocks = self._wrap_blocks(self._originals['blocks'])
        engine._collate = self._wrap_collate(self._originals['_collate'])

        for name in self.ROW_RULES:
            self._originals[name] = getattr(engine, name)
            setattr(engine, name, self._wrap_rows(name, self._originals[name]))
        for name in self.VARIANT_RULES:
            self._originals[name] = getattr(engine, name)
            setattr(engine, name, self._wrap_variant_list(name, self._originals[name]))
        self._originals['transposed'] = engine.transposed
        engine.transposed = self._wrap_transposed(self._originals['transposed'])

        try:
            import collatex
            self._originals['collatex.collate'] = collatex.collate
            collatex.collate = self._wrap_table(collatex.collate)
        except Exception:                                # noqa: BLE001
            pass
        try:
            from foureditions.alignment import cython_aligner
            self._originals['cython_aligner.table'] = cython_aligner.table
            cython_aligner.table = self._wrap_table(cython_aligner.table)
        except Exception:                                # noqa: BLE001
            pass

    def uninstall(self) -> None:
        engine = self.engine
        for name in ('_for_collation', 'trim_window', 'blocks', '_collate',
                     'transposed', *self.ROW_RULES, *self.VARIANT_RULES):
            if name in self._originals:
                setattr(engine, name, self._originals[name])
        try:
            import collatex
            if 'collatex.collate' in self._originals:
                collatex.collate = self._originals['collatex.collate']
        except Exception:                                # noqa: BLE001
            pass
        try:
            from foureditions.alignment import cython_aligner
            if 'cython_aligner.table' in self._originals:
                cython_aligner.table = self._originals['cython_aligner.table']
        except Exception:                                # noqa: BLE001
            pass

    # ------------------------------------------------------------ wrappers
    def _wrap_for_collation(self, original):
        def wrapped(text: str) -> str:
            out = original(text)
            label = self._label(text)
            if label != 'auxiliary':
                key = hashlib.sha1(text.encode()).hexdigest()[:12]
                if key not in self._seen_forms:
                    self._seen_forms.add(key)
                    self.for_collation.append({
                        'key': key,
                        'label': label,
                        'input_words': len(text.split()),
                        'output_words': len(out.split()),
                        'output': out,
                    })
            else:
                self.auxiliary_calls += 1
            return out
        return wrapped

    def _wrap_trim(self, original):
        def wrapped(base: str, witness: str) -> str:
            out = original(base, witness)
            self.windows.append({
                'base_words': len(base.split()),
                'before_words': len(witness.split()),
                'after_words': len(out.split()),
                'trimmed_words': len(witness.split()) - len(out.split()),
                'before': _preview(witness),
                'after': _preview(out),
                'after_text': out,
            })
            return out
        return wrapped

    def _wrap_blocks(self, original):
        def wrapped(base: str, prepared: dict, aparte: bool = False):
            out = original(base, prepared, aparte=aparte)
            self.blocks.append({
                'base_words': len(base.split()),
                'blocks': [
                    {
                        'base_words': len(segment.split()),
                        'witnesses': {sig: len(text.split()) for sig, text in segs.items()},
                    }
                    for segment, segs in out
                ],
            })
            return out
        return wrapped

    def _wrap_collate(self, original):
        def wrapped(*args, **kwargs):
            base = args[0]
            prepared = dict(args[1]) if len(args) > 1 else {}
            shift = args[5] if len(args) > 5 else kwargs.get('shift', 0)
            siglum = self.engine.SIGLUM
            context = {
                'call': len(self.collate_calls) + 1,
                'shift': int(shift or 0),
                'labels': [siglum[self.engine.BASE]] + list(prepared),
            }
            self._call_stack.append(context)
            try:
                out = original(*args, **kwargs)
            finally:
                self._call_stack.pop()
            self.collate_calls.append({
                'block': context['call'],
                'base': str(base),
                'base_words': len(str(base).split()),
                'prepared': prepared,
                'variants': len(out[0]) if out else 0,
            })
            return out
        return wrapped

    def _wrap_rows(self, name, original):
        """Record a row-mutating rule by diffing its rows before and after."""
        rule = name.lstrip('_')

        def wrapped(rows, *args, **kwargs):
            before = _snapshot(rows)
            out = original(rows, *args, **kwargs)
            after = _snapshot(rows)
            self._record_rows(rule, before, after, out, args)
            return out
        return wrapped

    def _record_rows(self, rule: str, before: list, after: list,
                     result, args: tuple) -> None:
        if not self._call_stack:
            return
        context = self._call_stack[-1]
        jb = args[0] if args and isinstance(args[0], int) else 0
        before_ids = {id(row): (index, cells, row)
                      for index, (row, cells) in enumerate(before)}
        after_ids = {id(row): (index, cells, row)
                     for index, (row, cells) in enumerate(after)}
        offsets = _base_offsets(before, jb)
        changes = []
        for rid, (index, cells, _row) in before_ids.items():
            if rid not in after_ids:
                continue
            other = after_ids[rid][1]
            for j in range(min(len(cells), len(other))):
                if cells[j] == other[j]:
                    continue
                base = cells[jb] if jb < len(cells) else ''
                start = context['shift'] + offsets[index] + 1
                end = start + max(1, len(base.split())) - 1
                changes.append({
                    'row': index + 1,
                    'witness': context['labels'][j] if j < len(context['labels'])
                    else str(j),
                    'base': _preview(base, 60),
                    'from': start if base else None,
                    'to': end if base else None,
                    'before': _preview(cells[j], 90),
                    'after': _preview(other[j], 90),
                })
        summary = _rule_summary(rule, result)
        if not changes and not summary:
            return
        record = {
            'call': context['call'],
            'rule': rule,
            'changes': changes[:40],
            'changes_total': len(changes),
            'rows_added': len(set(after_ids) - set(before_ids)),
            'rows_removed': len(set(before_ids) - set(after_ids)),
        }
        if summary:
            record['summary'] = summary
        self.decisions.append(record)

    def _wrap_transposed(self, original):
        def wrapped(vars_):
            out = original(vars_)
            if out:
                spans = [
                    {'witness': witness,
                     'from': vars_[a].position,
                     'to': vars_[b].position}
                    for witness, runs in sorted(out.items())
                    for a, b in runs
                ]
                self.decisions.append({
                    'call': None,
                    'rule': 'transposition',
                    'spans': spans,
                    'summary': {'spans': len(spans)},
                })
            return out
        return wrapped

    def _wrap_variant_list(self, name, original):
        """Record a post-collation filter that adds or removes readings."""
        rule = name.lstrip('_')

        def wrapped(vs, *args, **kwargs):
            before = {v.position: dict(v.readings) for v in vs}
            out = original(vs, *args, **kwargs)
            after = {v.position: dict(v.readings) for v in out}
            changes = []
            for position in sorted(set(before) | set(after)):
                old, new = before.get(position, {}), after.get(position, {})
                for witness in sorted(set(old) | set(new)):
                    if old.get(witness) == new.get(witness):
                        continue
                    changes.append({
                        'position': position,
                        'witness': witness,
                        'before': old.get(witness, ''),
                        'after': new.get(witness, ''),
                    })
            if changes:
                self.decisions.append({
                    'call': self._call_stack[-1]['call'] if self._call_stack else None,
                    'rule': rule,
                    'changes': changes[:40],
                    'changes_total': len(changes),
                })
            return out
        return wrapped

    def _wrap_table(self, original):
        def wrapped(collation, *args, **kwargs):
            out = original(collation, *args, **kwargs)
            try:
                data = json.loads(out) if isinstance(out, str) else out
                self.tables.append({
                    'witnesses': data.get('witnesses', []),
                    'rows': list(zip(*data.get('table', []))),
                })
            except Exception:                            # noqa: BLE001
                pass
            return out
        return wrapped

    def _label(self, text: str) -> str:
        for edition, value in self.texts.items():
            if text == value:
                return edition
        return 'auxiliary'

    # ------------------------------------------------------------ output
    def gate_rows(self) -> list[dict]:
        """One row per witness, with the gate's own measure (`collate.gate_score`): the overlap
        as printed and, where that falls short, with the witness's divisions joined, so that
        `admitted` says whether the witness passes the measure `variantes` reads. Eᵉ's other
        admissions there (its text expanded, `PTS_GATE_EXCEPTIONS`, the short unit, the Jātaka
        gate) are not a measure and are not in this table."""
        threshold = getattr(self.engine, 'WITNESS_THRESHOLD', None)
        base = self.texts.get('vri', '')
        rows = []
        for edition, text in self.texts.items():
            if edition == 'vri':
                score, joined = 1.0, None
            else:
                score, joined = self.engine.gate_score(base, text)
            rows.append({
                'edition': edition,
                'words': len(text.split()),
                'overlap': round(score, 6),
                'threshold': threshold,
                'admitted': edition == 'vri' or threshold is None or score >= threshold
                or (joined is not None and joined >= threshold),
                'overlap_joined': None if joined is None else round(joined, 6),
            })
        return rows


def _preview(text: str, limit: int = 140) -> str:
    text = re.sub(r'\s+', ' ', str(text)).strip()
    return text if len(text) <= limit else text[:limit] + '…'


def _snapshot(rows: list) -> list:
    """Rows with their cells and a live reference.

    The reference keeps the list alive until the diff is taken; CPython may
    otherwise reuse the `id` of a split row for one of its replacements.
    """
    return [(row, [str(cell) for cell in row]) for row in rows]


def _base_offsets(snapshot: list, jb: int) -> list:
    """Base words before each row, for translating a row to a base position."""
    offsets, position = [], 0
    for _, cells in snapshot:
        offsets.append(position)
        if jb < len(cells):
            position += len(cells[jb].split())
    return offsets


def _rule_summary(rule: str, result) -> dict:
    if rule in ('split_order', 'class_b'):
        if not result:
            return {}
        return {
            'cells': len(result),
            'witnesses': sorted({witness for s in result.values() for witness in s}),
        }
    if rule == 'additions':
        added, complete = result
        if not added and not complete:
            return {}
        return {'additions': len(added), 'complete': len(complete)}
    return {}


def _cell_text(value) -> str:
    if value is None:
        return ''
    if isinstance(value, str):
        return ' '.join(value.split()).replace('qnullq', '…')
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, dict):
                parts.append(str(item.get('t') or item.get('n') or ''))
            else:
                parts.append(str(item))
        return ' '.join(''.join(parts).split()).replace('qnullq', '…')
    if isinstance(value, dict):
        return str(value.get('t') or value.get('n') or '').strip().replace('qnullq', '…')
    return str(value).strip().replace('qnullq', '…')


def publish(tracer: Tracer, report: dict, root: Path | None = None) -> dict:
    """Write the intermediate stages of one `variantes` run."""
    root = root or (paths.BUILD / '05-engine')
    if root.exists():
        import shutil
        shutil.rmtree(root)
    (root / '01-collation-form').mkdir(parents=True)
    (root / '05-prepared').mkdir()
    (root / '06-alignment').mkdir()

    gate = tracer.gate_rows()
    _write_tsv(root / '00-gate.tsv',
               ['edition', 'words', 'overlap', 'threshold', 'admitted', 'overlap_joined'],
               [[g['edition'], g['words'], f"{g['overlap']:.6f}",
                 g['threshold'] if g['threshold'] is not None else '',
                 'yes' if g['admitted'] else 'no',
                 '' if g['overlap_joined'] is None else f"{g['overlap_joined']:.6f}"]
                for g in gate])

    for record in tracer.for_collation:
        _write(root / '01-collation-form' / f"{record['label']}.txt", record['output'])
    _write(root / '01-collation-form' / 'auxiliary.tsv',
           f'auxiliary_for_collation_calls\t{tracer.auxiliary_calls}\n')

    prepared = _prepared_by_text(tracer)
    _write_tsv(root / '02-windows.tsv',
               ['witness', 'base_words', 'before_words', 'after_words', 'trimmed', 'before', 'after'],
               [[prepared.get(w['after_text'], '?'), w['base_words'], w['before_words'],
                 w['after_words'], w['trimmed_words'], w['before'], w['after']]
                for w in tracer.windows])

    block_rows = []
    for index, record in enumerate(tracer.blocks, 1):
        scope = 'ms' if record['blocks'] and set(record['blocks'][0]['witnesses']) == {'Ms'} else 'main'
        for j, block in enumerate(record['blocks'], 1):
            block_rows.append([scope, f'{index}.{j}', block['base_words'],
                               json.dumps(block['witnesses'], ensure_ascii=False, sort_keys=True)])
    _write_tsv(root / '03-blocks.tsv', ['scope', 'block', 'base_words', 'witness_words'], block_rows)

    _write_tsv(root / '04-collate-calls.tsv',
               ['call', 'scope', 'base_words', 'witnesses', 'variants'],
               [[c['block'],
                 'ms' if set(c['prepared']) == {'Ms'} else 'main',
                 c['base_words'], ', '.join(sorted(c['prepared'])), c['variants']]
                for c in tracer.collate_calls])

    for index, call in enumerate(tracer.collate_calls, 1):
        _write(root / '05-prepared' / f'block-{index:02d}-base.txt', _base_for(call))
        for siglum, text in sorted(call['prepared'].items()):
            _write(root / '05-prepared' / f'block-{index:02d}-{siglum}.txt', text)

    for index, table in enumerate(tracer.tables, 1):
        lines = ['column\t' + '\t'.join(table['witnesses'])]
        for number, row in enumerate(table['rows'], 1):
            cells = [_cell_text(cell) or '∅' for cell in row]
            lines.append(str(number) + '\t' + '\t'.join(cells))
        _write(root / '06-alignment' / f'block-{index:02d}.tsv', '\n'.join(lines) + '\n')

    _write(root / '07-diagnostics.json',
           json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + '\n')

    _write(root / '08-decisions.jsonl',
           '\n'.join(json.dumps(record, ensure_ascii=False, sort_keys=True)
                     for record in tracer.decisions))

    return {
        'root': paths.display(root),
        'gate': len(gate),
        'collation_forms': len(tracer.for_collation),
        'auxiliary_calls': tracer.auxiliary_calls,
        'windows': len(tracer.windows),
        'blocks': sum(len(b['blocks']) for b in tracer.blocks),
        'collate_calls': len(tracer.collate_calls),
        'main_raw_variants': next((c['variants'] for c in tracer.collate_calls
                                   if set(c['prepared']) != {'Ms'}), 0),
        'tables': len(tracer.tables),
        'decisions': len(tracer.decisions),
    }


def _prepared_by_text(tracer: Tracer) -> dict[str, str]:
    out = {}
    for call in tracer.collate_calls:
        for siglum, text in call['prepared'].items():
            out[text] = siglum
    return out


def _base_for(call: dict) -> str:
    """The base segment as a string, for the prepared-text file."""
    base = call.get('base')
    return str(base) if base is not None else ''


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if text.endswith('\n') else text + '\n', encoding='utf-8')


def _write_tsv(path: Path, headers: list[str], rows: list[list]) -> None:
    lines = ['\t'.join(headers)]
    for row in rows:
        lines.append('\t'.join(str(value) for value in row))
    _write(path, '\n'.join(lines) + '\n')
