"""Compare allowlisted reported capabilities with a versioned manufacturer reference."""
import json
from pathlib import Path

CATALOG = json.loads((Path(__file__).resolve().parents[2] / 'contracts/reference-specs.json').read_text(encoding='utf-8'))
IDENTITY = ('manufacturer', 'model', 'device')


def consistency(device, features):
    version = CATALOG['version']
    reference = next((item for item in CATALOG['devices']
                      if all(device.get(key, '').strip().casefold() == item[key].casefold()
                             for key in IDENTITY)), None)
    if reference is None:
        return {'catalog_version': version, 'status': 'NO_MATCHING_REFERENCE'}
    expected = reference['capabilities']
    discrepancies = [field for field in expected if features.get(field) is False]
    missing = [field for field in expected if field not in features]
    status = 'POSSIBLE_INCONSISTENCY' if discrepancies else 'INSUFFICIENT_DATA' if missing else 'REPORTED_MATCH'
    return {'catalog_version': version, 'reference_id': reference['id'], 'source': reference['source'],
            'status': status, 'differences': discrepancies, 'unreported': missing}
