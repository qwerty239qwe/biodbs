"""One way to name an organism: every service accepts every spelling, under one argument name."""

import inspect
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import biodbs.analysis
import biodbs.fetch
import biodbs.translate
from biodbs import Species
from biodbs._funcs._species import resolve_species
from biodbs.data.uniprot.data import UniProtSearchResult
from biodbs.fetch.EnrichR import funcs as enrichr
from biodbs.fetch.EnrichR.enrichr_fetcher import EnrichR_Fetcher
from biodbs.fetch.KEGG import funcs as kegg
from biodbs.fetch.NCBI import NCBI_Fetcher
from biodbs.fetch.NCBI import funcs as ncbi
from biodbs.fetch.QuickGO import funcs as quickgo
from biodbs.fetch.Reactome import reactome_fetcher
from biodbs.fetch.ensembl.ensembl_fetcher import Ensembl_Fetcher
from biodbs.fetch.uniprot import funcs as uniprot
from biodbs.fetch.uniprot.uniprot_fetcher import UniProt_Fetcher
from biodbs.translate import ProteinMapper, translate_protein_ids

YEAST = ["yeast", "sce", "Saccharomyces cerevisiae", "saccharomyces_cerevisiae", 559292, "559292", Species.YEAST]


@pytest.mark.parametrize("value", YEAST)
def test_resolve_species_accepts_every_spelling(value):
    assert resolve_species(value) is Species.YEAST


def _ensembl(monkeypatch, value):
    request = Mock(return_value=SimpleNamespace(status_code=200, json=lambda: {}))
    monkeypatch.setattr(Ensembl_Fetcher, "_make_request", request)
    biodbs.fetch.ensembl_lookup_symbol(value, "CDC28")
    return request.call_args.args[0].split("/")[-2]


def _ensembl_target(monkeypatch, value):
    request = Mock(return_value=SimpleNamespace(status_code=200, json=lambda: {}))
    monkeypatch.setattr(Ensembl_Fetcher, "_make_request", request)
    biodbs.fetch.ensembl_get_homology_symbol("human", "CDK1", target_species=value)
    return request.call_args.args[1]["target_species"]


def _ncbi(monkeypatch, value, name="taxon"):
    request = Mock(return_value={})
    monkeypatch.setattr(NCBI_Fetcher, "_make_request", request)
    ncbi.ncbi_symbol_to_id(["CDC28"], **{name: value})
    return request.call_args.args[0].split("/")[4]


def _uniprot(monkeypatch, value, name="organism"):
    search = Mock(return_value=SimpleNamespace(entries=[]))
    monkeypatch.setattr(UniProt_Fetcher, "search", search)
    uniprot.uniprot_search_by_gene("CDC28", **{name: value})
    return search.call_args.args[0].split(" AND ")[1]


def _uniprot_translation(monkeypatch, value, name="organism"):
    search = Mock(return_value=UniProtSearchResult({"results": []}))
    monkeypatch.setattr(UniProt_Fetcher, "search", search)
    with pytest.warns(UserWarning, match="No result"):
        translate_protein_ids(["CDC28"], "gene_symbol", "uniprot_id", **{name: value})
    return search.call_args.kwargs["query"].split(" AND ")[1]


def _quickgo(monkeypatch, value, name="taxon_id"):
    fetcher = Mock()
    monkeypatch.setattr(quickgo, "_fetcher", fetcher)
    quickgo.quickgo_search_annotations(**{name: value})
    quickgo.quickgo_search_annotations_all(**{name: value})
    quickgo.quickgo_download_annotations(**{name: value})
    sent = {call.kwargs["taxonId"] for call in [*fetcher.get.call_args_list, *fetcher.get_all.call_args_list]}
    assert len(sent) == 1
    return sent.pop()


def _enrichr(monkeypatch, value, name="organism"):
    monkeypatch.setattr(enrichr, "_fetcher", None)
    monkeypatch.setattr(EnrichR_Fetcher, "get_libraries", lambda self: self._api_config._base_url)
    return enrichr.enrichr_get_libraries(**{name: value}).rsplit("/", 1)[-1]


def _kegg(monkeypatch, value, name="organism"):
    fetcher = Mock()
    monkeypatch.setattr(kegg, "_fetcher", fetcher)
    kegg.kegg_list("pathway", **{name: value})
    return fetcher.get.call_args.kwargs["organism"]


