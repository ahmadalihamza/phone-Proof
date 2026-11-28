from app.reference_specs import consistency


def test_reference_matches_exact_identity_and_preserves_missing_observations():
    device = {'manufacturer': 'Google', 'model': 'Pixel 8', 'device': 'shiba'}
    features = {'gps': True, 'nfc': True, 'bluetooth': True, 'wifi': True}
    assert consistency(device, features)['status'] == 'REPORTED_MATCH'
    assert consistency(device | {'device': 'unknown'}, features)['status'] == 'NO_MATCHING_REFERENCE'
    assert consistency(device, {'nfc': True})['status'] == 'INSUFFICIENT_DATA'
    mismatch = consistency(device, features | {'nfc': False})
    assert mismatch['status'] == 'POSSIBLE_INCONSISTENCY'
    assert mismatch['differences'] == ['nfc']
    assert mismatch['catalog_version'] == 1
