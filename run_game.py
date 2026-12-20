"""Neon Snake — top-level PyInstaller entry point.

This file is the script handed to PyInstaller by ``build.py``; it simply
forwards to the game's ``main()`` in the ``neon_snake`` package.
"""

from neon_snake.main import main

if __name__ == "__main__":
    main()
