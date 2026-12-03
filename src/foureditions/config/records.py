"""Keep established record keys independent of internal dataclass field names."""
from __future__ import annotations

from dataclasses import asdict, fields, is_dataclass


def _restore_keys(source, copied):
    if is_dataclass(source) and not isinstance(source, type):
        names = getattr(type(source), '_record_fields', {})
        return {names.get(field.name, field.name):
                _restore_keys(getattr(source, field.name), copied[field.name])
                for field in fields(source)}
    if isinstance(source, list):
        for index, value in enumerate(source):
            copied[index] = _restore_keys(value, copied[index])
    elif isinstance(source, tuple):
        values = [_restore_keys(value, item) for value, item in zip(source, copied)]
        return type(copied)(*values) if hasattr(source, '_fields') else type(copied)(values)
    elif isinstance(source, dict):
        for (_, value), (key, item) in zip(source.items(), list(copied.items())):
            copied[key] = _restore_keys(value, item)
    return copied


def record_values(value):
    """Apply ``asdict`` while retaining each class's declared on-disk keys.

    ``_record_fields`` maps internal field names to existing serialized names.
    Unmapped fields and ordinary dictionary keys keep their original spelling.
    The standard dataclass copier still determines container and copy behavior.
    """
    return _restore_keys(value, asdict(value))


def constructor_values(cls, values):
    """Translate declared record keys for a constructor without losing fields."""
    values = {**values}
    names = getattr(cls, '_record_fields', {})
    reverse = {external: internal for internal, external in names.items()}
    if len(reverse) != len(names):
        raise ValueError(f'{cls.__name__}: duplicate serialized field names')
    for key in values:
        if key in names and key not in reverse:
            raise TypeError(f'{cls.__name__} got an unexpected record field {key!r}')
    return {reverse.get(key, key): value for key, value in values.items()}
