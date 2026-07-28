# Enables `python -m onboarding <command>` — Python looks for this file
# when a package (rather than a single module) is run with -m.
from .cli import main

if __name__ == "__main__":
    main()
