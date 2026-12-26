# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""cython_alineador — switches on the C aligner without touching the `vendor`.

**What it does** (`PLAN-cython.md` §3): if the compiled module is there (`build_cython.py`), and if
asked, it replaces two methods of `EditGraphAligner` —`fill_needleman_wunsch_table` and
`align_matching_tokens`— with versions that call the C and rebuild the same.

**What it does NOT do**: touch `vendor/collatex`. The original stays byte for byte as it came, and
the replacement is done from here, in an explicit place, with a way back and with the
Python road **by default**.

**And the `MatchCube` is not built** (Jorge's idea, 2026-10-07). The original builds a
dictionary with **a `Match` and a `MatchCoordinate` per matched cell** —Python
objects, with their `__hash__` and their `__eq__` per lookup— and in DN 1 that is **6.4 s in 39
calls**. Of that whole dictionary only two things are used: knowing **which coordinates
match** —and that is passed to the C as packed integers— and resolving the matching of
**the few cells the trace chooses**, which comes from parallel lists and an index of
integers. Nobody read the rest of the dictionary.

It is switched on with the environment variable `FOUREDITIONS_ALINEADOR=c` —to measure, and for the
identity test—; switched off, this changes nothing of what happens today.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.cython_aligner')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import os

#: The variable that switches on the C aligner. Without it, Python.
SWITCH = 'FOUREDITIONS_ALINEADOR'

_module = None
_placed = False
_originals = {}


def available() -> bool:
    """Is the fast aligner compiled for this interpreter?"""
    global _module
    if _module is None:
        try:
            from foureditions.accelerators import collatex_fast
            _module = collatex_fast
        except ImportError:
            _module = False
    return _module is not False


def on() -> bool:
    """Has the C aligner been asked for?"""
    return os.environ.get(SWITCH, '').lower() in ('c', 'cython', '1', 'sí', 'si')


def enable() -> bool:
    """Replaces the two methods. Returns whether it was switched on.

    It replaces **the whole computation**: the Needleman-Wunsch table and the trace that says
    which cells are matches. In the original, `self.cells` keeps `Score` objects
    with their `parent` and the trace walks them; here the table is of integers and the trace comes
    out in C, so the two halves go together: leaving only one would mix two tables.
    """
    global _placed
    if _placed or not available():
        return _placed
    from collatex import edit_graph_aligner as ega
    fast = _module
    _originals['fill'] = ega.EditGraphAligner.fill_needleman_wunsch_table
    _originals['align'] = ega.EditGraphAligner.align_matching_tokens
    _originals['cube'] = ega.MatchCube.__init__
    _originals['get'] = ega.MatchCube.get_match

    def cube_init(self, token_index, witness, vertex_array, ranking, filtro):
        """The match cube, without objects per cell.

        It keeps three parallel lists —the packed key, the vertex and the word— and
        **an index of integers** to resolve the trace. It is the same walk as the
        original, without building two objects per cell.
        """
        if filtro is not None:
            # **With a property filter, to the original.** We do not use it —`collate(col,
            # output='json')` does not pass it— and a lazy version that ignored it
            # would discard matches silently, which is the worst kind of error:
            # the result would come out, only worse.
            _originals['cube'](self, token_index, witness, vertex_array, ranking,
                                filtro)
            return
        self.token_index = token_index
        self.witness = witness
        self.ranking = ranking
        self.keys, self.vertices, self.words = [], [], []
        self.indice = {}
        inicio = token_index.start_token_position_for_witness(witness)
        por_bloque = {}     # `start` does not change: the earlier ones of a block, only once
        for instance in token_index.block_instances_for_witness(witness):
            block = instance.block
            anteriores = por_bloque.get(id(block))
            if anteriores is None:
                anteriores = por_bloque[id(block)] = [
                    i for i in block.get_all_instances() if i.start_token < inicio]
            for graph_instance in anteriores:
                g0 = graph_instance.start_token
                for i in range(block.length):
                    v = vertex_array[g0 + i]
                    if v is None:
                        raise Exception('vértice nulo en el cubo de emparejamientos')
                    rank = ranking.apply(v) - 1
                    row = instance.start_token + i - inicio
                    if rank < 0:
                        continue                    # the DP never asks for x = 0
                    key = (row << 20) | rank
                    if key not in self.indice:
                        self.indice[key] = len(self.keys)
                        self.keys.append(key)
                        self.vertices.append(v)
                        self.words.append(token_index.token_array[inicio + row])
        self.matches = {}                            # nobody on the fast road reads it

    def cube_init_c(self, token_index, witness, vertex_array, ranking, filtro):
        """`cube_init` with the walk in C (`collatex_fast.Cube`): **the same
        matches, in the same order and with the same vertex**, kept in
        C arrays. What stays in Python is preparing what the C walks: the rank of
        each graph position (once per position, not once per turn) and, per block,
        the positions of its earlier instances."""
        if filtro is not None:
            _originals['cube'](self, token_index, witness, vertex_array, ranking,
                                filtro)
            return
        from array import array
        self.token_index = token_index
        self.witness = witness
        self.ranking = ranking
        self._vertex_array = vertex_array
        inicio = self._start = token_index.start_token_position_for_witness(witness)
        por_vertice = ranking.byVertex
        ranges = array('i', bytes(4 * inicio))
        for p in range(inicio):
            v = vertex_array[p]
            if v is None:
                ranges[p] = fast.NULL_VERTEX
            else:
                r = por_vertice.get(v)
                ranges[p] = fast.MISSING if r is None else r - 1
        por_bloque, instances, rows = {}, [], 0
        suffixes = token_index.suffix_array
        for instance in token_index.block_instances_for_witness(witness):
            block = instance.block
            anteriores = por_bloque.get(id(block))
            if anteriores is None:
                # the positions come straight from the suffix array, without creating
                # an `Instance` for each one as `get_all_instances` does (which was
                # ~10 % of the whole collation, 2026-11-01): same positions, same order
                anteriores = por_bloque[id(block)] = array('i', [
                    p for p in suffixes[block.start:block.end + 1] if p < inicio])
                if anteriores and max(anteriores) + block.length > inicio:
                    raise ValueError('una instancia anterior pasa del testigo')
            instances.append((instance.start_token, block.length, anteriores))
            rows = max(rows, instance.start_token + block.length - inicio)
        columns = max((r for r in ranges if r >= 0), default=-1) + 1
        self._cubo = fast.Cube(instances, ranges, inicio, rows, columns)
        self.matches = {}

    def cube_get_c(self, y, x):
        """`cube_get` over the `Cube`: the vertex and the word, resolved when asked for."""
        i = self._cubo.search(y, x)
        if i < 0:
            raise KeyError(f'sin emparejamiento en ({y}, {x})')
        m = self.__class__._Ligero()
        m.vertex = self._vertex_array[self._cubo.position(i)]
        m.token = self.token_index.token_array[
            self._start + (self._cubo.key(i) >> 20)]
        return m

    def cube_get(self, y, x):
        """The match of a coordinate, resolved when asked.

        It returns something with `.vertex` and `.token` so that the original's code —and
        ours— uses it the same, but **built only when asked for**: they are the cells
        of the trace, hundreds, not the hundreds of thousands of the whole cube.
        """
        kind = self.__class__
        i = self.indice.get((y << 20) | x)
        if i is None:
            raise KeyError(f'sin emparejamiento en ({y}, {x})')
        m = kind._Ligero()
        m.vertex, m.token = self.vertices[i], self.words[i]
        return m

    #: **The cube in C if the `.so` has it** (2026-11-01); with an earlier `.so`, the
    #: Python one above, which gives the same and is the reference of the identity test.
    en_c = hasattr(fast, 'Cube')
    ega.MatchCube.__init__ = cube_init_c if en_c else cube_init
    ega.MatchCube.get_match = cube_get_c if en_c else cube_get
    _originals['cube_python'] = cube_init
    ega.MatchCube._Ligero = type('Ligero', (), {})

    def fill(self, variant_graph_ranks, tokens_as_index_list, match_cube):
        # What the second half needs is kept, and nothing else: the table of objects
        # is not built, which is exactly what is being saved. And the keys go
        # packed into integers, which is what the C eats.
        self._rapido = (len(variant_graph_ranks), len(tokens_as_index_list),
                        getattr(match_cube, 'keys', None), match_cube)

    def align(self, cube):
        width, alto, keys, cubo = self._rapido
        excluded, seen = {}, set()
        c = getattr(cubo, '_cubo', None)
        if c is not None:
            # the cube in C: the trace reads its keys without passing them to Python
            va, ta, start = cubo._vertex_array, cubo.token_index.token_array, cubo._start
            for y, x in fast.cube_matches(width, alto, c):
                i = c.search(y - 1, x - 1)
                if i < 0:
                    continue
                v = va[c.position(i)]
                if v not in seen:
                    excluded[ta[start + (c.key(i) >> 20)]] = v
                    seen.add(v)
            return excluded
        vertices, words = cubo.vertices, cubo.words
        index = cubo.indice
        for y, x in fast.alignment_matches(width, alto, keys):
            i = index.get(((y - 1) << 20) | (x - 1))
            if i is None:
                continue
            v = vertices[i]
            if v not in seen:
                excluded[words[i]] = v
                seen.add(v)
        return excluded

    ega.EditGraphAligner.fill_needleman_wunsch_table = fill
    ega.EditGraphAligner.align_matching_tokens = align
    _placed = True
    return True


def disable() -> None:
    """Goes back to the original's methods."""
    global _placed
    if not _placed:
        return
    from collatex import edit_graph_aligner as ega
    ega.EditGraphAligner.fill_needleman_wunsch_table = _originals['fill']
    ega.EditGraphAligner.align_matching_tokens = _originals['align']
    ega.MatchCube.__init__ = _originals['cube']
    ega.MatchCube.get_match = _originals['get']
    _placed = False


def enable_if_applicable() -> bool:
    """What the app calls: switches on only if the `.so` is there and the switch asks for it."""
    if available() and on():
        return enable()
    return False


# ---------------------------------------------------------------- the whole collation in C

_TOKENIZE = None


def table(witnesses: list) -> dict:
    """`collate(col, output='json')` (decoded), computed by `collatex_fast.collate_table`.

    `witnesses`: `[(sigil, content_or_tokens), ...]` in collation order — a `str` is a plain
    witness (`add_plain_witness`: CollateX's own tokenizer, `\\w+\\s*|\\W+`, with
    `n` = the token without trailing space), a list is a witness of token dicts
    (`add_witness({'id':…, 'tokens':…})`). Returns `{'table': rows, 'witnesses': sigils}`
    with the same cells as the original's JSON: per witness and column, `None` or the list of
    its token dicts, each carrying `_sigil` and `_token_array_position` as the original's
    `TokenIndex` writes them.

    Raises `LookupError` when the C module is not compiled (the caller then uses CollateX).
    """
    global _TOKENIZE
    if not available() or not hasattr(_module, 'collate_table'):
        raise LookupError('collatex_fast.collate_table no está compilado')
    import re
    from array import array
    if _TOKENIZE is None:
        _TOKENIZE = (re.compile(r'\w+\s*|\W+'), re.compile(r'\s+$'))
    findall, trailing = _TOKENIZE[0].findall, _TOKENIZE[1].sub
    sigils, tokens, strings = [], [], []
    for sigil, content in witnesses:
        if isinstance(content, str):
            toks = [{'t': t, 'n': trailing('', t)} for t in findall(content)]
        else:
            toks = [dict(tk) for tk in content]
        if not toks:
            # an empty witness: whatever CollateX does with it, it does it itself
            raise LookupError('testigo sin palabras')
        sigils.append(sigil)
        tokens.append(toks)
        strings.append([tk['n'] if 'n' in tk else tk['t'] for tk in toks])
    every = []
    starts, lengths = array('i'), array('i')
    position = 0
    for idx, (sigil, toks, strs) in enumerate(zip(sigils, tokens, strings)):
        starts.append(len(every))
        lengths.append(len(strs))
        for tk in toks:
            tk['_sigil'] = sigil
            tk['_token_array_position'] = position
            position += 1
        every.extend(strs)
        every.append('$' + str(idx))
        position += 1
    every.pop()
    vocabulary = {t: i for i, t in enumerate(sorted(set(every)), 1)}
    s = array('i', [vocabulary[t] for t in every])
    rows = _module.collate_table(s, len(vocabulary), starts, lengths)
    out = []
    for toks, cells in zip(tokens, rows):
        out.append([None if c is None else [toks[j] for j in c] for c in cells])
    return {'table': out, 'witnesses': sigils}
