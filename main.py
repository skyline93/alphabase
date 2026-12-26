"""
Convenience entry point so the CLI can be started from a checkout:

    python main.py --help

The package itself is importable as ``alphabase``; the installed console
script is ``alphabase``.
"""

from alphabase.cli import app

if __name__ == "__main__":
    app()
