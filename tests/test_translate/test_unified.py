"""Offline routing and compatibility checks for unified translators."""

from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

import biodbs
from biodbs.data._base import plain_strings
from biodbs import translate
from biodbs._funcs.translate import chem, genes, proteins
from biodbs.translate import ChemicalMapper, GeneMapper, ProteinMapper, TranslationDatabase


KEY = "BSYNRYMUTXBXSQ-UHFFFAOYSA-N"


@pytest.fixture
def chemical_services(monkeypatch):
    molecule = SimpleNamespace(results=[{
        "molecule_chembl_id": "CHEMBL25",
        "molecule_structures": {"standard_inchi_key": KEY},
    }])
    chembl = Mock(return_value=molecule)
    search = Mock(return_value=SimpleNamespace(get_cids=lambda: [2244]))
    properties = Mock(return_value=SimpleNamespace(results=[{
        "CID": 2244, "InChIKey": KEY, "MolecularFormula": "C9H8O4",
    }]))
    monkeypatch.setattr(chem.ChEMBL_Fetcher, "get", chembl)
    monkeypatch.setattr(chem, "pubchem_search_by_inchikey", search)
    monkeypatch.setattr(chem, "pubchem_get_properties", properties)
    return chembl, search, properties


@pytest.mark.parametrize("mapper_type", [GeneMapper, ChemicalMapper, ProteinMapper])
def test_mapper_exports(mapper_type):
    assert getattr(biodbs, mapper_type.__name__) is mapper_type
    assert getattr(translate, mapper_type.__name__) is mapper_type
    assert mapper_type.__name__ in biodbs.__all__
    assert mapper_type.__name__ in translate.__all__


def test_default_gene_mapper_preserves_ncbi_human_dispatch(monkeypatch):
    fetch = Mock(return_value={"TP53": "7157"})
    monkeypatch.setattr("biodbs.fetch.NCBI.funcs.ncbi_translate_gene_ids", fetch)
    for kwargs in ({}, {"mapper": GeneMapper()}):
        assert genes.translate_gene_ids(["TP53"], "gene_symbol", "entrez_id", return_dict=True, **kwargs) == {"TP53": "7157"}
    assert fetch.call_count == 2
    fetch.assert_called_with(["TP53"], from_type="symbol", to_type="gene_id", taxon="human", return_dict=True)


def test_gene_mapper_respects_backend_and_species(monkeypatch):
    fetch = Mock(return_value={"Trp53": "22059"})
    monkeypatch.setattr(genes, "_translate_via_biomart", fetch)
    mapper = GeneMapper(database="biomart", species="mouse")
    assert genes.translate_gene_ids(["Trp53"], "gene_symbol", "entrez_id", mapper=mapper, return_dict=True) == {"Trp53": "22059"}
    fetch.assert_called_once_with(["Trp53"], "external_gene_name", "entrezgene_id", "mouse", True)


@pytest.mark.parametrize("kwargs", [{"database": "ncbi"}, {"species": "human"}])
def test_gene_mapper_rejects_explicit_conflicts(kwargs):
    with pytest.raises(ValueError, match="conflicts"):
        genes.translate_gene_ids([], "gene_symbol", "entrez_id", mapper=GeneMapper("hgnc", "mouse"), **kwargs)


@pytest.mark.parametrize("kwargs", [{"organism": 9606}, {"reviewed_only": True}])
def test_protein_mapper_rejects_explicit_conflicts(kwargs):
    with pytest.raises(ValueError, match="conflicts"):
        proteins.translate_protein_ids([], "Gene_Name", "UniProtKB", mapper=ProteinMapper(10090, False), **kwargs)


def test_chemical_mapper_rejects_explicit_backend_conflict():
    with pytest.raises(ValueError, match="conflicts"):
        chem.translate_chemical_ids([], "chembl_id", "cid", mapper=ChemicalMapper("chembl"), database="pubchem")


