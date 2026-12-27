"""
Check what `uv_metadata` reads from real archives on PyPI. Tests can't do that, they run without the network.

Reads the source archive and the wheel of the latest release of each package, without building or installing
anything. Both should have the name of the package, and the same entry points.

    .venv/bin/python scripts/check_pypi.py              # Most downloaded packages, and the tricky ones below
    .venv/bin/python scripts/check_pypi.py -n0 httpx    # Only given packages, and the tricky ones
"""

import argparse
import json
import socket
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen

import uv_metadata

TOP_PACKAGES_URL = "https://hugovk.github.io/top-pypi-packages/top-pypi-packages.min.json"
MAX_SOURCE_ARCHIVE_SIZE = 30_000_000

# Their archives have the metadata of other packages: vendored, or as test fixtures
TRICKY = (
    "bleach",
    "distlib",
    "entrypoints",
    "flit",
    "flit-core",
    "pex",
    "pkginfo",
    "poetry",
    "poetry-plugin-export",
    "py",
    "pyinstaller",
    "pyproject-hooks",
    "scancode-toolkit",
    "setuptools",
)

OK = "OK"
NOT_COMPARED = "Read, but only one of source archive (up to 30 MB) and wheel is available"
NOT_FOUND = "Entry points not found in the source archive, see docs/archives.md"
PROBLEMS = ("Can't be read", "Wrong name", "Entry points differ")
CANT_READ, WRONG_NAME, DIFFERENT = PROBLEMS


def get_json(url: str) -> dict:
    with urlopen(url) as response:
        return json.load(response)


def read_archives(package: str, attempts: int = 3) -> list[dict]:
    """Metadata from the wheel, then from the source archive, of the latest release: those that it has"""
    try:
        files = get_json(f"https://pypi.org/pypi/{package}/json")["urls"]
        wheels = [f["url"] for f in files if f["packagetype"] == "bdist_wheel"]
        sources = [f["url"] for f in files if f["packagetype"] == "sdist" and f["size"] <= MAX_SOURCE_ARCHIVE_SIZE]
        found = [uv_metadata.get_metadata_from_wheel_url(url) for url in wheels[:1]]
        return found + [uv_metadata._download_and_extract(url) for url in sources[:1]]

    except OSError:  # With this many connections, some time out
        if attempts <= 1:
            raise

        return read_archives(package, attempts - 1)


def check(package: str) -> tuple[str, str]:
    """Outcome for `package`, and a description of it"""
    try:
        found = read_archives(package)

    except (Exception, SystemExit) as e:  # noqa: BLE001, report any crash and go on; uv_metadata.abort() exits
        return CANT_READ, f"{package}: {type(e).__name__} {e}"

    for metadata in found:
        if uv_metadata._normalized_name(metadata["name"]) != uv_metadata._normalized_name(package):
            return WRONG_NAME, f"{package}: {metadata['name']}"

    if len(found) < 2:
        return NOT_COMPARED, package

    from_wheel, from_source = (metadata.get("entry_points") for metadata in found)
    if from_wheel == from_source:
        return OK, package

    if not from_source:
        return NOT_FOUND, package

    return DIFFERENT, f"{package}: {from_source} in source archive, {from_wheel} in wheel"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-n", "--top", type=int, default=500, help="How many of the most downloaded packages to check (default: 500)")
    parser.add_argument("packages", nargs="*", help="Other packages to check")
    args = parser.parse_args()
    socket.setdefaulttimeout(10)
    top = [row["project"] for row in get_json(TOP_PACKAGES_URL)["rows"][: args.top]] if args.top else []
    outcomes = defaultdict(list)
    with ThreadPoolExecutor(8) as pool:
        for outcome, description in pool.map(check, dict.fromkeys([*args.packages, *TRICKY, *top])):
            outcomes[outcome].append(description)

    print(f"{OK}: {len(outcomes[OK])} packages")
    for outcome in (NOT_COMPARED, NOT_FOUND, *PROBLEMS):
        if outcomes[outcome]:
            print(f"\n{outcome}: {len(outcomes[outcome])}")
            print("\n".join(f"  {description}" for description in outcomes[outcome]))

    sys.exit(any(outcomes[problem] for problem in PROBLEMS))


if __name__ == "__main__":
    main()
