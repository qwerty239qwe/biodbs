"""Offline tests for UniProt ID mapping."""

from types import SimpleNamespace

import requests

from biodbs.fetch.uniprot import uniprot_fetcher
from biodbs.fetch.uniprot import UniProt_Fetcher
from biodbs.translate import translate_gene_ids

FERRET, MOUSE = "ENSMPUG00000009017", "ENSMUSG00000059552.14"


def respond_with(monkeypatch, pairs):
    results = {"results": [{"from": source, "to": target} for source, target in pairs]}
    replies = {"POST": {"jobId": "job"}, "GET": results}
    monkeypatch.setattr(uniprot_fetcher, "request_with_retry", lambda url, method, **_: SimpleNamespace(
        status_code=200, links={}, json=lambda: replies[method]))
    monkeypatch.setattr(requests, "get", lambda *_, **__: SimpleNamespace(
        status_code=303, headers={"Location": "https://rest.uniprot.org/idmapping/results/job"}))


def test_map_ids_drops_the_ferret_gene_listed_with_a_mouse_gene(monkeypatch):
    respond_with(monkeypatch, [("P02340", FERRET), ("P02340", MOUSE), ("G1", FERRET)])

    mapping = UniProt_Fetcher().map_ids(["P02340", "G1", "missing"], to_db="Ensembl")

    # On its own the ferret ID is kept: the protein may be from a ferret.
    assert mapping == {"P02340": [MOUSE], "G1": [FERRET], "missing": []}


def test_translate_mouse_genes_never_returns_a_ferret_gene(monkeypatch):
    respond_with(monkeypatch, [("P02340", FERRET), ("P02340", MOUSE), ("P1", FERRET)])

    result = translate_gene_ids(["P02340", "P1"], "uniprot_id", "ensembl_gene_id",
                                species="mouse", database="uniprot", return_dict=True)

    assert result == {"P02340": MOUSE, "P1": None}