@pytest.mark.parametrize("function,args,mapper", [
    (genes.translate_gene_ids, ([], "symbol", "gene_id"), ChemicalMapper()),
    (chem.translate_chemical_ids, ([], "name", "cid"), ProteinMapper()),
    (proteins.translate_protein_ids, ([], "Gene_Name", "UniProtKB"), GeneMapper()),
])
def test_wrong_mapper_domain_is_rejected(function, args, mapper):
    with pytest.raises(TypeError, match="mapper must be"):
        function(*args, mapper=mapper)


def test_chembl_to_pubchem_is_unified_and_deduplicated(chemical_services):
    chembl, search, properties = chemical_services
    result = chem.translate_chemical_ids(["CHEMBL25", "CHEMBL25"], "chembl_id", "cid")
    assert result.to_dict("list") == {"chembl_id": ["CHEMBL25", "CHEMBL25"], "cid": [2244, 2244]}
    chembl.assert_called_once_with("molecule", filters={"molecule_chembl_id__in": "CHEMBL25"}, limit=1000)
    search.assert_called_once_with(KEY)
    properties.assert_not_called()


def test_cross_database_multiple_targets_share_properties(chemical_services):
    chembl, _, properties = chemical_services
    result = chem.translate_chemical_ids(
        ["CHEMBL25", "CHEMBL25"], "chembl_id", ["cid", "formula", "chembl_id"], return_dict=True
    )
    assert result == {"CHEMBL25": {"cid": 2244, "formula": "C9H8O4", "chembl_id": "CHEMBL25"}}
    properties.assert_called_once_with(2244, properties=["MolecularFormula", "InChIKey"])
    chembl.assert_called_with(
        "molecule", filters={"molecule_structures__standard_inchi_key__in": KEY}, limit=1000)


@pytest.mark.parametrize("return_dict", [False, True])
def test_chemical_wrappers_keep_legacy_outputs(chemical_services, return_dict):
    forward = chem.translate_chembl_to_pubchem(["CHEMBL25", "CHEMBL25"], return_dict)
    reverse = chem.translate_pubchem_to_chembl(["2244", "2244"], return_dict)
    if return_dict:
        assert forward == {"CHEMBL25": 2244}
        assert reverse == {"2244": "CHEMBL25"}
    else:
        pd.testing.assert_frame_equal(forward, plain_strings(pd.DataFrame({"chembl_id": ["CHEMBL25"] * 2, "pubchem_cid": [2244] * 2})))
        pd.testing.assert_frame_equal(reverse, plain_strings(pd.DataFrame({"pubchem_cid": ["2244"] * 2, "chembl_id": ["CHEMBL25"] * 2})))


@pytest.mark.parametrize("wrapper,columns", [
    (chem.translate_chembl_to_pubchem, ["chembl_id", "pubchem_cid"]),
    (chem.translate_pubchem_to_chembl, ["pubchem_cid", "chembl_id"]),
])
def test_chemical_wrapper_empty_schema(wrapper, columns, chemical_services):
    assert list(wrapper([]).columns) == columns
    assert wrapper([], True) == {}
    for service in chemical_services:
        service.assert_not_called()


def test_unified_reverse_mapping_rejects_wrong_structure(chemical_services):
    chemical_services[0].return_value = SimpleNamespace(results=[{
        "molecule_chembl_id": "CHEMBL_WRONG", "molecule_structures": {"standard_inchi_key": "WRONG"},
    }])
    assert chem.translate_chemical_ids([2244], "cid", "chembl_id", True) == {2244: None}


def test_missing_chembl_structure_is_not_a_cid(chemical_services):
    chemical_services[0].return_value = SimpleNamespace(results=[{
        "cross_references": [{"xref_src": "PubChem", "xref_id": "123"}], "molecule_structures": None,
    }])
    assert chem.translate_chemical_ids(["CHEMBL25"], "chembl_id", "cid", True) == {"CHEMBL25": None}
    chemical_services[1].assert_not_called()


