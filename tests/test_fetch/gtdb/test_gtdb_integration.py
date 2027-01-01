"""Live GTDB checks (network required). Uses the small archaeal metadata table."""

import pytest

from biodbs.fetch.GTDB import GTDB_Fetcher

pytestmark = pytest.mark.integration


def test_archaeal_crosswalk_live():
    crosswalk = GTDB_Fetcher().ncbi_crosswalk("ar53")
    assert len(crosswalk) > 1000
    assert crosswalk["Halalkalicoccus jeotgali"] == 413810
