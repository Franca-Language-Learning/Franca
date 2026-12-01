"""Builds a language pack: python -m franca.catalogue <pack folder> <output folder> (franca.catalogue.pack_build)."""

import sys

from franca.catalogue.pack_build import main

sys.exit(main(sys.argv[1:]))
