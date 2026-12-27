# Reading archives

`MetadataReader` and its subclasses, in [`uv_metadata.py`](../uv_metadata.py), read wheels and source
archives without building or installing them. Two things are easy to get wrong.

## An archive can have the metadata of several packages

Some packages vendor others along with their metadata, such as setuptools, flit_core and pex. Others
have metadata folders as test fixtures, as in the source archives of poetry, pyinstaller and
entrypoints. Only the package's own metadata counts:

- In a wheel, it's the `.dist-info` directory at the root (`WheelReader`).
- In a source archive, the root `PKG-INFO` says which package it is. The `.egg-info` directory of that
  name takes precedence, because it also has the entry points. Without one, it's the root `PKG-INFO`.
- In a source archive without a root `PKG-INFO`, it's the `.egg-info` directory closest to the root.

Simpler rules work on most packages, then fail on popular ones:

- **Order in the archive:** the package's own metadata comes first in the wheel of setuptools, and last
  in the one of flit_core.
- **Closest to the root:** the source archives of poetry and pyinstaller have no `.egg-info` of their
  own, so the closest one is a test fixture.
- **Any folder with a known file:** some fixtures of entrypoints have an `entry_points.txt`, and no
  `PKG-INFO`.

All files must come from the same folder. Otherwise the result looks valid, but has the name of one
package and the entry points of another.

## A source archive can have its entry points elsewhere

`entry_points` and `top_level` don't come from `PKG-INFO`, but from files next to it in `.egg-info`, a
folder that only setuptools adds. When that gives no entry points, `declared_entry_points()` looks for
them in the `[project]` table of the root `pyproject.toml`.

Some entry points are still missing, because only the build backend knows them: those declared as
`dynamic`, in `setup.py`, or in the backend's own table, such as `[tool.poetry]`. Giving the URL of the
archive finds them, because it gets installed. So does the name of the package, if it has a wheel.
`top_level` has no such fallback.

[`scripts/check_pypi.py`](../scripts/check_pypi.py) lists the popular packages that still miss some.
In December 2026, out of the latest source archives of 641 popular packages, all had a root `PKG-INFO`,
but 284 had no `.egg-info` of their own. For 90 of those, the wheel has entry points: `pyproject.toml`
has the same ones for 84, `[tool.poetry]` for 4 (such as rsa), and 2 need a build (pex and cython).
