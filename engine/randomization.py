import hashlib
import json
import random

def rng(seed, *parts):
    """Stable sub-seeds: independent of Python hash randomization and click order."""
    digest = hashlib.sha256(json.dumps([seed, *parts], ensure_ascii=False).encode()).digest()
    return random.Random(int.from_bytes(digest, 'big'))
