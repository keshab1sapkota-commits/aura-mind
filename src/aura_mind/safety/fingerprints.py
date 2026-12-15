from hashlib import sha256


def fingerprint(data: bytes):
    return sha256(data).hexdigest()