@pytest.mark.parametrize("module,ids,source,target,native_source,native_target", [
    (chem, ["cpd:C00022"], "kegg_compound", "pubchem_sid", "compound", "pubchem"),
    (genes, ["hsa:7157"], "kegg_gene", "entrez_id", "hsa", "ncbi-geneid"),
])
def test_kegg_main_and_legacy_share_conversion(module, ids, source, target, native_source, native_target, monkeypatch):
    expected = plain_strings(pd.DataFrame({"source_id": ids, "target_id": [native_target + ":123"]}))
    convert = Mock(return_value=SimpleNamespace(as_dataframe=lambda: expected.copy()))
    monkeypatch.setattr(module, "kegg_conv", convert)
    main = module.translate_chemical_ids if module is chem else module.translate_gene_ids
    legacy = module.translate_chemical_ids_kegg if module is chem else module.translate_gene_ids_kegg
    pd.testing.assert_frame_equal(main(ids, source, target, database="kegg"), expected)
    pd.testing.assert_frame_equal(legacy(ids, native_source, native_target), expected)
    convert.assert_called_with(target_db=native_target, source=ids)
    convert.reset_mock()
    empty = main([], source, target, database="kegg")
    assert list(empty.columns) == ["source_id", "target_id"]
    assert empty.empty
    convert.assert_not_called()
    main([], source, target, database="kegg", bulk=True)
    convert.assert_called_once_with(target_db=native_target, source=native_source)
    convert.reset_mock()
    legacy([], native_source, native_target)
    convert.assert_called_once_with(target_db=native_target, source=native_source)


def test_kegg_scalar_dict_selects_first_hit_without_dropping_dataframe_rows(monkeypatch):
    frame = pd.DataFrame({"source_id": ["cpd:C00022"] * 2, "target_id": ["pubchem:1", "pubchem:2"]})
    monkeypatch.setattr(chem, "kegg_conv", Mock(return_value=SimpleNamespace(as_dataframe=lambda: frame)))
    assert chem.translate_chemical_ids(["cpd:C00022"], "kegg_compound", "pubchem_sid", True) == {"cpd:C00022": "pubchem:1"}
    assert len(chem.translate_chemical_ids(["cpd:C00022"], "kegg_compound", "pubchem_sid")) == 2


@pytest.mark.parametrize("source,target", [("kegg_compound", "cid"), ("cid", "kegg_compound"), ("chembl_id", "pubchem_sid")])
def test_kegg_never_confuses_cid_with_sid(source, target, monkeypatch):
    convert = Mock()
    monkeypatch.setattr(chem, "kegg_conv", convert)
    with pytest.raises(ValueError, match="Unsupported KEGG"):
        chem.translate_chemical_ids(["123"], source, target, database="kegg")
    convert.assert_not_called()


@pytest.mark.parametrize("database", ["pubchem", "unknown"])
def test_explicit_chemical_backend_does_not_silently_fallback(database, chemical_services):
    with pytest.raises(ValueError):
        chem.translate_chemical_ids(["CHEMBL25"], "chembl_id", "cid", database=database)
    for service in chemical_services:
        service.assert_not_called()


def test_gene_kegg_enum_and_mouse_mapper(monkeypatch):
    frame = plain_strings(pd.DataFrame({"source_id": ["mmu:22059"], "target_id": ["ncbi-geneid:22059"]}))
    convert = Mock(return_value=SimpleNamespace(as_dataframe=lambda: frame))
    monkeypatch.setattr(genes, "kegg_conv", convert)
    mapper = GeneMapper(TranslationDatabase.KEGG, "mouse")
    pd.testing.assert_frame_equal(genes.translate_gene_ids(["mmu:22059"], "kegg_gene", "entrez_id", mapper=mapper), frame)
    assert mapper.map(["mmu:22059"], "kegg_gene", "entrez_id", True) == {"mmu:22059": "ncbi-geneid:22059"}


def test_invalid_gene_kegg_pair_is_rejected_before_request(monkeypatch):
    convert = Mock()
    monkeypatch.setattr(genes, "kegg_conv", convert)
    with pytest.raises(ValueError, match="requires an organism"):
        genes.translate_gene_ids(["TP53"], "gene_symbol", "entrez_id", database="kegg")
    convert.assert_not_called()


