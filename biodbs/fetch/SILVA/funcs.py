"""Convenience functions for SILVA."""

import gzip
import re
import tempfile
from pathlib import Path

from biodbs.data._taxa import TaxaFetchedData
from biodbs.data.SILVA import SILVAFileListData, SILVAReleaseListData, SILVATextData
from biodbs.exceptions import APIValidationError
from biodbs.fetch.SILVA.silva_fetcher import SILVA_Fetcher

_fetcher: SILVA_Fetcher | None = None


def _get_fetcher() -> SILVA_Fetcher:
    global _fetcher
    if _fetcher is None:
        _fetcher = SILVA_Fetcher()
    return _fetcher


def silva_get_version() -> SILVATextData:
    """Fetch current SILVA VERSION.txt."""
    return _get_fetcher().get_version()


def silva_list_current_files(path: str = "") -> SILVAFileListData:
    """List current SILVA release files."""
    return _get_fetcher().list_current_files(path)


def silva_list_archive_releases() -> SILVAReleaseListData:
    """List archived SILVA releases."""
    return _get_fetcher().list_archive_releases()


def silva_get_readme() -> SILVATextData:
    """Fetch current SILVA README.txt."""
    return _get_fetcher().get_readme()


def silva_get_citation() -> SILVATextData:
    """Fetch current SILVA CITATION.txt."""
    return _get_fetcher().get_citation()


def silva_get_taxa() -> TaxaFetchedData:
    """Get every taxon of the current SILVA SSU taxonomy, from domain down to genus.

    Names are full paths, such as ``"Bacteria;...;Escherichia-Shigella"``, because many
    names occur more than once. SILVA has no NCBI taxids for its taxa, so ``taxid`` is None;
    :func:`biodbs.taxonomy.merge_taxa` matches them by name.
    """
    folder = "Exports/taxonomy"
    for name in silva_list_current_files(folder).names():
        if re.fullmatch(r"tax_slv_ssu_[\d.]+\.txt\.gz", name):
            break
    else:
        raise APIValidationError("SILVA", detail=f"No SSU taxonomy file found in {folder}.")
    with tempfile.TemporaryDirectory() as tmp:
        path = silva_download_file(f"{folder}/{name}", tmp)
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            rows = [line.split("\t") for line in handle]
    return TaxaFetchedData((id_, path.rstrip(";"), None) for path, id_, *_ in rows)


def silva_download_file(
    path: str, dest: str | Path, overwrite: bool = False, *, verify_md5: bool = False
) -> Path:
    """Download a SILVA release file."""
    return _get_fetcher().download_file(path, dest, overwrite, verify_md5=verify_md5)


def silva_download_classifier(
    kind: str, filename: str, dest: str | Path, overwrite: bool = False, verify: bool = True
) -> Path:
    """Download a file from a common SILVA classifier directory (MD5-verified by default)."""
    return _get_fetcher().download_classifier(kind, filename, dest, overwrite, verify)

