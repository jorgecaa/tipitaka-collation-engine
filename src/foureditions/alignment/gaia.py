#!/usr/bin/env python3
"""gaia — the colony's memory sink.

Jorge's idea (2026-08-11). The ants of `colmena` each walk their
edition and come back to the centre with what they bring: the peyyāla they passed,
with their own page's reference, how many of their words they carried and the
accumulated drift. Gaia is what receives them on return — **it accumulates those memories
unit after unit and leaves them in a usable data structure**, instead of
each walk being lost when it ends.

It serves three things that cannot be done right now:

1. **Saying where each edition abbreviates, not just how many times.** The apparatus can
   declare «Eᵉ does not repeat here; it printed it at M I 92», which is a checkable
   claim, instead of a count without a place.

2. **Seeing what could NOT be closed.** Each ant also brings its stops without a
   span, with the cause. Without this the failure is invisible: the edition abbreviates, the
   apparatus calls it `om.`, and nothing warns that it is known to abbreviate but not how
   far. A silence that looks like a success.

3. **Measuring a change by its cause and not by its count.** «More spans» is a
   measure that cannot come out badly —a misplaced span counts the same— and it already led to
   nearly discarding a real improvement. With the causes separated one can
   ask whether the specific failure one wanted to fix goes down.

Gaia **decides nothing**: it collects. Who abbreviates is said by `peyyala`, how far by
the swarm, and what is printed in the apparatus is decided by `collate`.

    python3 gaia.py "MN 14" "MN 116"      # collects those units and summarises
    python3 gaia.py --libro MN --tope 40  # walks a book of the catastro
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
import json
from dataclasses import dataclass, field
from foureditions.config.records import constructor_values, record_values

from foureditions.alignment import colony
from foureditions.apparatus import sigla

SIGLUM = {c: sigla.of_edition(c) for c in sigla.EDITIONS}


@dataclass(frozen=True)
class Deposit:
    """A memory already deposited: which unit and which ant it came from."""
    unit: str
    edicion: str
    desde: int                  # base word where what is not printed starts
    hasta: int
    referencia: str             # where it does so in ITS edition
    brought: int                # its own words read until arriving
    derive: int                 # path integration

    _record_fields = {'unit': 'unidad', 'brought': 'traidas', 'derive': 'deriva'}

    @property
    def skipped(self) -> int:
        return self.hasta - self.desde + 1

    @property
    def libro(self) -> str:
        return self.unit.split()[0] if self.unit else ''

    def __str__(self) -> str:
        return (f'{self.unit} · {SIGLUM.get(self.edicion, self.edicion)} '
                f'{self.desde}-{self.hasta} ({self.skipped} palabras) '
                f'[{self.referencia}]')


@dataclass(frozen=True)
class Gap:
    """A stop that could not be closed, with its cause. What is missing is data too."""
    unit: str
    edicion: str
    stop: int
    cause: str
    referencia: str = ''

    _record_fields = {'unit': 'unidad', 'cause': 'causa', 'stop': 'parada'}

    @property
    def libro(self) -> str:
        return self.unit.split()[0] if self.unit else ''

    def __str__(self) -> str:
        return (f'{self.unit} · {SIGLUM.get(self.edicion, self.edicion)} '
                f'palabra {self.stop} [{self.referencia}]: {self.cause}')


@dataclass
class Gaia:
    """The sink: everything the ants have brought, accumulated."""
    deposits: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    units: list = field(default_factory=list)

    # ------------------------------------------------------------- collect
    def receive(self, unit: str, ants: list) -> 'Gaia':
        """The ants come back from a unit and deposit what they bring."""
        self.units.append(unit)
        for h in ants:
            for r in h.memory:
                self.deposits.append(Deposit(
                    unit, h.edicion, r.desde, r.hasta,
                    r.referencia, r.brought, r.derive))
            for p in h.unclosed:
                self.gaps.append(Gap(
                    unit, h.edicion, p.stop, p.cause, p.referencia))
        return self

    def walk(self, units: list, indices) -> 'Gaia':
        """Sends the ants through a list of units and collects everything."""
        for i in indices:
            try:
                hs = colony.carry(units, i)
            except Exception:
                continue
            self.receive(units[i]['id'], hs)
        return self

    # ------------------------------------------------------------- query
    def by_edition(self) -> dict:
        """How much each edition abbreviates and how much is left unclosed."""
        out = {}
        for e in SIGLUM:
            ds = [d for d in self.deposits if d.edicion == e]
            hs = [x for x in self.gaps if x.edicion == e]
            if not ds and not hs:
                continue
            skipped = sorted(d.skipped for d in ds)
            out[e] = {
                'tramos': len(ds),
                'palabras': sum(skipped),
                'mediana': skipped[len(skipped) // 2] if skipped else 0,
                'mayor': skipped[-1] if skipped else 0,
                'sin cerrar': len(hs),
                'causas': dict(collections.Counter(x.cause for x in hs).most_common()),
            }
        return out

    def by_book(self, edicion: str = None) -> dict:
        """Where it abbreviates, by book. An edition abbreviates where it suits it, and
        that varies from book to book more than from edition to edition."""
        out = collections.defaultdict(lambda: {'tramos': 0, 'palabras': 0})
        for d in self.deposits:
            if edicion and d.edicion != edicion:
                continue
            out[d.libro]['tramos'] += 1
            out[d.libro]['palabras'] += d.skipped
        return dict(out)

    def donde(self, unit: str) -> list:
        """Everything collected from a unit, deposits and gaps."""
        return ([d for d in self.deposits if d.unit == unit]
                + [h for h in self.gaps if h.unit == unit])

    def citations(self, edicion: str) -> list:
        """That edition's own references where it abbreviates, sorted.

        It is what an apparatus needs to declare it in a checkable way.
        """
        c = collections.Counter(d.referencia for d in self.deposits
                                if d.edicion == edicion and d.referencia)
        return c.most_common()

    def summary(self) -> dict:
        return {'unidades': len(self.units),
                'tramos': len(self.deposits),
                'sin cerrar': len(self.gaps),
                'por edición': self.by_edition()}

    # ------------------------------------------------------------- save
    def json(self) -> str:
        return json.dumps({'unidades': self.units,
                           'depositos': [record_values(d) for d in self.deposits],
                           'huecos': [record_values(h) for h in self.gaps]},
                          ensure_ascii=False, indent=1)

    @classmethod
    def from_json(cls, text: str) -> 'Gaia':
        d = json.loads(text)
        return cls([Deposit(**constructor_values(Deposit, x)) for x in d.get('depositos', [])],
                   [Gap(**constructor_values(Gap, x)) for x in d.get('huecos', [])],
                   d.get('unidades', []))


def collect(units: list, ids: list) -> Gaia:
    """Shortcut: collects these units by their canonical identifier."""
    by_id = {u['id']: k for k, u in enumerate(units)}
    return Gaia().walk(units, [by_id[x] for x in ids if x in by_id])


if __name__ == '__main__':
    import sys

    from foureditions.alignment import collate as collate

    args = sys.argv[1:]
    units = collate._units()
    if '--libro' in args:
        libro = args[args.index('--libro') + 1]
        limit = int(args[args.index('--tope') + 1]) if '--tope' in args else 25
        idx = [k for k, u in enumerate(units)
               if u['id'].split()[0] == libro
               and 'quarantine' not in u.get('flags', [])][:limit]
        g = Gaia().walk(units, idx)
    else:
        g = collect(units, args or ['MN 14'])

    r = g.summary()
    print(f"{r['unidades']} unidades · {r['tramos']} tramos · "
          f"{r['sin cerrar']} paradas sin cerrar\n")
    for e, d in r['por edición'].items():
        print(f"  {SIGLUM[e]}  {d['tramos']:4d} tramos, {d['palabras']:6d} palabras "
              f"(mediana {d['mediana']}, mayor {d['mayor']})")
        for cause, n in d['causas'].items():
            print(f'          sin cerrar · {cause}: {n}')
    for e in SIGLUM:
        cs = g.citations(e)
        if cs:
            print(f'\n  {SIGLUM[e]} abrevia en: '
                  + ', '.join(f'{ref} ({n})' for ref, n in cs[:6]))