def test_protein_mapper_and_gene_wrapper_preserve_review_filter(monkeypatch):
    fetch = Mock(return_value={"Trp53": "P02340"})
    monkeypatch.setattr(proteins, "gene_to_uniprot", fetch)
    mapper = ProteinMapper(organism=10090, reviewed_only=False)
    assert proteins.translate_protein_ids(["Trp53"], "Gene_Name", "UniProtKB", return_dict=True, mapper=mapper) == {"Trp53": "P02340"}
    fetch.assert_called_with(["Trp53"], organism=10090, reviewed_only=False)
    assert proteins.translate_gene_to_uniprot(["Trp53"], 10090, False) == {"Trp53": "P02340"}
    fetch.assert_called_with(["Trp53"], organism=10090, reviewed_only=False)


@pytest.mark.parametrize("wrapper,target,column,all_matches", [
    (proteins.translate_uniprot_to_pdb, "PDB", "pdb_id", True),
    (proteins.translate_uniprot_to_refseq, "RefSeq_Protein", "refseq_id", True),
    (proteins.translate_uniprot_to_ensembl, "Ensembl", "ensembl_id", False),
])
def test_protein_wrappers_keep_scalar_list_and_dataframe_contracts(wrapper, target, column, all_matches, monkeypatch):
    mapping = {"P04637": ["first", "second"], "missing": []}
    fetch = Mock(return_value=mapping)
    monkeypatch.setattr(proteins, "uniprot_map_ids", fetch)
    expected = mapping if all_matches else {"P04637": "first", "missing": None}
    assert wrapper(["P04637", "missing"]) == expected
    frame = wrapper(["P04637", "missing"], False)
    assert list(frame.columns) == ["uniprot_accession", column]
    assert frame[column].tolist() == (["first", "second", None] if all_matches else ["first", None])
    assert proteins.translate_protein_ids(["P04637", "missing"], "UniProtKB_AC-ID", target, return_dict=True, all_matches=all_matches) == expected
    fetch.assert_called_with(["P04637", "missing"], from_db="UniProtKB_AC-ID", to_db=target)


def test_multitarget_protein_all_matches(monkeypatch):
    fetch = Mock(return_value={"P04637": ["first", "second"]})
    monkeypatch.setattr(proteins, "uniprot_map_ids", fetch)
    assert proteins.translate_protein_ids(["P04637"], "UniProtKB_AC-ID", ["PDB", "RefSeq_Protein"], return_dict=True, all_matches=True) == {
        "P04637": {"PDB": ["first", "second"], "RefSeq_Protein": ["first", "second"]},
    }


def test_default_taxon_mapper_uses_online_ncbi_without_taxdump_download(monkeypatch):
    fetcher = Mock(spec=["taxonomy_name_to_id", "download_taxdump"])
    fetcher.taxonomy_name_to_id.return_value = {"Escherichia coli": 562}
    constructor = Mock(return_value=fetcher)
    monkeypatch.setattr("biodbs.fetch.NCBI.NCBI_Fetcher", constructor)
    result = translate.translate_taxon_names(["Escherichia coli"])
    assert result.loc[0, "hub_taxid"] == 562
    assert result.loc[0, "match_type"] == "ncbi"
    fetcher.download_taxdump.assert_not_called()


def test_reverse_chemical_properties_are_batched_and_matched_by_cid(monkeypatch):
    properties = Mock(return_value=SimpleNamespace(results=[
        {"CID": 3672, "InChIKey": "KEY2"}, {"CID": 2244, "InChIKey": "KEY1"},
    ]))
    chembl = Mock(return_value=SimpleNamespace(results=[
        {"molecule_chembl_id": "CHEMBL521", "molecule_structures": {"standard_inchi_key": "KEY2"}},
        {"molecule_chembl_id": "CHEMBL25", "molecule_structures": {"standard_inchi_key": "KEY1"}},
    ]))
    monkeypatch.setattr(chem, "pubchem_get_properties", properties)
    monkeypatch.setattr(chem.ChEMBL_Fetcher, "get", chembl)
    result = chem.translate_pubchem_to_chembl([2244, 3672, 2244])
    assert result["chembl_id"].tolist() == ["CHEMBL25", "CHEMBL521", "CHEMBL25"]
    properties.assert_called_once_with([2244, 3672], properties=["InChIKey"])
    chembl.assert_called_once()


