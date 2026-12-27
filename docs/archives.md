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

## Reading a source archive can miss the entry points

`entry_points` and `top_level` don't come from `PKG-INFO`, but from files next to it in `.egg-info`, a
folder that only setuptools adds. So for a package built with another backend, such as httpx, the result
depends on how it's given:

- Local source archive: no `entry_points`. They're not looked for in `pyproject.toml`.
- URL of that source archive: they're there, because it gets installed.
- Package name: they're there, because they come from the wheel. A published package that has no wheel
  is read like a local source archive.

This is common. In December 2026, out of the latest source archives of 641 popular packages, all had a
root `PKG-INFO`, but 284 had no `.egg-info` of their own. For 90 of those, the wheel has entry points
that reading the source archive misses. Most could be found without a build:

- 84 have the same ones as the wheel in the `[project]` table of `pyproject.toml`.
- 4 only have them in `[tool.poetry]`, the older way to declare them with poetry.
- 2 need a build: pex, which declares them as `dynamic`, and cython, which has them in `setup.py`.
