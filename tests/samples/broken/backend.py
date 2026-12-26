"""Build backend that fails with what setuptools 84.2.1 says about two packages at the top level"""

import sys

OUTPUT = """\
error: Multiple top-level packages discovered in a flat-layout: ['pkg2', 'pkg1'].

To avoid accidental inclusion of unwanted files or directories,
setuptools will not proceed with this build.

If you are trying to create a single distribution with multiple packages
on purpose, you should not rely on automatic discovery.
Instead, consider the following options:

1. set up custom discovery (`find` directive with `include` or `exclude`)
2. use a `src-layout`
3. explicitly set `py_modules` or `packages` with a list of names

To find more information, look for "package discovery" on setuptools docs.
"""


def get_requires_for_build_wheel(config_settings=None):
    sys.exit(OUTPUT)


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    sys.exit(OUTPUT)