def test_reverse_chemical_outage_does_not_fan_out_retries(monkeypatch):
    from biodbs.exceptions import APIServerError

    properties = Mock(side_effect=APIServerError("PubChem unavailable", status_code=503))
    search = Mock()
    monkeypatch.setattr(chem, "pubchem_get_properties", properties)
    monkeypatch.setattr(chem.ChEMBL_Fetcher, "get", search)
    assert chem.translate_pubchem_to_chembl([2244, 3672], True) == {2244: None, 3672: None}
    properties.assert_called_once()
    search.assert_not_called()


@pytest.mark.parametrize("module,source,target", [
    (chem, "kegg_compound", ["pubchem_sid", "chebi"]),
    (genes, "kegg_gene", ["entrez_id", "uniprot_id"]),
])
def test_kegg_multiple_targets_are_rejected_before_request(module, source, target, monkeypatch):
    convert = Mock()
    monkeypatch.setattr(module, "kegg_conv", convert)
    main = module.translate_chemical_ids if module is chem else module.translate_gene_ids
    with pytest.raises(ValueError, match="single target"):
        main([], source, target, database="kegg", bulk=True)
    convert.assert_not_called()


@pytest.mark.parametrize("module,args", [
    (chem, ([], "name", "cid")), (genes, ([], "gene_symbol", "entrez_id")),
])
def test_bulk_conversion_requires_kegg_backend(module, args):
    main = module.translate_chemical_ids if module is chem else module.translate_gene_ids
    with pytest.raises(ValueError, match="only supported by KEGG"):
        main(*args, bulk=True)


def test_all_matches_does_not_change_multitarget_dataframe_contract(monkeypatch):
    monkeypatch.setattr(proteins, "uniprot_map_ids", Mock(return_value={"P04637": ["first", "second"]}))
    args = (["P04637"], "UniProtKB_AC-ID", ["PDB", "RefSeq_Protein"])
    pd.testing.assert_frame_equal(
        proteins.translate_protein_ids(*args),
        proteins.translate_protein_ids(*args, all_matches=True),
    )


@pytest.mark.parametrize("module,ids,source,target,sent,hit", [
    (chem, ["C00022"], "kegg_compound", "pubchem_sid", ["cpd:C00022"], "pubchem:3324"),
    (chem, ["3324"], "pubchem_sid", "kegg_compound", ["pubchem:3324"], "cpd:C00022"),
    (genes, ["7157"], "entrez_id", "kegg_gene", ["ncbi-geneid:7157"], "hsa:7157"),
    (genes, ["7157"], "kegg_gene", "entrez_id", ["hsa:7157"], "ncbi-geneid:7157"),
    (genes, ["uniprot:P04637"], "uniprot_id", "kegg_gene", ["up:P04637"], "hsa:7157"),
    (genes, ["P04637", "up:P04637"], "uniprot_id", "kegg_gene", ["up:P04637"], "hsa:7157"),
])
def test_kegg_accepts_plain_ids_and_keys_results_by_caller_input(module, ids, source, target, sent, hit, monkeypatch):
    frame = pd.DataFrame({"source_id": sent, "target_id": [hit]})
    convert = Mock(return_value=SimpleNamespace(as_dataframe=lambda: frame))
    monkeypatch.setattr(module, "kegg_conv", convert)
    main = module.translate_chemical_ids if module is chem else module.translate_gene_ids

    assert main(ids, source, target, database="kegg", return_dict=True) == dict.fromkeys(ids, hit)
    assert convert.call_args.kwargs["source"] == sent


