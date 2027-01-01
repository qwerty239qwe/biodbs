import tarfile
from pathlib import Path

import pytest

from biodbs._funcs.taxonomy.ncbi_dump import load_taxdump
from biodbs.taxonomy import TaxonomyMapper
from biodbs.translate import translate_taxon_names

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


@pytest.fixture
def bacilli(tmp_path):
    """Two genera called Bacillus, one a bacterium and one an insect."""
    rows = [(1, 1, "root"), (2, 1, "Bacteria"), (50557, 1, "Insecta"), (1386, 2, "Bacillus"), (55087, 50557, "Bacillus")]
    (tmp_path / "nodes.dmp").write_text("".join(f"{taxid}\t|\t{parent}\t|\tgenus\t|\n" for taxid, parent, _ in rows))
    names = [(taxid, name, "scientific name") for taxid, _, name in rows]
    return _names(tmp_path, *names, (50557, "insects", "common name"))


@pytest.mark.parametrize("within,taxids", [
    (None, [1386, 55087]), ("Bacteria", [1386]), ("bacteria", [1386]), (2, [1386]), ("2", [1386]),
    ("insects", [55087]), (1386, [1386]), ("root", [1386, 55087]),
])
def test_within_keeps_only_taxa_below_a_parent(bacilli, within, taxids):
    assert bacilli.taxids_for_name("Bacillus", within=within) == taxids


def test_within_can_rule_out_the_only_match(bacilli):
    assert bacilli.taxids_for_name("Insecta", within="Bacteria") == []


@pytest.mark.parametrize("within", ["Bakteria", 999999999])
def test_unknown_parent_taxon_is_an_error_not_an_empty_result(bacilli, within):
    with pytest.raises(ValueError, match=f"Unknown parent taxon: .?{within}"):
        bacilli.taxids_for_name("Bacillus", within=within)


def test_mapper_picks_the_taxon_inside_within(bacilli):
    mapper = TaxonomyMapper(taxdump=bacilli)
    result = translate_taxon_names(["Bacillus"], mapper=mapper, within="Bacteria")
    assert result.loc[0, ["hub_taxid", "match_type"]].tolist() == [1386, "taxdump"]
    with pytest.warns(UserWarning, match="within="):
        mapper.map_names(["Bacillus"])


def test_archive_member_order_does_not_change_the_result(tmp_path):
    (tmp_path / "other.dmp").write_text("not\t|\ttaxonomy\t|\n")
    tar_path = tmp_path / "taxdump.tar.gz"
    with tarfile.open(tar_path, "w:gz") as archive:
        archive.add(tmp_path / "other.dmp", arcname="./other.dmp")
        for name in ("merged.dmp", "names.dmp", "nodes.dmp"):
            archive.add(FIXTURES / name, arcname=f"./{name}")
    assert load_taxdump(tar_path) == load_taxdump(FIXTURES)


def test_gtdb_crosswalk_taxid_merged_by_ncbi_is_updated():
    mapper = TaxonomyMapper(taxdump=load_taxdump(FIXTURES), gtdb_crosswalk={"Escherichia coli": 999999})
    record = mapper.resolve("Escherichia coli", source="gtdb")
    assert record.hub_taxid == 562
    assert record.match_type == "gtdb-crosswalk"
