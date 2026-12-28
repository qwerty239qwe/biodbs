"""Live GBIF backbone tests (network required)."""

import pytest

from biodbs.fetch.GBIF import GBIF_Fetcher

pytestmark = pytest.mark.integration


def test_match_escherichia_coli_live():
    match = GBIF_Fetcher().match_name("Escherichia coli")
    assert match.canonical_name == "Escherichia coli"
    assert match.rank == "SPECIES"
    # GBIF has moved this name between ACCEPTED and DOUBTFUL; both are usable matches.
    assert match.status in {"ACCEPTED", "DOUBTFUL"}
    assert match.match_type == "EXACT"
    assert isinstance(match.usage_key, int)


def test_synonym_reports_accepted_name_live():
    match = GBIF_Fetcher().match_name("Felis concolor")
    assert match.is_synonym is True
    assert match.accepted_name == "Puma concolor"
