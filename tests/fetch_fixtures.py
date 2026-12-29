"""Fetch only the exact pinned upstream public fixtures and Intel MIT notice."""
import pathlib
import urllib.request
from upstream_fixtures import EXPECTED, MAX_BYTES, ORIGIN, REV, verify_bytes, verify_file

p = pathlib.Path("fixtures")
p.mkdir(exist_ok=True)
for name, (source, expected_hash) in EXPECTED.items():
    target = p / name
    if target.exists():
        verify_file(p, name)
    else:
        url = f"{ORIGIN}{REV}/{source}"
        with urllib.request.urlopen(url, timeout=20) as stream:
            if stream.geturl() != url:
                raise ValueError(f"unexpected source redirect: {name}")
            data = stream.read(MAX_BYTES + 1)
        verify_bytes(name, data)
        with target.open("xb") as stream:
            stream.write(data)
    print(name, expected_hash)
