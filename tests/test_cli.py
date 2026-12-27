import json
import re
import subprocess
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

import pytest
import runez

from uv_metadata import canonical_git_url, run_uv, wheel_url

SAMPLES = Path(__file__).parent / "samples"


def test_bogus(cli):
    cli.run("a--bogus-package-that-does-not-exist--z")
    assert cli.failed
    assert cli.logged.stderr.contents().strip() == "Package 'a--bogus-package-that-does-not-exist--z' does not exist"


def test_dist_info(cli):
    # Verify that getting metadata on non-existing file fails properly
    cli.run("./sample-1.0-py3-none-any.whl")
    assert cli.failed
    assert "does not exist" in cli.logged

    runez.ensure_folder("sample/sample-1.0.dist-info", logger=None)
    cli.run("sample/sample-1.0.dist-info")
    assert cli.failed
    assert cli.logged.stderr.contents().strip() == "No metadata files in sample-1.0.dist-info"

    # An empty metadata file should produce the same concise error
    runez.touch("sample/sample-1.0.dist-info/METADATA", logger=None)
    cli.run("sample/sample-1.0.dist-info")
    assert cli.failed
    assert cli.logged.stderr.contents().strip() == "No metadata files in sample-1.0.dist-info"

    # Build a minimal .whl and then run against the extracted dist-info
    meta = "Metadata-Version: 2.1\nName: sample\nVersion: 1.0\nSummary: A test package\n"
    runez.write("sample/sample-1.0.dist-info/METADATA", meta, logger=None)
    runez.compress("sample/sample-1.0.dist-info", "sample-1.0-py3-none-any.whl", ext="zip", logger=None)

    # Test against an extracted .dist-info folder
    cli.run("sample/sample-1.0.dist-info")
    assert cli.succeeded
    payload = json.loads(cli.logged.stdout.contents())
    assert payload["name"] == "sample"
    assert payload["version"] == "1.0"
    assert payload["summary"] == "A test package"

    # Test against the .whl file
    cli.run("sample-1.0-py3-none-any.whl")
    assert cli.succeeded
    payload = json.loads(cli.logged.stdout.contents())
    assert payload["name"] == "sample"
    assert payload["version"] == "1.0"
    assert payload["summary"] == "A test package"


def test_archive_url(cli, local_index):
    # Source archives are not git repos
    url = "https://github.com/zsimic/uv-metadata/archive/refs/heads/main"
    assert canonical_git_url(f"{url}.tar.gz") == f"{url}.tar.gz"
    assert canonical_git_url(f"{url}.zip#sha256=abc") == f"{url}.zip#sha256=abc"

    cli.run(f"{local_index}/files/flit_core-4.2.0.tar.gz")
    assert cli.succeeded
    payload = json.loads(cli.logged.stdout.contents())
    assert payload["name"] == "flit_core"
    assert payload["version"] == "4.2.0"


def test_git_url(cli, monkeypatch):
    assert canonical_git_url("git@github.com:zsimic/uv-metadata.git") == "git+ssh://git@github.com/zsimic/uv-metadata.git"

    # Have git take the GitHub URL below from a local repo
    repo = Path("demo").absolute()
    runez.copy(SAMPLES / "demo", repo, logger=None)
    git_config = f'[user]\nname = test\nemail = test@example.com\n[url "{repo.as_uri()}"]\ninsteadOf = https://github.com/zsimic/demo\n'
    runez.write("gitconfig", git_config, logger=None)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(Path("gitconfig").absolute()))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for args in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-q", "-m", "Initial commit"]):
        subprocess.run(["git", *args], cwd=repo, check=True)

    cli.run(f"-p{runez.SYS_INFO.invoker_python.executable}", "https://github.com/zsimic/demo@main")
    assert cli.succeeded
    assert '"name": "demo"' in cli.logged.stdout


def test_sdist_fallback(cli):
    # This release has no wheel
    cli.run("six<1")
    assert cli.succeeded
    assert "UNKNOWN" not in cli.logged.stdout
    payload = json.loads(cli.logged.stdout.contents())
    assert payload["name"] == "six"
    assert payload["version"] == "0.9.2"


def test_no_network():
    # Neither this process nor `uv` can go further than the local index
    with pytest.raises(OSError, match="403"):
        urlopen("https://pypi.org/simple/six/")

    r = run_uv("pip", "compile", "--default-index", "https://pypi.org/simple/", "-", input="six", fatal=False)
    assert r.returncode
    assert "https://pypi.org/simple/six/" in r.stderr


def test_package(cli):
    cli.run("uv-metadata")
    assert cli.succeeded
    payload = json.loads(cli.logged.stdout.contents())
    assert "uv-metadata" in payload["entry_points"]["console_scripts"]
    assert payload["name"] == "uv-metadata"
    assert payload["version"] == "1.0.0"

    cli.run("six", "-khome_page")
    assert cli.succeeded
    assert cli.logged.stdout.contents().strip() == "https://github.com/benjaminp/six"


