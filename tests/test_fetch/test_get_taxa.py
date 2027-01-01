"""Offline tests for the ``*_get_taxa`` functions, which all return the same columns."""

import gzip
from pathlib import Path

import pandas as pd
import pytest

import biodbs
from biodbs import fetch
from biodbs.data.Ensembl.data import EnsemblFetchedData
from biodbs.data.HOMD import HOMDTableData
from biodbs.data.KEGG.data import KEGGFetchedData
from biodbs.data.SILVA import SILVAFile, SILVAFileListData
from biodbs.exceptions import APIValidationError
from biodbs.fetch.ensembl import funcs as ensembl_funcs
from biodbs.fetch.GTDB import funcs as gtdb_funcs
from biodbs.fetch.HOMD import funcs as homd_funcs
from biodbs.fetch.KEGG import funcs as kegg_funcs
from biodbs.fetch.SILVA import funcs as silva_funcs


def taxa(data):
    """The rows as tuples, after checking that the result behaves like every other one."""
    assert len(data) == len(data.as_dict())
    frame = data.as_dataframe()
    assert frame.columns.tolist() == ["id", "name", "taxid"]
    assert str(frame["taxid"].dtype) == "Int64"  # not floats, although some are missing
    assert data.as_dataframe(engine="polars").rows() == [tuple(row.values()) for row in data]
    return [tuple(row.values()) for row in data]


def test_gtdb_get_taxa_covers_both_domains(monkeypatch):
    class Fetcher:
        def ncbi_crosswalk(self, domain, release):
            assert release == "release220"
            return {"ar53": {"Methanocaldococcus jannaschii": 2190}, "bac120": {"Escherichia coli": 562}}[domain]

    monkeypatch.setattr(gtdb_funcs, "_fetcher", Fetcher())

    assert taxa(gtdb_funcs.gtdb_get_taxa("release220")) == [
        ("s__Methanocaldococcus jannaschii", "Methanocaldococcus jannaschii", 2190),
        ("s__Escherichia coli", "Escherichia coli", 562),
    ]


class SILVAFetcher:
    names = ["tax_slv_lsu_144.txt.gz", "tax_slv_ssu_144.acc_taxid.gz", "tax_slv_ssu_144.txt.gz"]

    def list_current_files(self, path):
        return SILVAFileListData([SILVAFile(name=name, url=name, is_dir=False) for name in self.names])

    def download_file(self, path, dest, overwrite=False, *, verify_md5=False):
        assert path == "Exports/taxonomy/tax_slv_ssu_144.txt.gz"
        target = Path(dest) / "tax.txt.gz"
        with gzip.open(target, "wt", encoding="utf-8") as handle:
            handle.write("Bacteria;\t3\tdomain\t\t\nBacteria;Escherichia;\t7\tgenus\t\t138\n")
        return target


def test_silva_get_taxa_has_full_path_names_and_no_taxids(monkeypatch):
    monkeypatch.setattr(silva_funcs, "_fetcher", SILVAFetcher())

    assert taxa(silva_funcs.silva_get_taxa()) == [("3", "Bacteria", None), ("7", "Bacteria;Escherichia", None)]


def test_silva_get_taxa_says_when_the_file_is_missing(monkeypatch):
    fetcher = SILVAFetcher()
    fetcher.names = ["README.txt"]
    monkeypatch.setattr(silva_funcs, "_fetcher", fetcher)

    with pytest.raises(APIValidationError, match="taxonomy file"):
        silva_funcs.silva_get_taxa()


def test_kegg_get_taxa_keeps_genomes_without_a_taxid(monkeypatch):
    class Fetcher:
        def get(self, operation, **kwargs):
            text = {"list": "T00007\teco; Escherichia coli K-12 MG1655\nT08858\ttrt; Tenacibaculum retecalamus\n",
                    "link": "gn:eco\ttaxid:511145\n"}[operation]
            return KEGGFetchedData(text, operation=operation)

    monkeypatch.setattr(kegg_funcs, "_fetcher", Fetcher())

    assert taxa(kegg_funcs.kegg_get_taxa()) == [
        ("eco", "Escherichia coli K-12 MG1655", 511145),
        ("trt", "Tenacibaculum retecalamus", None),
    ]


def test_ensembl_get_taxa_covers_every_division(monkeypatch):
    class Fetcher:
        def get_species_info(self, division):
            return EnsemblFetchedData(
                {"species": [{"name": f"name_{division}", "display_name": division, "taxon_id": "9606"}]})

    monkeypatch.setattr(ensembl_funcs, "_fetcher", Fetcher())

    rows = taxa(ensembl_funcs.ensembl_get_taxa())
    assert rows[0] == ("name_EnsemblVertebrates", "EnsemblVertebrates", 9606)
    assert {name.removeprefix("Ensembl") for _, name, _ in rows} == {
        "Vertebrates", "Metazoa", "Plants", "Fungi", "Protists", "Bacteria"}


def test_homd_get_taxa_joins_the_name_parts(monkeypatch):
    class Fetcher:
        def get_taxon_table(self):
            return HOMDTableData("HMT-ID\tGenus\tSpecies\tSubspecies\tNCBI Taxon ID\n"
                                 "HMT-0574\tEscherichia\tcoli\t\t562\n"
                                 "HMT-0009\tEikenella\tsp. HMT-009\t\t\n")

    monkeypatch.setattr(homd_funcs, "_fetcher", Fetcher())

    assert taxa(homd_funcs.homd_get_taxa()) == [
        ("HMT-0574", "Escherichia coli", 562), ("HMT-0009", "Eikenella sp. HMT-009", None)]


def test_taxa_look_up_by_id_and_save(monkeypatch, tmp_path):
    monkeypatch.setattr(silva_funcs, "_fetcher", SILVAFetcher())
    data = silva_funcs.silva_get_taxa()

    assert data["7"]["name"] == "Bacteria;Escherichia"
    with pytest.raises(KeyError):
        data["nope"]
    data.to_csv(tmp_path / "silva.csv")
    assert pd.read_csv(tmp_path / "silva.csv")["id"].tolist() == [3, 7]


@pytest.mark.parametrize("database", ["gtdb", "silva", "kegg", "ensembl", "homd"])
def test_public_imports(database):
    name = f"{database}_get_taxa"
    assert getattr(biodbs, name) is getattr(fetch, name)
    assert name in biodbs.__all__ and name in fetch.__all__


@pytest.mark.integration
@pytest.mark.parametrize("database, known, minimum", [
    ("silva", "Bacteria", 10_000),
    ("kegg", ("hsa", 9606), 11_000),
    ("ensembl", ("homo_sapiens", 9606), 30_000),
    ("homd", ("HMT-0574", 562), 800),
])
def test_live_taxa(database, known, minimum):
    """GTDB is left out: it needs a 290 MB download, and its crosswalk has its own live test."""
    data = getattr(fetch, f"{database}_get_taxa")()

    assert len(data) > minimum
    if database == "silva":
        assert known in {row["name"] for row in data}
    else:
        assert data[known[0]]["taxid"] == known[1]
