"""Integrity-pinned source rows for the wider-direct candidate provider."""

from dataclasses import dataclass
from hashlib import sha256
import json
from types import MappingProxyType
from typing import Mapping


CHANNELS = frozenset(('vector', 'entity', 'triplet'))


def _identifier(value):
    return isinstance(value, str) and bool(value.strip())


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('Duplicate key in W source index')
    return obj


@dataclass(frozen=True, slots=True)
class WIndexBinding:
    """Expected values supplied by the trusted request configuration, not W."""

    sha256: str
    index_version: str
    channel_versions: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class WSourceRow:
    source: str
    channel: str
    passage: str
    document: str
    start: int
    end: int


@dataclass(frozen=True, slots=True, init=False)
class WSourceIndex:
    digest: str
    corpus_version: str
    index_version: str
    channel_versions: tuple[tuple[str, str], ...]
    rows: Mapping[str, WSourceRow]

    def __init__(self, contents: bytes, *, trusted_sha256: str):
        if not isinstance(contents, bytes):
            raise ValueError('W source index input must be immutable bytes')
        digest = sha256(contents).hexdigest()
        if digest != trusted_sha256:
            raise ValueError('W source index SHA-256 mismatch')
        data = json.loads(contents, object_pairs_hook=_unique_object)
        if (not isinstance(data, dict) or set(data) != {'corpus_version', 'index_version', 'channel_versions', 'rows'}
                or not all(_identifier(data[key]) for key in ('corpus_version', 'index_version'))
                or not isinstance(data['channel_versions'], dict) or not data['channel_versions']
                or not data['channel_versions'].keys() <= CHANNELS or not all(map(_identifier, data['channel_versions'].values()))
                or not isinstance(data['rows'], list)):
            raise ValueError('Invalid W source index schema')
        rows = {}
        for entry in data['rows']:
            if not isinstance(entry, dict) or set(entry) != {'source', 'channel', 'passage', 'document', 'start', 'end'}:
                raise ValueError('Invalid W source row schema')
            row = WSourceRow(**entry)
            if (not all(map(_identifier, (row.source, row.channel, row.passage, row.document)))
                    or row.channel not in data['channel_versions'] or row.source in rows
                    or type(row.start) is not int or type(row.end) is not int or not 0 <= row.start < row.end):
                raise ValueError('Invalid or duplicate W source row')
            rows[row.source] = row
        object.__setattr__(self, 'digest', digest)
        object.__setattr__(self, 'corpus_version', data['corpus_version'])
        object.__setattr__(self, 'index_version', data['index_version'])
        object.__setattr__(self, 'channel_versions', tuple(sorted(data['channel_versions'].items())))
        object.__setattr__(self, 'rows', MappingProxyType(rows))

    def matches(self, binding: WIndexBinding, corpus_version: str) -> bool:
        return (self.digest, self.corpus_version, self.index_version, self.channel_versions) == (
            binding.sha256, corpus_version, binding.index_version, tuple(sorted(binding.channel_versions)))