def test_project_dist(cli):
    cli.run(SAMPLES / "uv_metadata-1.0.0.tar.gz")
    assert cli.succeeded
    payload = json.loads(cli.logged.stdout.contents())
    assert payload["entry_points"]["console_scripts"]["uv-metadata"] == "uv_metadata:main"
    assert payload["name"] == "uv-metadata"
    assert payload["top_level"] == ["uv_metadata"]

    cli.run(SAMPLES / "uv_metadata-1.0.0-py3-none-any.whl")
    assert cli.succeeded
    payload = json.loads(cli.logged.stdout.contents())
    assert payload["entry_points"]["console_scripts"]["uv-metadata"] == "uv_metadata:main"
    assert payload["name"] == "uv-metadata"
    assert payload["top_level"] == ["uv_metadata"]

    cli.run(SAMPLES / "mock-0.6.0.tar.gz")
    assert cli.succeeded
    assert '"name": "mock",' in cli.logged.stdout

    cli.run(SAMPLES / "colorama-0.1.zip")
    assert cli.succeeded
    payload = json.loads(cli.logged.stdout.contents())
    assert payload["name"] == "colorama"
    assert payload["version"] == "0.1"
    assert payload["top_level"] == ["colorama"]


def test_project_folder(cli):
    project_folder = runez.to_path(cli.project_folder)

    # Exercise an ad-hoc invocation (such as .venv/bin/python <script>), instead of using the regular `bin/` entry point
    cli.run("--help", main=project_folder / "uv_metadata.py")
    assert cli.succeeded
    assert "usage: uv_metadata" in cli.logged.stdout

    # Exercise the "no positional args" case (which looks at current folder by default)
    with runez.CurrentFolder(SAMPLES / "demo"):
        cli.run(f"-p{runez.SYS_INFO.invoker_python.executable}")
        assert cli.succeeded
        payload = json.loads(cli.logged.stdout.contents())
        assert payload["entry_points"]["console_scripts"]["demo"] == "demo:main"
        assert payload["name"] == "demo"
        assert payload["version"] == "1.2.3"

    cli.run(cli.tests_folder)
    assert cli.failed
    assert "no pyproject.toml or setup.py" in cli.logged


def test_full_flag(cli):
    cli.run(SAMPLES / "colorama-0.1.zip")
    assert cli.succeeded
    payload = json.loads(cli.logged.stdout.contents())
    assert "description" not in payload

    cli.run("--full", SAMPLES / "colorama-0.1.zip")
    assert cli.succeeded
    payload = json.loads(cli.logged.stdout.contents())
    assert "description" in payload


def test_single_key(cli):
    cli.run(SAMPLES / "demo", "-kname")
    assert cli.succeeded
    assert cli.logged.stdout.contents().strip() == "demo"

    cli.run(SAMPLES / "demo", "-kname2")
    assert cli.failed
    assert "no key 'name2' in metadata" in cli.logged


