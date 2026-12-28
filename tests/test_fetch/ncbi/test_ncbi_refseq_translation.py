"""RefSeq translation needs NCBI product reports; gene dataset reports carry no transcripts."""

import pytest

from biodbs.fetch.NCBI import NCBI_Fetcher
from biodbs.translate import translate_gene_ids

# Trimmed from live responses for TP53.
DATASET = {"gene_id": "7157", "symbol": "TP53", "ensembl_gene_ids": ["ENSG00000141510"], "transcript_count": 26}
PRODUCT = {"gene_id": "7157", "symbol": "TP53", "transcripts": [
    {"accession_version": "NM_001126112.3", "protein": {"accession_version": "NP_001119584.1"}},
    {"accession_version": "NM_000546.6", "protein": {"accession_version": "NP_000537.3"},
     "select_category": "MANE_SELECT"},
]}


@pytest.fixture(autouse=True)
def api(monkeypatch):
    endpoints = []

    def fake(self, endpoint, params=None, **kwargs):
        endpoints.append(endpoint)
        report = {"product": PRODUCT} if endpoint.endswith("product_report") else {"gene": DATASET}
        return {"reports": [report]}

    monkeypatch.setattr(NCBI_Fetcher, "_make_request", fake)
    return endpoints


@pytest.mark.parametrize("source,value", [("gene_symbol", "TP53"), ("entrez_id", "7157")])
@pytest.mark.parametrize("target,expected", [("refseq_mrna", "NM_000546.6"), ("refseq_protein", "NP_000537.3")])
def test_gene_to_refseq_returns_the_representative_product(source, value, target, expected):
    assert translate_gene_ids([value], source, target, return_dict=True) == {value: expected}


def test_transcript_maps_to_its_own_protein():
    assert translate_gene_ids(["NM_001126112"], "refseq_mrna", "refseq_protein", return_dict=True) == {
        "NM_001126112": "NP_001119584.1"
    }


def test_other_targets_keep_using_dataset_reports(api):
    assert translate_gene_ids(["TP53"], "gene_symbol", "ensembl_gene_id", return_dict=True) == {
        "TP53": "ENSG00000141510"
    }
    assert api == ["gene/symbol/TP53/taxon/human/dataset_report"]
