"""Tests for merge_taxa, which puts several databases' taxa in one table."""

from pathlib import Path

import pandas as pd
import pytest

from biodbs.data._taxa import TaxaFetchedData
from biodbs.taxonomy import load_taxdump, merge_taxa

TABLES = {
    "gtdb": [("s__Anaerotardibacter sp1", "Anaerotardibacter sp1", 562),  # a genome mislabelled E. coli
             ("s__Escherichia coli", "Escherichia coli", 999999),  # merged into 562
             ("s__Escherichia coli_E", "Escherichia coli_E", 562)],
    "silva": [("6", "Bacteria;Enterobacteriaceae", None),
              ("7", "Bacteria;Escherichia", None),
              ("8", "Bacteria;Unknownia", None),
              ("9", "Nowhere;Escherichia", None)],  # a domain NCBI does not have
    "kegg": [("eco", "Escherichia coli K-12", 562)],
    "ensembl": [("gone", "Deleted taxon", 123456789)],
    "homd": [("HMT-1", "Escherichia sp. HMT-1", 561), ("HMT-2", "Unknownia sp. HMT-2", None),
             ("HMT-3", "Bacillus coli", None)],  # an NCBI synonym of E. coli
}


@pytest.fixture(scope="module")
def taxdump():
    return load_taxdump(Path(__file__).parent / "fixtures")


@pytest.fixture
def tables():
    return {database: TaxaFetchedData(taxa) for database, taxa in TABLES.items()}


def test_one_row_per_species_or_genus(tables, taxdump):
    table = merge_taxa(tables, taxdump)

    assert table.columns.tolist() == ["taxid", "name", "rank", "genus_taxid", *TABLES]
    table = table.set_index("taxid")
    assert sorted(table.index) == [561, 562]
    assert table.loc[562, ["name", "rank", "genus_taxid", "kegg", "homd"]].tolist() == [
        "Escherichia coli", "species", 561, "eco", "HMT-3"]
    assert table.loc[561, ["name", "rank", "homd"]].tolist() == ["Escherichia", "genus", "HMT-1"]
    assert table["ensembl"].isna().all()


def test_ids_with_the_matching_name_come_first(tables, taxdump):
    table = merge_taxa(tables, taxdump).set_index("taxid")

    assert table.loc[562, "gtdb"] == "s__Escherichia coli;s__Escherichia coli_E;s__Anaerotardibacter sp1"


def test_a_database_that_stops_at_genus_shows_its_genus_for_each_species(tables, taxdump):
    table = merge_taxa(tables, taxdump).set_index("taxid")

    assert table["silva"].to_dict() == {561: "7", 562: "7"}


def test_long_format_keeps_every_id_and_says_how_it_was_matched(tables, taxdump):
    links = merge_taxa(tables, taxdump, wide=False)

    assert links.columns.tolist() == ["database", "id", "name", "match_type", "taxid", "ncbi_name",
                                      "rank", "species_taxid", "genus_taxid"]
    assert len(links) == sum(map(len, TABLES.values()))
    links = links.set_index("id")
    assert links.loc["s__Escherichia coli", ["match_type", "taxid"]].tolist() == ["published", 562]
    assert links.loc[["6", "7", "HMT-3"], "match_type"].tolist() == ["name"] * 3
    assert links.loc[["6", "7", "HMT-3"], "taxid"].tolist() == [543, 561, 562]
    assert links.loc[["8", "9", "gone", "HMT-2"], "match_type"].tolist() == ["none"] * 4
    assert links.loc[["8", "9", "gone", "HMT-2"], "taxid"].isna().all()


def test_accepts_your_own_table_as_read_from_a_file(taxdump):
    # Reading a file turns taxids into floats and IDs into integers, and leaves names out as NaN.
    mine = pd.DataFrame({"id": [1, 2, 3], "name": ["a", None, "Escherichia coli"], "taxid": [562.0, 561.0, None]})

    table = merge_taxa({"mine": mine}, taxdump).set_index("taxid")

    assert table["mine"].to_dict() == {561: "2", 562: "3;1"}
    assert mine["id"].tolist() == [1, 2, 3]  # the caller's table is untouched
