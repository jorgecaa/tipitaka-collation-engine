"""Provenance for new review records; never retroactively attribute old records."""
import os
from pathlib import Path
import tomllib


def configured_actor():
    actor = os.environ.get("FOUREDITIONS_ACTOR")
    if actor:
        return actor
    config = os.environ.get("FOUREDITIONS_CONFIG")
    if config:
        return tomllib.loads(Path(config).expanduser().read_text()).get("resources", {}).get("actor", "unknown")
    return "unknown"


def provenance(method, *, actor=None, evidence=None, source=None):
    return {'schema_version': 1,
            'actor': actor if actor is not None else configured_actor(),
            'method': method, 'evidence': evidence or {}, 'source': source}
