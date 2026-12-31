"""Offline tests for UniProt lookups that take many genes or accessions."""

import json
import re

import pytest

from biodbs.data.uniprot.data import UniProtSearchResult
from biodbs.fetch.uniprot import UniProt_Fetcher

# accession, reviewed, primary gene name, other names
ENTRIES = [
    ("Q9HCS4", True, "TCF7L1", ["TCF3"]),  # listed first, although TCF3 is only its old name
    ("P15923", True, "TCF3", ["E2A"]),
    ("Q9BWL3", True, "LTAP1", ["C1orf43"]),
    ("K7PPA8", False, "TCF3", []),
    ("A0A287", False, "NEW1", []),
]


@pytest.fixture
def queries(monkeypatch):
    """Answer searches from ENTRIES, with UniProt's limit on OR conditions."""
    sent = []

    def search(self, query, fields=None, size=25, **_):
        sent.append(query)
        assert query.count(" OR ") < 100, "Too many OR conditions in query. Maximum allowed is 100."
        wanted = {name.casefold() for pair in re.findall(r'gene_exact:"([^"]*)"|accession:(\w+)', query) for name in pair if name}
        found = [
            {"primaryAccession": accession, "genes": [{"geneName": {"value": gene}, "synonyms": [{"value": s} for s in other]}]}
            for accession, reviewed, gene, other in ENTRIES
            if wanted & {name.casefold() for name in (accession, gene, *other)}
            and f"reviewed:{str(not reviewed).lower()}" not in query
        ]
        return UniProtSearchResult({"results": found[:size]}, query=query)

    monkeypatch.setattr(UniProt_Fetcher, "search", search)
    return sent


def test_gene_to_uniprot_prefers_the_gene_with_that_name_over_an_old_name(queries):
    mapping = UniProt_Fetcher().gene_to_uniprot(["tcf3", "C1orf43", "NOPE", 'odd"name'])

    assert mapping == {"tcf3": "P15923", "C1orf43": "Q9BWL3"}


def test_gene_to_uniprot_knows_locus_names_and_entries_for_several_genes(monkeypatch):
    results = [
        {"primaryAccession": "P00546", "genes": [
            {"geneName": {"value": "CDC28"}, "orderedLocusNames": [{"value": "YBR160W"}], "orfNames": [{"value": "YBR1211"}]}]},
        {"primaryAccession": "P62805", "genes": [{"geneName": {"value": "H4C1"}}, {"geneName": {"value": "H4C2"}}]},
    ]
    monkeypatch.setattr(UniProt_Fetcher, "search", lambda self, query, **_: UniProtSearchResult({"results": results}))

    mapping = UniProt_Fetcher().gene_to_uniprot(["YBR160W", "YBR1211", "H4C2"])

    assert mapping == {"YBR160W": "P00546", "YBR1211": "P00546", "H4C2": "P62805"}


def test_gene_to_uniprot_ignores_spaces_around_a_name(queries):
    assert UniProt_Fetcher().gene_to_uniprot([" TCF3 "]) == {" TCF3 ": "P15923"}


def test_gene_to_uniprot_uses_unreviewed_entries_only_when_allowed_and_needed(queries):
    fetcher = UniProt_Fetcher()

    assert fetcher.gene_to_uniprot(["NEW1", "TCF3"]) == {"TCF3": "P15923"}
    assert fetcher.gene_to_uniprot(["NEW1", "TCF3"], reviewed_only=False) == {"NEW1": "A0A287", "TCF3": "P15923"}


def test_many_genes_need_few_requests(queries):
    mapping = UniProt_Fetcher().gene_to_uniprot([f"G{i}" for i in range(249)] + ["TCF3"])

    assert mapping == {"TCF3": "P15923"}
    assert len(queries) == 3


def test_get_entries_accepts_more_accessions_than_one_query_allows(queries, tmp_path):
    entries = UniProt_Fetcher().get_entries(["P15923", *(f"P{i:05}" for i in range(150)), "Q9BWL3"])

    assert [entry.primaryAccession for entry in entries.entries] == ["P15923", "Q9BWL3"]
    assert entries.total_count == 2
    assert len(queries) == 2
    entries.to_json(tmp_path / "entries.json")
    assert len(json.loads((tmp_path / "entries.json").read_text())["results"]) == 2


def test_search_all_saves_every_page(monkeypatch, tmp_path):
    pages = {None: ("P1", "next"), "next": ("P2", None)}
    monkeypatch.setattr(UniProt_Fetcher, "search", lambda self, query, cursor=None, **_: UniProtSearchResult(
        {"results": [{"primaryAccession": pages[cursor][0]}]}, query=query, next_cursor=pages[cursor][1]))

    UniProt_Fetcher().search_all("gene:TP53").to_json(tmp_path / "all.json")

    saved = json.loads((tmp_path / "all.json").read_text())["results"]
    assert [entry["primaryAccession"] for entry in saved] == ["P1", "P2"]
