"""Packaged templates and assets, with byte-preserving inline assembly."""
from importlib.resources import files
import re


def template(name: str) -> str:
    root = files('foureditions.web')
    text = root.joinpath('templates', name).read_text(encoding='utf-8')
    return re.sub(r'<!-- asset:([a-zA-Z0-9_.-]+) -->',
                  lambda m: root.joinpath('static', m[1]).read_text(encoding='utf-8'), text)
