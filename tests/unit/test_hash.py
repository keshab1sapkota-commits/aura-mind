from aura_mind.safety.fingerprints import fingerprint


def test_hash_raw_bytes():
    assert fingerprint(b"a") != fingerprint(b"a ")
