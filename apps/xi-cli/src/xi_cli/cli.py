import argparse
from importlib.metadata import version
from typing import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="xi",
        description="xi coding agent (initial development scaffold)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('xi-cli')}",
    )
    parser.parse_args(argv)
    parser.print_help()
    return 0
