"""
alphabase -- a local-first research data foundation for market data.

The contract is the stable interface; the transport layer is the only thing
that talks to the network; the data sources map upstream data onto the
contract's field names.
"""

# Single source of truth for the package version: pyproject.toml reads this
# attribute (``[tool.setuptools.dynamic]``), and the release test in
# tests/test_version.py keeps it in step with CHANGELOG.md.
__version__ = "0.1.0"
