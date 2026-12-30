"""Build a table of taxonomy IDs across NCBI, GTDB, SILVA, KEGG, Ensembl, and HOMD.

    python scripts/build_taxonomy_table.py data/taxonomy

Writes two tables into that folder (see biodbs.taxonomy.merge_taxa for how IDs are matched):

    taxonomy_ids.tsv    one row per NCBI species or genus, one column per database
    taxonomy_links.tsv  one row per database ID, with the NCBI taxon it belongs to

Whatever is downloaded stays in the folder, so running again uses the same data and writes
the same tables. To update a source, delete its file. Loading NCBI needs about 2.5 GB of RAM.
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from biodbs.fetch import (
    ensembl_get_taxa,
    gtdb_get_taxa,
    homd_get_taxa,
    kegg_get_taxa,
    ncbi_download_taxdump,
    silva_get_taxa,
)
from biodbs.taxonomy import load_taxdump, merge_taxa

SOURCES = {"gtdb": gtdb_get_taxa, "silva": silva_get_taxa, "kegg": kegg_get_taxa,
           "ensembl": ensembl_get_taxa, "homd": homd_get_taxa}


def saved(folder, database):
    """Read a source's taxa, fetching them only the first time."""
    path = folder / f"{database}.tsv"
    if not path.exists():
        part = path.with_suffix(".part")  # an interrupted run must not leave half a table
        SOURCES[database]().as_dataframe().sort_values("id").to_csv(part, sep="\t", index=False)
        part.replace(path)
    return pd.read_csv(path, sep="\t", dtype=str, keep_default_na=False)


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor() as pool:
        archive = pool.submit(ncbi_download_taxdump, folder)
        tables = dict(zip(SOURCES, pool.map(lambda database: saved(folder, database), SOURCES)))
    ncbi = load_taxdump(archive.result())
    merge_taxa(tables, ncbi).to_csv(folder / "taxonomy_ids.tsv", sep="\t", index=False)
    merge_taxa(tables, ncbi, wide=False).to_csv(folder / "taxonomy_links.tsv", sep="\t", index=False)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