@pytest.mark.parametrize("call", [
    lambda: genes.translate_gene_ids("TP53", "gene_symbol", "entrez_id"),
    lambda: genes.translate_gene_ids_kegg("hsa:7157", "hsa", "ncbi-geneid"),
    lambda: chem.translate_chemical_ids("aspirin", "name", "cid"),
    lambda: chem.translate_chemical_ids_kegg("cpd:C00022", "compound", "pubchem"),
    lambda: chem.translate_chembl_to_pubchem("CHEMBL25"),
    lambda: proteins.translate_protein_ids("P04637", "uniprot_id", "entrez_id"),
    lambda: proteins.translate_uniprot_to_gene("P04637"),
])
def test_a_single_string_is_rejected_instead_of_searched_letter_by_letter(call):
    with pytest.raises(TypeError, match=r"must be a list, such as \['"):
        call()


@pytest.mark.parametrize("ids", [("TP53",), pd.Series(["TP53"]), iter(["TP53"])])
def test_any_other_collection_of_ids_is_accepted(ids, monkeypatch):
    monkeypatch.setattr(genes, "_translate_via_ncbi", lambda ids, *args: dict.fromkeys(ids, "7157"))
    assert genes.translate_gene_ids(ids, "gene_symbol", "entrez_id", return_dict=True) == {"TP53": "7157"}


@pytest.mark.parametrize("return_dict", [True, False])
@pytest.mark.parametrize("database", ["ncbi", "uniprot"])
def test_ids_missing_from_the_result_are_named_once(database, return_dict, monkeypatch):
    def ncbi(ids, from_type, to_type, species, as_dict):
        return {"TP53": "7157"} if as_dict else pd.DataFrame({from_type: ["TP53"], to_type: ["7157"]})

    monkeypatch.setattr(genes, "_translate_via_ncbi", ncbi)
    monkeypatch.setattr(proteins, "gene_to_uniprot", Mock(return_value={"TP53": "P04637"}))
    with pytest.warns(UserWarning) as caught:
        genes.translate_gene_ids(["TP53", "NOPE1", "NOPE1"], "gene_symbol", "uniprot_id",
                                 database=database, return_dict=return_dict)
    assert [str(w.message) for w in caught] == ["No result for 1 of 2 IDs: NOPE1"]
    assert caught[0].filename == __file__


def test_long_lists_of_missing_ids_are_shortened(monkeypatch):
    monkeypatch.setattr(proteins, "gene_to_uniprot", Mock(return_value={}))
    with pytest.warns(UserWarning, match=r"^No result for 7 of 7 IDs: G0, G1, G2, G3, G4, \.\.\.$"):
        proteins.translate_protein_ids([f"G{i}" for i in range(7)], "gene_symbol", "uniprot_id")


@pytest.mark.filterwarnings("error")
@pytest.mark.parametrize("ids,frame_ids", [
    (["TP53"], ["TP53"]), (["tp53"], ["TP53"]), ([7157], ["7157"]), (["7157"], ["hsa:7157"]),
    (["uniprot:P04637"], ["up:P04637"]), ([], []),
])
def test_ids_that_only_differ_in_case_type_or_prefix_are_not_missing(ids, frame_ids, monkeypatch):
    monkeypatch.setattr(genes, "_translate_via_ncbi", lambda *args: pd.DataFrame({"from": frame_ids, "to": frame_ids}))
    genes.translate_gene_ids(ids, "gene_symbol", "entrez_id")


@pytest.mark.filterwarnings("error")
@pytest.mark.parametrize("to_type", ["name", ["cid", "name"]])
def test_source_column_replaced_by_the_target_is_not_mistaken_for_missing_ids(to_type, monkeypatch):
    monkeypatch.setattr(chem, "pubchem_search_by_name", lambda name: SimpleNamespace(get_cids=lambda: [2244]))
    monkeypatch.setattr(chem, "pubchem_get_properties", lambda *args, **kwargs: SimpleNamespace(
        results=[{"CID": 2244, "IUPACName": "2-acetyloxybenzoic acid"}]))
    assert chem.translate_chemical_ids(["aspirin"], "name", to_type)["name"].tolist() == ["2-acetyloxybenzoic acid"]


