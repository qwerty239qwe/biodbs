"""Offline test for scripts/build_taxonomy_table.py, using sources already saved in the folder."""

import runpy
import tarfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[2]
FIXTURES = Path(__file__).parent / "fixtures"
SOURCES = {"gtdb": "s__Escherichia coli\tEscherichia coli\t562", "silva": "7\tBacteria;Escherichia\t",
           "kegg": "nan\tEscherichia coli\t562",  # an ID that pandas would read as missing
           "ensembl": "e_coli\tEscherichia coli\t562", "homd": "HMT-1\tEscherichia coli\t562"}


def test_build_taxonomy_table_uses_the_saved_sources(tmp_path):
    with tarfile.open(tmp_path / "new_taxdump.tar.gz", "w:gz") as archive:
        for path in FIXTURES.glob("*.dmp"):
            archive.add(path, arcname=path.name)
    for database, row in SOURCES.items():
        (tmp_path / f"{database}.tsv").write_text(f"id\tname\ttaxid\n{row}\n")

    runpy.run_path(str(ROOT / "scripts" / "build_taxonomy_table.py"))["main"](tmp_path)

    ids = pd.read_csv(tmp_path / "taxonomy_ids.tsv", sep="\t", dtype=str, keep_default_na=False).set_index("taxid")
    assert ids.loc["562", list(SOURCES)].tolist() == ["s__Escherichia coli", "7", "nan", "e_coli", "HMT-1"]
    assert len(pd.read_csv(tmp_path / "taxonomy_links.tsv", sep="\t")) == len(SOURCES)
