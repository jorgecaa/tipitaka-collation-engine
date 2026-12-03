"""Validated, durable writes; historical formats are read without inventing provenance."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

SCHEMA_VERSION = 1


def validate_document(document):
    if not isinstance(document, dict):
        return  # Some non-editorial outputs are arrays, retained for compatibility.
    version = document.get('schema_version', 0)
    if version not in (0, SCHEMA_VERSION):
        raise ValueError(f'Unsupported editorial schema version: {version}')
    for field in ('decisiones', 'respuestas', 'hojas', 'formas'):
        if field in document and not isinstance(document[field], dict):
            raise ValueError(f'{field} must be an object')
    if 'correcciones' in document and not isinstance(document['correcciones'], list):
        raise ValueError('correcciones must be an array')


def atomic_write(path, document):
    validate_document(document)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent,
                                         prefix='.' + path.name + '.', suffix='.tmp',
                                         delete=False) as stream:
            temporary = stream.name
            json.dump(document, stream, ensure_ascii=False, indent=1)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
        descriptor = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass


def write_document(path, document, *, backup, lock, writer=atomic_write):
    validate_document(document)
    with lock:
        previous = backup.lee(path)
        if backup.keys(path, document) or backup.keys(path, previous):
            backup.protege(path, previous, document, origin=f'revisa_pts pid {os.getpid()}')
        writer(path, document)
