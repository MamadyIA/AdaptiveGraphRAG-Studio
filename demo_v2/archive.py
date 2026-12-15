"""Read the redacted, byte-identical scientific exports bundled with Studio."""

import csv
from functools import lru_cache
from hashlib import sha256
import io
import json
from pathlib import Path


DATA = Path(__file__).resolve().parent / 'archive'
ARCHIVE_SHA256 = '3f548c4eaa52f82e9b08adc743170d8e2c5938481405ffec8810e314e45aacf9'
ARMS = ('V', 'E', 'P', 'W', 'G', 'G-noHub')
PINS = {
    'QUESTION_LEVEL_RESULTS.tsv': '1d64b5dcbdbfa335baa809de6eb72af7e8b55e79bedbd571a7dd73e160e12c44',
    'EXECUTION_DIAGNOSTICS.json': '620d750a7594256fa3d4f768959bddbb003d4414998b21943120dea3bbcf49ce',
    'SUMMARY.json': 'c14e60e7ab0e04858ab899609d0b343f65ceb82dc57c81e83268be4b783cd013',
    'TOPOLOGY.json': '954dbfd7528adcfcb61d329cd3596925570eb05803d2ba61b8df180b88916f26',
    'FROZEN_PARAMETERS.json': '550293ded49daca388273a710aac134aeed8da9c296497da0559bf12878bd202',
}
COUNTS = frozenset('ranked fitted_count reference_units tokens examined visited candidates changes scorer_calls'.split())
METRICS = frozenset('lexical_at_10 lexical_rendered recall_at_10 mrr dcg_at_5 ms'.split())
STRUCTURES = frozenset('seed_degrees path_lengths path_kinds rank_aliases fitted_aliases'.split())


def read_verified(name):
    raw = (DATA / name).read_bytes()
    if sha256(raw).hexdigest() != PINS[name]:
        raise ValueError(f'Divergence du fichier d’archive {name}')
    return raw.decode('utf-8')


def parse(value, field):
    if value == 'null':
        return None
    if field in COUNTS:
        return int(value)
    if field in METRICS:
        return float(value)
    if field in STRUCTURES:
        return json.loads(value)
    if field == 'eligible':
        if value not in ('True', 'False'):
            raise ValueError('Invalid exploration flag')
        return value == 'True'
    return value


@lru_cache(maxsize=1)
def archived_study():
    frozen = json.loads(read_verified('FROZEN_PARAMETERS.json'))
    rows = [{k: parse(v, k) for k, v in entry.items()} for entry in csv.DictReader(
        io.StringIO(read_verified('QUESTION_LEVEL_RESULTS.tsv')), delimiter='\t')]
    diagnostics = json.loads(read_verified('EXECUTION_DIAGNOSTICS.json'))
    lookup = {(entry['alias'], entry['arm']): entry for entry in diagnostics}
    pairs = {(row['alias'], row['arm']) for row in rows}
    expected = {(alias, arm) for alias in frozen['evaluation'] for arm in ARMS}
    if len(rows) != 276 or len(diagnostics) != 276 or pairs != expected or lookup.keys() != expected:
        raise ValueError('Unexpected V2 archive cohort')
    for row in rows:
        info = lookup[row['alias'], row['arm']]
        for field in ('reason', 'decision_reason', 'admission_reasons', 'limits', 'phase_ms', 'iterations', 'stationary_tv'):
            if field in info:
                row[field] = info[field]
    return dict(origin='archive', sha256=ARCHIVE_SHA256, parameters=frozen,
                rows=rows, summary=json.loads(read_verified('SUMMARY.json')),
                topology=json.loads(read_verified('TOPOLOGY.json')))
