import pytest

from biodbs.exceptions import APIError
from biodbs.fetch.NCBI import NCBI_Fetcher, ncbi_taxonomy_name_to_id
from biodbs.translate import translate_taxon_names


class _Resp:
    status_code = 200

    def __init__(self, idlist):
        self._idlist = idlist

    def json(self):
        return {"esearchresult": {"idlist": self._idlist}}


class _ErrorResp:
    """Fake response with a non-200 status, shaped for raise_for_status."""

    status_code = 500
    text = "Internal Server Error"
    headers = {}

    def json(self):
        return {}


def test_taxonomy_name_to_id_maps_resolved_names(monkeypatch):
    calls = []

    def fake_request(url=None, method="GET", params=None, **kwargs):
        calls.append(params["term"])
        idlist = ["562"] if "Escherichia coli" in params["term"] else []
        return _Resp(idlist)

    monkeypatch.setattr("biodbs.fetch.NCBI.ncbi_fetcher.request_with_retry", fake_request)

    result = NCBI_Fetcher().taxonomy_name_to_id(["Escherichia coli", "Not A Taxon"])

    assert result == {"Escherichia coli": 562}
    assert any("Escherichia coli" in term for term in calls)


def test_taxonomy_name_to_id_raises_on_non_200(monkeypatch):
    def fake_request(url=None, method="GET", params=None, **kwargs):
        return _ErrorResp()

    monkeypatch.setattr("biodbs.fetch.NCBI.ncbi_fetcher.request_with_retry", fake_request)

    with pytest.raises(APIError):
        NCBI_Fetcher().taxonomy_name_to_id(["Escherichia coli"])


def test_taxonomy_name_to_id_includes_api_key_param(monkeypatch):
    captured_params = []

    def fake_request(url=None, method="GET", params=None, **kwargs):
        captured_params.append(params)
        return _Resp(["562"])

    monkeypatch.setattr("biodbs.fetch.NCBI.ncbi_fetcher.request_with_retry", fake_request)

    NCBI_Fetcher(api_key="KEY").taxonomy_name_to_id(["Escherichia coli"])
    assert captured_params[-1]["api_key"] == "KEY"

    captured_params.clear()
    # NCBI_APIConfig falls back to os.environ["NCBI_API_KEY"]; clear it so the
    # no-key assertion is hermetic regardless of the developer/CI environment.
    monkeypatch.delenv("NCBI_API_KEY", raising=False)
    NCBI_Fetcher().taxonomy_name_to_id(["Escherichia coli"])
    assert "api_key" not in captured_params[-1]


def test_taxonomy_names_are_quoted_so_brackets_are_not_field_tags(monkeypatch):
    terms = []
    monkeypatch.setattr(
        "biodbs.fetch.NCBI.ncbi_fetcher.request_with_retry",
        lambda params=None, **kwargs: terms.append(params["term"]) or _Resp(["29347"]),
    )

    result = NCBI_Fetcher().taxonomy_name_to_id(["[Clostridium] scindens"])

    assert result == {"[Clostridium] scindens": 29347}
    assert terms == ['"[Clostridium] scindens"[Scientific Name]']


def test_ambiguous_taxonomy_name_is_omitted_with_a_warning(monkeypatch):
    monkeypatch.setattr(
        "biodbs.fetch.NCBI.ncbi_fetcher.request_with_retry",
        lambda params=None, **kwargs: _Resp(["55087", "1386"] if "Bacillus" in params["term"] else ["562"]),
    )
    fetcher = NCBI_Fetcher()

    with pytest.warns(UserWarning, match="Bacillus.*55087.*1386"):
        assert fetcher.taxonomy_name_to_id(["Bacillus", "Escherichia coli"]) == {"Escherichia coli": 562}
    assert fetcher.taxonomy_name_candidates(["Bacillus"]) == {"Bacillus": [55087, 1386]}


@pytest.mark.parametrize("within,clause", [
    ("Bacteria", '"Bacteria"[Subtree]'), (2, "txid2[Subtree]"), ("2", "txid2[Subtree]"),
])
def test_within_limits_the_search_to_a_parent_taxon(within, clause, monkeypatch):
    terms = []
    monkeypatch.setattr(
        "biodbs.fetch.NCBI.ncbi_fetcher.request_with_retry",
        lambda params=None, **kwargs: terms.append(params["term"]) or _Resp(["1386"]),
    )
    assert NCBI_Fetcher().taxonomy_name_to_id(["Bacillus"], within=within) == {"Bacillus": 1386}
    assert ncbi_taxonomy_name_to_id(["Bacillus"], within=within) == {"Bacillus": 1386}
    assert translate_taxon_names(["Bacillus"], within=within).loc[0, "hub_taxid"] == 1386
    assert set(terms) == {f'"Bacillus"[Scientific Name] AND {clause}'}


@pytest.mark.parametrize("within,reply", [
    ("Bakteria", {"warninglist": {"quotedphrasesnotfound": ['"Bakteria"[Subtree]']}}),
    (999999999, {"errorlist": {"phrasesnotfound": ["txid999999999[Subtree]"]}}),
])
def test_unknown_parent_taxon_is_an_error_not_an_empty_result(within, reply, monkeypatch):
    response = _Resp([])
    response.json = lambda: {"esearchresult": {"idlist": [], **reply}}
    monkeypatch.setattr("biodbs.fetch.NCBI.ncbi_fetcher.request_with_retry", lambda **kwargs: response)
    with pytest.raises(ValueError, match=f"Unknown parent taxon: .?{within}"):
        NCBI_Fetcher().taxonomy_name_candidates(["Bacillus"], within=within)


def test_name_outside_the_parent_taxon_is_simply_not_found(monkeypatch):
    response = _Resp([])
    response.json = lambda: {"esearchresult": {"idlist": [], "warninglist": {
        "quotedphrasesnotfound": ['"Nosuchname"[Scientific Name]']}}}
    monkeypatch.setattr("biodbs.fetch.NCBI.ncbi_fetcher.request_with_retry", lambda **kwargs: response)
    assert NCBI_Fetcher().taxonomy_name_candidates(["Nosuchname"], within="Bacteria") == {}
