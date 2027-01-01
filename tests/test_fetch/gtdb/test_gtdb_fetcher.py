"""Offline tests for GTDB fetcher."""

import gzip

import pytest

from biodbs.fetch.GTDB.gtdb_fetcher import GTDB_Fetcher


class DummyResponse:
    def __init__(self, status_code=200, text="", content=b""):
        self.status_code = status_code
        self.text = text
        self.content = content or text.encode()
        self.headers = {}

    def iter_content(self, chunk_size=8192):
        yield self.content


RELEASES = """
<html><body>
<a href="../">Parent Directory</a>
<a href="?C=N;O=D">Name</a>
<a href="/absolute/">Absolute</a>
<a href="latest/">latest/</a>
<a href="release232/">release232/</a>
<a href="misc/">misc/</a>
</body></html>
"""

LATEST = """
<html><body>
<a href="../">Parent Directory</a>
<a href="VERSION.txt">VERSION.txt</a>
<a href="bac120_taxonomy.tsv">bac120_taxonomy.tsv</a>
<a href="bac120_taxonomy.tsv.gz">bac120_taxonomy.tsv.gz</a>
<a href="ar53_metadata.tsv">ar53_metadata.tsv</a>
<a href="bac120_tree.tree">bac120_tree.tree</a>
<a href="bac120_tree.tree.gz">bac120_tree.tree.gz</a>
</body></html>
"""


def test_list_releases_filters_release_dirs(monkeypatch):
    monkeypatch.setattr(
        "biodbs.fetch.GTDB.gtdb_fetcher.request_with_retry",
        lambda url: DummyResponse(text=RELEASES),
    )

    data = GTDB_Fetcher().list_releases()

    assert data.names() == ["latest", "release232"]


def test_list_release_files_preserves_subdirectory_urls(monkeypatch):
    monkeypatch.setattr(
        "biodbs.fetch.GTDB.gtdb_fetcher.request_with_retry",
        lambda url: DummyResponse(text='<a href="genome.tar.gz">genome.tar.gz</a>'),
    )

    data = GTDB_Fetcher().list_release_files("latest", "genomic_files_reps")

    assert data["genome.tar.gz"].url.endswith("/latest/genomic_files_reps/genome.tar.gz")


def test_get_version(monkeypatch):
    monkeypatch.setattr(
        "biodbs.fetch.GTDB.gtdb_fetcher.request_with_retry",
        lambda url: DummyResponse(text="R232\n"),
    )

    data = GTDB_Fetcher().get_version()

    assert data.text == "R232\n"
    assert data.url.endswith("/latest/VERSION.txt")


def test_get_taxonomy_finds_uncompressed_table(monkeypatch):
    def fake_request(url, **kwargs):
        if url.endswith("/latest/"):
            return DummyResponse(text=LATEST)
        return DummyResponse(text="G1\td__Bacteria\nG2\td__Bacteria;p__Bacillota\n")

    monkeypatch.setattr("biodbs.fetch.GTDB.gtdb_fetcher.request_with_retry", fake_request)

    data = GTDB_Fetcher().get_taxonomy("bac120")

    assert data[0] == {"accession": "G1", "classification": "d__Bacteria"}
    assert data[1]["classification"] == "d__Bacteria;p__Bacillota"


def test_download_taxonomy_prefers_compressed(monkeypatch, tmp_path):
    calls = []

    def fake_request(url, stream=False):
        calls.append((url, stream))
        if url.endswith("/latest/"):
            return DummyResponse(text=LATEST)
        return DummyResponse(content=b"abc")

    monkeypatch.setattr("biodbs.fetch.GTDB.gtdb_fetcher.request_with_retry", fake_request)
    monkeypatch.setattr("biodbs.fetch._download.request_with_retry", fake_request)

    path = GTDB_Fetcher().download_taxonomy("bac120", tmp_path)

    assert path == tmp_path / "bac120_taxonomy.tsv.gz"
    assert path.read_bytes() == b"abc"
    assert calls[-1] == ("https://data.gtdb.ecogenomic.org/releases/latest/bac120_taxonomy.tsv.gz", True)


def test_invalid_domain_raises():
    with pytest.raises(ValueError, match="Valid domains"):
        GTDB_Fetcher().get_taxonomy("bad")


