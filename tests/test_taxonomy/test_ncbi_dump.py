import tarfile
from pathlib import Path

import pytest

from biodbs._funcs.taxonomy.ncbi_dump import load_taxdump

FIXTURES = Path(__file__).parent / "fixtures"


def test_load_taxdump_names_ranks_parents():
    tax = load_taxdump(FIXTURES)
    assert tax.name(562) == "Escherichia coli"
    assert tax.rank(562) == "species"
    assert tax.parent(562) == 561
    assert tax.name(2) == "Bacteria"


def test_taxid_for_name_scientific_and_synonym_case_insensitive():
    tax = load_taxdump(FIXTURES)
    assert tax.taxid_for_name("Escherichia coli") == 562
    assert tax.taxid_for_name("escherichia coli") == 562
    assert tax.taxid_for_name("Bacillus coli") == 562  # synonym
    assert tax.taxid_for_name("no such organism") is None


def test_merged_ids_resolve():
    tax = load_taxdump(FIXTURES)
    assert tax.resolve(999999) == 562
    assert tax.resolve(562) == 562


def test_lineage_root_to_leaf():
    tax = load_taxdump(FIXTURES)
    lineage = tax.lineage(562)
    assert lineage[0] == ("no rank", "root")
    assert lineage[-1] == ("species", "Escherichia coli")
    names = [name for _, name in lineage]
    assert "Bacteria" in names and "Escherichia" in names


def test_load_taxdump_from_tar_archive(tmp_path):
    """Test loading taxdump from a tar.gz archive instead of a directory."""
    # Create a temporary tar.gz archive with the fixture files
    tar_path = tmp_path / "taxdump.tar.gz"
    with tarfile.open(tar_path, "w:gz") as archive:
        for fixture_file in FIXTURES.glob("*.dmp"):
            archive.add(fixture_file, arcname=fixture_file.name)

    # Load from tar.gz and verify same results as directory load
    tax = load_taxdump(tar_path)
    assert tax.name(562) == "Escherichia coli"
    assert tax.rank(562) == "species"
    assert tax.taxid_for_name("bacillus coli") == 562  # synonym, case-insensitive
    assert tax.resolve(999999) == 562  # merged id


def _names(tmp_path, *rows):
    (tmp_path / "names.dmp").write_text("".join(
        f"{taxid}\t|\t{name}\t|\t\t|\t{name_class}\t|\n" for taxid, name, name_class in rows
    ))
    return load_taxdump(tmp_path)


def test_scientific_name_beats_another_taxons_common_name(tmp_path):
    tax = _names(tmp_path, (10, "Other", "scientific name"), (10, "Shared", "common name"),
                 (20, "Shared", "scientific name"), (30, "Shared", "synonym"))
    assert tax.taxid_for_name("shared") == 20
    assert tax.taxids_for_name("shared") == [20]


@pytest.mark.parametrize("name_class", ["scientific name", "common name"])
def test_name_shared_at_the_same_level_has_no_single_taxid(tmp_path, name_class):
    tax = _names(tmp_path, *((taxid, "Ctenophora", name_class) for taxid in (10197, 516519, 1003038)))
    assert tax.taxid_for_name("Ctenophora") is None
    assert tax.taxids_for_name("Ctenophora") == [10197, 516519, 1003038]


def test_scientific_name_resolves_an_earlier_common_name_conflict(tmp_path):
    tax = _names(tmp_path, (10, "Shared", "common name"), (20, "Shared", "common name"),
                 (30, "Shared", "scientific name"))
    assert tax.taxids_for_name("shared") == [30]
