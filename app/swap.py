#!/usr/bin/python3
"""What the swap shortcut runs: the other language is on from the next dictation."""
import sys

sys.dont_write_bytecode = True
import store  # noqa: E402

if __name__ == "__main__":
    store.swap()