def _reactome(monkeypatch, value):
    post = Mock(return_value=SimpleNamespace(status_code=200, json=lambda: {}))
    monkeypatch.setattr(reactome_fetcher.requests, "post", post)
    biodbs.fetch.reactome_analyze(["CDC28"], species=value)
    return post.call_args.kwargs["params"]["species"]


@pytest.mark.parametrize("value", YEAST)
@pytest.mark.parametrize("service,expected", [
    (_ensembl, "saccharomyces_cerevisiae"),
    (_ensembl_target, "saccharomyces_cerevisiae"),
    (_ncbi, "559292"),
    (_uniprot, "organism_id:559292"),
    (_uniprot_translation, "organism_id:559292"),
    (_quickgo, 559292),
    (_enrichr, "YeastEnrichr"),
    (_kegg, "sce"),
    (_reactome, "Saccharomyces cerevisiae"),
])
def test_each_service_receives_the_spelling_it_understands(service, expected, value, monkeypatch):
    assert service(monkeypatch, value=value) == expected


@pytest.mark.parametrize("service,expected", [
    (_ncbi, "559292"),
    (_uniprot, "organism_id:559292"),
    (_uniprot_translation, "organism_id:559292"),
    (_quickgo, 559292),
    (_enrichr, "YeastEnrichr"),
    (_kegg, "sce"),
])
def test_species_is_accepted_in_place_of_the_native_argument(service, expected, monkeypatch):
    assert service(monkeypatch, value="yeast", name="species") == expected


@pytest.mark.parametrize("service,value,expected", [
    (_ensembl, "canis_lupus_familiaris", "canis_lupus_familiaris"),
    (_ensembl, 9615, "9615"),
    (_ncbi, "dog", "dog"),
    (_ncbi, 9615, "9615"),
    (_uniprot, 9615, "organism_id:9615"),
    (_uniprot, "9615", "organism_id:9615"),
    (_uniprot, "Canis lupus", "organism_name:Canis lupus"),
    (_quickgo, 9615, 9615),
    (_kegg, "eco", "eco"),
    (_reactome, "Canis familiaris", "Canis familiaris"),
])
def test_organisms_outside_species_still_reach_the_service(service, value, expected, monkeypatch):
    assert service(monkeypatch, value=value) == expected


@pytest.mark.parametrize("value,expected", [
    *[(value, "Saccharomyces cerevisiae") for value in YEAST if not str(value).isdigit()],
    (559292, "559292"), ("4932", "4932"), ("human", "Homo sapiens"), ("dog", "dog"),
])
def test_ncbi_taxonomy_and_genomes_use_the_species_not_the_lab_strain(value, expected, monkeypatch):
    request = Mock(return_value={})
    monkeypatch.setattr(NCBI_Fetcher, "_make_request", request)

    NCBI_Fetcher().get_taxonomy([value])
    NCBI_Fetcher().get_genome_by_taxon(value)

    assert [call.args[0].split("/")[2] for call in request.call_args_list] == [expected, expected]


def test_zebrafish_uses_enrichrs_own_name_for_it(monkeypatch):
    assert _enrichr(monkeypatch, "zebrafish") == _enrichr(monkeypatch, "fish") == "FishEnrichr"


def test_every_function_with_an_organism_argument_accepts_species():
    missing = {
        f"{module.__name__}.{name}"
        for module in (biodbs.fetch, biodbs.translate, biodbs.analysis)
        for name in module.__all__
        if callable(function := getattr(module, name)) and not name.endswith("_Fetcher")
        for parameters in [_parameters(function)]
        if parameters & {"organism", "taxon", "taxon_id"} and "species" not in parameters
        and function is not Species
    }
    assert missing == set()


def _parameters(function):
    try:
        return set(inspect.signature(function).parameters)
    except ValueError:
        return set()


def test_protein_mapper_accepts_species_and_compares_organisms_not_spellings():
    assert ProteinMapper(species="mouse").organism == "mouse"
    with pytest.raises(ValueError, match="organism conflicts"):
        translate_protein_ids([], "gene_symbol", "uniprot_id", species="rat", mapper=ProteinMapper(species="mouse"))
    result = translate_protein_ids([], "gene_symbol", "uniprot_id", species=10090, mapper=ProteinMapper(species="mouse"),
                                   return_dict=True)
    assert result == {}
