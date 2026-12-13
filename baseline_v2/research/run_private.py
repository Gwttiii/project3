"""Entry point for a private, authorized copy of the seven frozen inputs."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Authorized intermediate-table root")
    parser.add_argument("destination", type=Path, help="New private directory outside this repository")
    args = parser.parse_args()
    import design
    design.prepare(args.source, args.destination)
    # Load the calculation modules only after initializing the private paths.
    import choose
    import simulate
    import statistics_v2
    choose.run()
    simulate.run()
    statistics_v2.run()


if __name__ == "__main__":
    main()
