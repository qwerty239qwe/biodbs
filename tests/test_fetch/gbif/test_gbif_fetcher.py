from biodbs.fetch.GBIF.gbif_fetcher import GBIF_Fetcher


class DummyResponse:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload
        self.headers = {"content-type": "application/json"}

    def json(self):
        return self._payload


ECOLI = {
    "usageKey": 11286021,
    "canonicalName": "Escherichia coli",
    "rank": "SPECIES",
    "status": "ACCEPTED",
    "matchType": "EXACT",
    "confidence": 98,
    "synonym": False,
}


def test_match_name_parses_backbone_fields(monkeypatch):
    monkeypatch.setattr(
        "biodbs.fetch.GBIF.gbif_fetcher.request_with_retry",
        lambda url, **kwargs: DummyResponse(ECOLI),
    )

    match = GBIF_Fetcher().match_name("Escherichia coli")

    assert match.query == "Escherichia coli"
    assert match.usage_key == 11286021
    assert match.canonical_name == "Escherichia coli"
    assert match.rank == "SPECIES"
    assert match.status == "ACCEPTED"
    assert match.match_type == "EXACT"
    assert match.is_synonym is False


def test_match_name_handles_no_match(monkeypatch):
    monkeypatch.setattr(
        "biodbs.fetch.GBIF.gbif_fetcher.request_with_retry",
        lambda url, **kwargs: DummyResponse({"matchType": "NONE", "confidence": 0, "synonym": False}),
    )

    match = GBIF_Fetcher().match_name("Nonexistent taxon")

    assert match.match_type == "NONE"
    assert match.usage_key is None
    assert match.canonical_name is None


def test_match_names_returns_list(monkeypatch):
    monkeypatch.setattr(
        "biodbs.fetch.GBIF.gbif_fetcher.request_with_retry",
        lambda url, **kwargs: DummyResponse(ECOLI),
    )

    data = GBIF_Fetcher().match_names(["Escherichia coli", "Escherichia coli"])

    assert len(data) == 2
    assert data["Escherichia coli"].canonical_name == "Escherichia coli"


# Shape returned by the live API: there is no "synonym" key any more.
FELIS = {
    "usageKey": 2435104, "acceptedUsageKey": 2435099, "canonicalName": "Felis concolor",
    "rank": "SPECIES", "status": "SYNONYM", "matchType": "EXACT", "confidence": 98,
    "genus": "Puma", "genusKey": 2435098, "species": "Puma concolor", "speciesKey": 2435099,
}


def test_synonym_reports_accepted_name_without_an_extra_request(monkeypatch):
    urls = []
    monkeypatch.setattr(
        "biodbs.fetch.GBIF.gbif_fetcher.request_with_retry",
        lambda url, **kwargs: urls.append(url) or DummyResponse(FELIS),
    )

    match = GBIF_Fetcher().match_name("Felis concolor")

    assert match.is_synonym is True
    assert match.canonical_name == "Felis concolor"
    assert match.accepted_name == "Puma concolor"
    assert len(urls) == 1


def test_synonym_of_a_subspecies_looks_up_the_accepted_usage(monkeypatch):
    # The classification only lists the parent species, which is not the accepted name.
    payload = {**FELIS, "acceptedUsageKey": 99}
    accepted = {"key": 99, "canonicalName": "Puma concolor couguar"}
    monkeypatch.setattr(
        "biodbs.fetch.GBIF.gbif_fetcher.request_with_retry",
        lambda url, **kwargs: DummyResponse(accepted if url.endswith("species/99") else payload),
    )

    assert GBIF_Fetcher().match_name("Felis concolor").accepted_name == "Puma concolor couguar"


def test_accepted_match_is_its_own_accepted_name(monkeypatch):
    monkeypatch.setattr(
        "biodbs.fetch.GBIF.gbif_fetcher.request_with_retry",
        lambda url, **kwargs: DummyResponse(ECOLI),
    )

    assert GBIF_Fetcher().match_name("Escherichia coli").accepted_name == "Escherichia coli"
