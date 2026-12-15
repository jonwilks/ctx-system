"""ctx's entry point: .ctx/bin/ctx runs `python3 <this file> --root <home> <command> [args]`.

Started by path, Python puts this file's directory first on the import path,
never the working directory, so a `types.py` or `json.py` where `ctx` runs
cannot shadow a module.
"""

import sys

from ctxlib.cli import main

sys.exit(main(sys.argv[1:]))