def write_zip(path, *folders):
    """Zip file with minimal metadata in each folder, for the package that the folder is named after"""
    with ZipFile(path, "w") as zf:
        for folder in folders:
            name = re.split(r"[-.]", folder.rpartition("/")[2])[0]
            filename = "METADATA" if folder.endswith(".dist-info") else "PKG-INFO"
            zf.writestr(f"{folder}/{filename}", f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n")
            if folder.endswith("-info"):
                zf.writestr(f"{folder}/entry_points.txt", f"[console_scripts]\n{name} = {name}:main\n")


def check_sample(cli, path, entry_points=True):
    cli.run(path)
    assert cli.succeeded
    payload = json.loads(cli.logged.stdout.contents())
    assert payload["name"] == "sample"
    assert payload.get("entry_points") == ({"console_scripts": {"sample": "sample:main"}} if entry_points else None)


PYPROJECT = """
[project]
name = "sample"
scripts = {declared = "sample:main"}
gui-scripts = {declared-gui = "sample:gui"}

[project.entry-points.pytest11]
declared-plugin = "sample.plugin"
"""


def add_pyproject(path, folder, content=PYPROJECT):
    with ZipFile(path, "a") as zf:
        zf.writestr(f"{folder}/pyproject.toml", content)


def test_entry_points_from_pyproject(cli):
    # No .egg-info: fall back to what pyproject.toml declares, only the one at the root counts
    write_zip("sample-1.0.zip", "sample-1.0")
    add_pyproject("sample-1.0.zip", "sample-1.0/tests/other", content="[project]\nscripts = {other = 'other:main'}\n")
    check_sample(cli, "sample-1.0.zip", entry_points=False)
    add_pyproject("sample-1.0.zip", "sample-1.0")
    cli.run("sample-1.0.zip", "-kentry_points")
    assert cli.succeeded
    assert json.loads(cli.logged.stdout.contents()) == {
        "console_scripts": {"declared": "sample:main"},
        "gui_scripts": {"declared-gui": "sample:gui"},
        "pytest11": {"declared-plugin": "sample.plugin"},
    }

    # It's only a fallback: what .egg-info has wins
    write_zip("sample-1.0.zip", "sample-1.0", "sample-1.0/sample.egg-info")
    add_pyproject("sample-1.0.zip", "sample-1.0")
    check_sample(cli, "sample-1.0.zip")

    # Entry points that only a build can tell, and unreadable files, are not a failure
    for content in ("[project]\ndynamic = ['scripts']\n", "[build-system]\n", "[oops"):
        write_zip("sample-1.0.zip", "sample-1.0")
        add_pyproject("sample-1.0.zip", "sample-1.0", content=content)
        check_sample(cli, "sample-1.0.zip", entry_points=False)

    # A wheel has all its entry points in .dist-info, a pyproject.toml in it is just a data file
    with ZipFile("sample-1.0-py3-none-any.whl", "w") as zf:
        zf.writestr("sample-1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: sample\nVersion: 1.0\n")

    add_pyproject("sample-1.0-py3-none-any.whl", "sample")
    check_sample(cli, "sample-1.0-py3-none-any.whl", entry_points=False)


def test_nested_metadata_sdist(cli):
    # The root PKG-INFO says which package it is, like in poetry's source archive: no .egg-info, except in test fixtures
    write_zip("sample-1.0.zip", "sample-1.0", "sample-1.0/tests/other.egg-info", "sample-1.0/vendor/another-1.0.dist-info")
    check_sample(cli, "sample-1.0.zip", entry_points=False)

    # The package's own .egg-info is found by name, even if another one is closer to the root
    write_zip("sample-1.0.zip", "sample-1.0", "sample-1.0/other.egg-info", "sample-1.0/src/sample.egg-info")
    check_sample(cli, "sample-1.0.zip")

    # Without a root PKG-INFO, the .egg-info closest to the root wins
    write_zip("sample-1.0.zip", "sample-1.0/src/sample.egg-info", "sample-1.0/src/sample/_vendor/other.egg-info")
    check_sample(cli, "sample-1.0.zip")

    # Real case: flit_core vendors tomli
    cli.run(SAMPLES / "flit_core-4.2.0.tar.gz", "-kname")
    assert cli.succeeded
    assert cli.logged.stdout.contents().strip() == "flit_core"


def test_nested_metadata_wheel(cli):
    # Vendored package, like in setuptools
    write_zip("sample-1.0-py3-none-any.whl", "sample-1.0.dist-info", "sample/_vendor/other-1.0.dist-info")
    check_sample(cli, "sample-1.0-py3-none-any.whl")

    # A wheel's own metadata is at its root, nothing else can stand in for it
    write_zip("sample-1.0-py3-none-any.whl", "sample/_vendor/other-1.0.dist-info")
    cli.run("sample-1.0-py3-none-any.whl")
    assert cli.failed
    assert "No metadata found in" in cli.logged.stderr


def test_wheel_url(cli, local_index):
    assert wheel_url("colorama") is None
    assert wheel_url("git+https://github.com/zsimic/uv-metadata@main") is None
    assert wheel_url("https://example.com/simple/colorama/") is None
    url = (
        "https://files.pythonhosted.org/packages/d1/d6/3965ed04c63042e047cb6a3e6ed1a63a35087b6a609aa3a15ed8ac56c221/"
        "colorama-0.4.6-py2.py3-none-any.whl"
    )
    assert wheel_url(url) == url
    assert wheel_url(f"{url}#sha256=abc") == f"{url}#sha256=abc"
    assert wheel_url(f"colorama @ {url}") == url

    cli.run([f"six @ {local_index}/files/six-1.17.0-py2.py3-none-any.whl"])
    assert cli.succeeded
    payload = json.loads(cli.logged.stdout.contents())
    assert payload["name"] == "six"
    assert payload["version"] == "1.17.0"
    assert payload["requires_python"].startswith(">=2.7")


def test_build_backend_failure(cli):
    cli.run(SAMPLES / "broken")
    assert cli.failed
    assert "Multiple top-level packages discovered in a flat-layout" in cli.logged.stderr
    assert "(use -v to see build backend output)" in cli.logged.stderr
    assert "setuptools will not proceed" not in cli.logged

    cli.run("-v", SAMPLES / "broken")
    assert cli.failed
    assert "Multiple top-level packages discovered in a flat-layout" in cli.logged.stderr
    assert "use -v" not in cli.logged
    assert "setuptools will not proceed" in cli.logged