@pytest.mark.filterwarnings("error")
def test_unmatched_ids_that_stay_visible_as_rows_need_no_warning(monkeypatch):
    monkeypatch.setattr(proteins, "uniprot_map_ids", Mock(return_value={"P04637": ["7157"]}))
    frame = proteins.translate_protein_ids(["P04637", "NOPE"], "uniprot_id", ["entrez_id", "pdb_id"])
    assert frame["from"].tolist() == ["P04637", "NOPE"]


@pytest.mark.parametrize("universal,native", [
    ("entrez_id", "GeneID"), ("ensembl_gene_id", "Ensembl"), ("ensembl_transcript_id", "Ensembl_Transcript"),
    ("ensembl_protein_id", "Ensembl_Protein"), ("hgnc_id", "HGNC"), ("refseq_mrna", "RefSeq_Nucleotide"),
    ("refseq_protein", "RefSeq_Protein"), ("pdb_id", "PDB"), ("gene_symbol", "Gene_Name"),
    ("hgnc_symbol", "Gene_Name"), (translate.GeneIDType.ENTREZ_ID, "GeneID"), ("STRING", "STRING"),
])
def test_protein_translator_understands_universal_type_names(universal, native, monkeypatch):
    fetch = Mock(return_value={"P04637": ["hit"]})
    monkeypatch.setattr(proteins, "uniprot_map_ids", fetch)
    monkeypatch.setattr(proteins, "uniprot_to_gene", lambda ids: {"P04637": "hit"})
    assert proteins.translate_protein_ids(["P04637"], "uniprot_id", universal, return_dict=True) == {"P04637": "hit"}
    if native != "Gene_Name":
        fetch.assert_called_once_with(["P04637"], from_db="UniProtKB_AC-ID", to_db=native)
    frame = proteins.translate_protein_ids(["P04637"], "uniprot_id", [universal])
    assert list(frame.columns) == ["from", native]


@pytest.mark.parametrize("source,native", [("entrez_id", "GeneID"), ("ensembl_gene_id", "Ensembl"), ("pdb_id", "PDB")])
def test_protein_translator_goes_through_uniprot_between_two_other_databases(source, native, monkeypatch):
    """UniProt's service rejects direct Ensembl -> RefSeq, although it knows both."""
    replies = {(native, "UniProtKB"): {"X1": ["P04637"]},
               ("UniProtKB_AC-ID", "RefSeq_Protein"): {"P04637": ["NP_000537.3"]}}
    monkeypatch.setattr(proteins, "uniprot_map_ids", lambda ids, from_db, to_db: replies[from_db, to_db])
    assert proteins.translate_protein_ids(["X1"], source, "refseq_protein", return_dict=True) == {"X1": "NP_000537.3"}


def test_native_uniprot_dataset_conversions_stay_direct(monkeypatch):
    fetch = Mock(return_value={"ENSG00000141510": ["P04637"]})
    monkeypatch.setattr(proteins, "uniprot_map_ids", fetch)
    proteins.translate_protein_ids(["ENSG00000141510"], "Ensembl", "UniProtKB-Swiss-Prot")
    fetch.assert_called_once_with(["ENSG00000141510"], from_db="Ensembl", to_db="UniProtKB-Swiss-Prot")


@pytest.mark.parametrize("translate_ids,backend,types", [
    (proteins.translate_protein_ids, (proteins, "uniprot_map_ids"), ("uniprot_id", ["entrez_id", "pdb_id"])),
    (genes.translate_gene_ids, (genes, "_translate_via_ncbi"), ("gene_symbol", ["entrez_id", "uniprot_id"])),
])
def test_a_target_type_that_fails_is_reported_not_just_left_empty(translate_ids, backend, types, monkeypatch):
    monkeypatch.setattr(*backend, Mock(side_effect=[{"X1": ["7157"]}, ValueError("service said no")]))
    with pytest.warns(UserWarning, match=r"^Translation to \w+ failed, so it is empty for every ID: service said no$"):
        frame = translate_ids(["X1"], *types)
    assert frame.iloc[0].notna().tolist() == [True, True, False]
