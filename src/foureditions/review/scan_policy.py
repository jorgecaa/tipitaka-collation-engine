"""Only compatible, available facsimiles can support editorial review."""
from pathlib import Path

PTS = {'DN': ['DN I', 'DN II', 'DN III'], 'MN': ['MN I', 'MN II', 'MN III'],
       'SN': ['SN I', 'SN II', 'SN III', 'SN IV', 'SN V'],
       'AN': ['AN I', 'AN II', 'AN III', 'AN IV', 'AN V'],
       'Vin': ['Vin I', 'Vin II', 'Vin III', 'Vin IV', 'Vin V'],
       'Thag': ['Th & Th'], 'Thig': ['Th & Th'], 'Tha-ap': ['Ap'], 'Thī-ap': ['Ap'],
       'Snp': ['Sn'], 'Iti': ['It'], 'Ps': ['Patis I', 'Patis II'],
       'Ja': [f'Ja {v}' for v in ('I', 'II', 'III', 'IV', 'V', 'VI')],
       'Yam': ['Yam I', 'Yam II'], 'Paṭṭh': ['Dukap', 'Tikap I', 'Tikap II', 'Tikap III']}
BJT = {'DN': 'dn-', 'MN': 'mn-', 'SN': 'sn-', 'AN': 'an-', 'Vin': 'vp-',
       'Khp': 'kn-khp', 'Dhp': 'kn-dhp', 'Ud': 'kn-ud', 'Iti': 'kn-iti', 'Snp': 'kn-snp',
       'Vv': 'kn-vv', 'Pv': 'kn-pv', 'Thag': 'kn-thag', 'Thig': 'kn-thig',
       'Tha-ap': 'kn-ap', 'Thī-ap': 'kn-ap', 'Bv': 'kn-bv', 'Cp': 'kn-cp',
       'Ja': 'kn-jat', 'Nidd I': 'kn-mn', 'Nidd II': 'kn-nc', 'Ps': 'kn-ps',
       'Nett': 'kn-nett', 'Peṭ': 'kn-petk', 'Dhs': 'ap-dhs', 'Vibh': 'ap-vbh',
       'Dhātuk': 'ap-dhk', 'Pp': 'ap-pug', 'Kv': 'ap-kvu', 'Yam': 'ap-yam', 'Paṭṭh': 'ap-pat'}


def pts_page(volume, page):
    from foureditions.rendering import ocr_pts
    pair = ocr_pts.donde(volume, int(page))
    return bool(pair and Path(pair[0]).is_file())


def facsimile(key):
    from foureditions.rendering import facsimile as facs
    state = facs.state(key)
    return state.get('estado') in ('local', 'url')


def book(edition, canonical):
    from foureditions.rendering import facsimile as facs, ocr_pts
    if edition == 'Ee':
        from foureditions.alignment.collate import PTS_BANNED
        if canonical in PTS_BANNED:      # Jorge, 2026-11-16: its PTS never enters the collation
            return {'estado': 'sin_scan', 'volumenes': [], 'faltantes': list(PTS.get(canonical, [canonical])),
                    'motivo': f'{canonical}: la PTS está baneada del cotejo (exceso de abreviaturas)'}
        volumes = PTS.get(canonical, [canonical])
        present, missing, reasons = [], [], []
        for volume in volumes:
            paths = ([ocr_pts.VOLUMES[volume][0]] if volume in ocr_pts.VOLUMES else
                     [r[0] for r in ocr_pts.PARTS.get(volume, ())])
            files = [Path(ocr_pts.SCANS) / p for p in paths]
            if volume not in ocr_pts.WITHDRAWN and files and all(p.is_file() for p in files):
                present.append(volume)
                if ocr_pts.MISSING.get(volume):
                    reasons.append(f'{volume}: páginas sin escaneo {", ".join(map(str, ocr_pts.MISSING[volume]))}')
            else:
                missing.append(volume)
                rule = facs.load_manifest().get('pts', {}).get(canonical, {})
                reasons.append(ocr_pts.WITHDRAWN.get(volume) or rule.get('motivo') or f'{volume}: sin escaneo compatible disponible')
        status = 'sin_scan' if not present else 'parcial' if missing or reasons else 'disponible'
        result = {'estado': status, 'motivo': '; '.join(reasons), 'volumenes': present, 'faltantes': missing}
        if canonical == 'Yam' and present:
            from foureditions.web.scan_viewer import link
            result['url'] = link(present[0])
            result['editor'] = 'C. A. F. Rhys Davids, PTS, tomos I y II'
        if canonical in ('Vibh', 'Pp', 'Dhātuk', 'Kv') and present:
            from foureditions.web.scan_viewer import link, BOOKS
            result['url'] = link(canonical)
            result['editor'] = BOOKS[canonical][1]
        if canonical == 'Peṭ' and present:
            from foureditions.web.scan_viewer import link
            result['url'] = link(canonical)
            result['editor'] = 'Arabinda Barua (PTS, 1949)'
        if canonical == 'Nett' and present:
            from foureditions.web.scan_viewer import link
            result['url'] = link(canonical)
            result['editor'] = 'E. Hardy (PTS, 1902)'
        if canonical in ('Nett', 'Peṭ') and present:
            from foureditions.web.scan_viewer import link
            result['review_url'] = link(canonical).replace('/escaneos/pts', '/ee-transcripcion')
        return result
    prefix = BJT.get(canonical)
    manifest = facs.load_manifest()
    root = facs.roots().get('bjt', '')
    rules = [r for name, r in manifest.get('bjt', {}).items() if prefix and name.startswith(prefix)]
    available = set()
    for rule in rules:
        directory = Path(root) / str(rule.get('bookId', ''))
        if root and directory.is_dir() and next(directory.glob(rule.get('prefijo', '') + '*.jpg'), None):
            available.add(rule['bookId'])
    return {'estado': 'disponible' if available else 'sin_scan',
            'motivo': '' if available else 'Sin escaneo compatible del BJT disponible',
            'volumenes': sorted(available), 'faltantes': []}


def record(edition, unit, decision):
    """Resolve the page when saved, otherwise require a compatible book source."""
    from foureditions.web.review_home import unit_book
    proof = (decision.get('provenance') or {}).get('evidence') or {}
    saved = decision.get('caso_guardado') or {}
    key = proof.get('scan') or saved.get('facs')
    if key:
        return facsimile(key)
    canonical = unit_book(unit)
    if edition == 'Ee':
        import re
        match = re.fullmatch(r'(\d+)\.(\d+)', str(decision.get('Ee', '')))
        volumes = PTS.get(canonical, [canonical])
        if match:
            volume, page = map(int, match.groups())
            if len(volumes) == 1:
                return pts_page(volumes[0], page)
            if 1 <= volume <= len(volumes):
                return pts_page(volumes[volume - 1], page)
    return book(edition, canonical)['estado'] != 'sin_scan'
