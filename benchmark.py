"""Run the active PDF pack offline, in order, on an isolated ledger."""

import sys

from comparison.__main__ import main

if __name__ == "__main__":
    sys.argv = ["benchmark", "--suite", "dock", "--arms", "control"]
    main()
