"""Ensembl caches GET responses by Content-Type, so Accept alone can return another format."""

from types import SimpleNamespace

import pytest

from biodbs.fetch.ensembl.ensembl_fetcher import Ensembl_Fetcher


@pytest.fixture
def sent(monkeypatch):
    seen = []

    def record(url, headers=None, **kwargs):
        seen.append(headers)
        return SimpleNamespace(status_code=200, text=">seq\nATG", json=lambda: {"seq": "ATG"})

    monkeypatch.setattr(
        "biodbs.fetch.ensembl.ensembl_fetcher.get_http_session",
        lambda: SimpleNamespace(get=record, post=record),
    )
    return seen


@pytest.mark.parametrize("fmt,mime", [("fasta", "text/x-fasta"), ("json", "application/json")])
def test_get_requests_name_the_format_in_both_headers(sent, fmt, mime):
    Ensembl_Fetcher().get_sequence("ENST00000269305", sequence_type="cds", format=fmt)
    assert sent == [{"Accept": mime, "Content-Type": mime}]


def test_post_content_type_still_describes_the_json_body(sent):
    Ensembl_Fetcher()._make_request("https://x", {}, True, {"ids": ["ENST1"]}, "fasta")
    assert sent == [{"Accept": "text/x-fasta", "Content-Type": "application/json"}]
