# Development

[`tests/conftest.py`](../tests/conftest.py) connects runez's `ClickRunner` to `main()`;
[`tests/test_cli.py`](../tests/test_cli.py) checks captured stdout, stderr, and exit status. These are
integration tests, without the network: `uv`, `git` and the build backends really run, and get
everything from the `local_index` fixture. It's a small package index on `127.0.0.1` that has the
archives in [`tests/samples/`](../tests/samples/), and it's also set as the proxy, to refuse all other
requests. Python-level mocks would only see the requests that this process makes, not those of `uv` and
`git`. What no test can notice is a change on PyPI's side, in how it answers range requests for example.

To test with another package, add its archive to `tests/samples/`: the index finds it by file name.
Prefer small ones. That folder also has old source layouts, for extraction regressions, and two
projects: `demo`, and `broken`, whose backend fails with a message captured from setuptools.

To test which metadata gets picked from an archive, make one with `write_zip()`, in an order that a
wrong rule fails on. Real archives can pass by luck: see [Reading archives](archives.md).

After changing how archives are read, also run [`scripts/check_pypi.py`](../scripts/check_pypi.py): it
compares what the source archives and wheels of popular packages say, on the real PyPI. It isn't part of
`tox` or CI, because it needs the network, and new releases can change its result.

Tests that build with a specific Python pass `invoker_python.executable`: `invoker_python` alone shows
as `~/...` when it's in the home folder, a path that uv can't find.

Run the configured checks from the repository root:

```shell
tox
tox -e py315
tox -e style,docs,typecheck
tox -e reformat
uv sync
.venv/bin/pytest tests/test_cli.py::test_dist_info -xvs
```

[`tox.ini`](../tox.ini) owns the default local environments, coverage aggregation, lint, markdown checks
and type checking; the rules are in [`pyproject.toml`](../pyproject.toml). Coverage uses separate files
per tox environment so the aggregation environment can combine them; its reports live under `.tox/`.
`uv sync` creates `.venv` with the test dependencies: use `.venv/bin/python` explicitly for ad-hoc
Python commands.

[`tests.yml`](../.github/workflows/tests.yml) runs the full supported minor-version matrix
using `tox -e py` under each selected interpreter. Local tox defaults test the oldest and
newest supported versions; they do not expand the hosted matrix automatically. CI runs
`style` and `docs` separately; coverage aggregation and type checking are local tox checks.

[`release.yml`](../.github/workflows/release.yml) tests and builds on a version-tag push,
then publishes through PyPI trusted publishing. [`pyproject.toml`](../pyproject.toml) derives
versions from Git tags with setuptools-scm, including a dirty-tree local suffix. Publishing
depends on the workflow's `release` environment and OIDC permission, not a stored PyPI token.
Leave tagging and publishing to the maintainer unless explicitly requested.
