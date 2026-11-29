# Word order atlas

The reader preserves every published observation for WALS 81A and 85A in release v2020.6. Language ID joins retain all 1,532 languages present in either feature. The 1,028 languages that have both observations enter the cross-tabulation. Missing values, lack of a dominant order and absence of adpositions have distinct meanings.

The build reads the losslessly compressed original CLDF tables and Natural Earth polygons in `sources/`. Each original has an immutable source URL, byte length and SHA-256 in `provenance.json`. Run `python3 tools/language_sources/build_wals_order_map.py` to compare the distributed map with those originals. The authentic July 2004 NASA composite is a separate optional texture. The local browser verifies both delivered assets before use.

The globe uses an orthographic projection. The flat view uses an equirectangular projection. Locations are atlas reference points. Language distributions and speaker populations require different data.

Matthew S. Dryer, chapters 81 and 85 in Dryer and Haspelmath (eds.), World Atlas of Language Structures Online. [Data release](https://doi.org/10.5281/zenodo.23010827) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Natural Earth land is public domain. [Terms](https://www.naturalearthdata.com/about/terms-of-use/). Blue Marble: Next Generation, Reto Stöckli, NASA Earth Observatory. [July 2004 global base image](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-map/).