def test_download_file_keeps_existing(tmp_path, monkeypatch):
    calls = []

    def fake_request(url, stream=False):
        calls.append((url, stream))
        return DummyResponse(content=b"abc")

    monkeypatch.setattr("biodbs.fetch._download.request_with_retry", fake_request)
    fetcher = GTDB_Fetcher()

    path = fetcher.download_file("latest/VERSION.txt", tmp_path)

    assert path.read_bytes() == b"abc"
    assert fetcher.download_file("latest/VERSION.txt", tmp_path) == path
    assert calls == [("https://data.gtdb.ecogenomic.org/releases/latest/VERSION.txt", True)]


# Current releases publish metadata only as .tsv.gz.
CURRENT_LISTING = """
<a href="ar53_metadata.tsv.gz">ar53_metadata.tsv.gz</a>
<a href="bac120_metadata.tsv.gz">bac120_metadata.tsv.gz</a>
<a href="bac120_taxonomy.tsv">bac120_taxonomy.tsv</a>
"""


@pytest.fixture
def gzipped_metadata(monkeypatch):
    def publish(*rows):
        table = "\n".join("\t".join(row) for row in rows) + "\n"

        def fake(url, **kwargs):
            if url.endswith("/"):
                return DummyResponse(text=CURRENT_LISTING)
            assert url.endswith("bac120_metadata.tsv.gz")
            return DummyResponse(text="not text", content=gzip.compress(table.encode()))

        monkeypatch.setattr("biodbs.fetch.GTDB.gtdb_fetcher.request_with_retry", fake)
        monkeypatch.setattr("biodbs.fetch._download.request_with_retry", fake)

    return publish


def test_get_metadata_reads_gzipped_table(gzipped_metadata):
    gzipped_metadata(("accession", "ncbi_taxid"), ("GB_1", "562"))
    assert GTDB_Fetcher().get_metadata().rows == [{"accession": "GB_1", "ncbi_taxid": "562"}]


def test_download_metadata_finds_gzipped_file(gzipped_metadata, tmp_path):
    gzipped_metadata(("accession",), ("GB_1",))
    path = GTDB_Fetcher().download_metadata("bac120", tmp_path)
    assert path.name == "bac120_metadata.tsv.gz"
    assert gzip.decompress(path.read_bytes()) == b"accession\nGB_1\n"


def test_ncbi_crosswalk_maps_species_to_majority_species_taxid(gzipped_metadata):
    gzipped_metadata(
        ("accession", "gtdb_taxonomy", "ncbi_species_taxid", "ncbi_taxid"),
        ("1", "d__Bacteria;s__Escherichia coli", "562", "83333"),  # strain-level ncbi_taxid
        ("2", "d__Bacteria;s__Escherichia coli", "562", "511145"),
        ("3", "d__Bacteria;s__Escherichia coli", "9999", "511145"),
        ("4", "d__Bacteria;s__Bacteroides fragilis", "817", "817"),
        ("5", "d__Bacteria;s__", "1", "1"),  # unnamed species
        ("6", "d__Bacteria;s__Unmapped sp1", "none", "none"),
    )
    assert GTDB_Fetcher().ncbi_crosswalk() == {"Escherichia coli": 562, "Bacteroides fragilis": 817}


def test_ncbi_crosswalk_supports_releases_without_species_taxids(gzipped_metadata):
    gzipped_metadata(("gtdb_taxonomy", "ncbi_taxid"), ("d__Bacteria;s__Escherichia coli", "562"))
    assert GTDB_Fetcher().ncbi_crosswalk() == {"Escherichia coli": 562}


def test_ncbi_crosswalk_treats_quotes_as_text(gzipped_metadata):
    gzipped_metadata(
        ("ncbi_organism_name", "gtdb_taxonomy", "ncbi_taxid"),
        ('"Candidatus X', "d__Bacteria;s__Unclosed quote", "10"),
        ("Escherichia coli", "d__Bacteria;s__Escherichia coli", "562"),
    )
    assert GTDB_Fetcher().ncbi_crosswalk() == {"Unclosed quote": 10, "Escherichia coli": 562}
