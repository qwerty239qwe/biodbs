"""Build a canonical / cross-database taxon mapping table around NCBI taxid."""

from __future__ import annotations

import warnings
from dataclasses import asdict, dataclass
from typing import Iterable

import pandas as pd

from biodbs.data._base import plain_strings

MAPPING_COLUMNS = [
    "query",
    "source",
    "source_id",
    "hub_taxid",
    "canonical_name",
    "rank",
    "name_status",
    "match_type",
    "lineage",
]


@dataclass
class TaxonRecord:
    query: str
    source: str = "name"
    source_id: str | None = None
    hub_taxid: int | None = None
    canonical_name: str | None = None
    rank: str | None = None
    name_status: str = "unmatched"       # accepted / synonym / doubtful / fuzzy / unmatched
    match_type: str = "none"             # taxdump / ncbi / gtdb-crosswalk / ambiguous / none
    lineage: str | None = None


class TaxonomyMapper:
    """Resolve names / lineage strings to NCBI taxid and canonical names.

    Args:
        taxdump: optional loaded :class:`NCBITaxonomy` for offline bulk resolution.
        ncbi_fetcher: optional object exposing ``taxonomy_name_to_id`` for online
            fallback (typically ``biodbs.fetch.NCBI.NCBI_Fetcher``). If it also exposes
            ``taxonomy_name_candidates``, names shared by several taxa are flagged.
        gbif_fetcher: optional object exposing ``match_name`` for canonical names.
        gtdb_crosswalk: optional ``{gtdb_species_name: ncbi_taxid}`` for lineage joins.
        use_gbif: set False to skip canonical-name enrichment.

    A name shared by several NCBI taxa is never guessed: ``hub_taxid`` stays empty,
    ``match_type`` is ``"ambiguous"``, and a warning lists the candidate taxids.
    Pass ``within``, a parent taxon such as ``"Bacteria"``, to say which one you mean.
    A GBIF spelling suggestion has ``name_status`` ``"fuzzy"``.
    """

    def __init__(
        self,
        taxdump=None,
        ncbi_fetcher=None,
        gbif_fetcher=None,
        gtdb_crosswalk: dict[str, int] | None = None,
        use_gbif: bool = True,
    ):
        self.taxdump = taxdump
        self.ncbi_fetcher = ncbi_fetcher
        self.gbif_fetcher = gbif_fetcher
        self.gtdb_crosswalk = gtdb_crosswalk or {}
        self.use_gbif = use_gbif

    def resolve(self, name: str, source: str = "name", source_id: str | None = None,
                *, within: str | int | None = None) -> TaxonRecord:
        """Resolve one name. *within* limits NCBI matches to a parent taxon's name or taxid."""
        record = TaxonRecord(query=name, source=source, source_id=source_id)

        # 1. hub taxid: GTDB crosswalk (lineage sources) -> taxdump -> online NCBI
        if source == "gtdb" and name in self.gtdb_crosswalk:
            record.hub_taxid = self.gtdb_crosswalk[name]
            record.match_type = "gtdb-crosswalk"
        elif taxids := self._taxdump_taxids(name, within):
            self._set_taxid(record, taxids, "taxdump")
        elif taxids := self._ncbi_taxids(name, within):
            self._set_taxid(record, taxids, "ncbi")

        # 2. rank + lineage from taxdump when available
        if record.hub_taxid is not None and self.taxdump is not None:
            record.rank = self.taxdump.rank(record.hub_taxid)
            lineage = self.taxdump.lineage(record.hub_taxid)
            if lineage:
                record.lineage = ";".join(f"{rank}:{taxon}" for rank, taxon in lineage)

        # 3. canonical name + accepted/synonym status from GBIF
        if self.use_gbif and self.gbif_fetcher is not None:
            match = self.gbif_fetcher.match_name(name)
            # HIGHERRANK only recognised the genus or above. A FUZZY suggestion is no
            # help once NCBI knows the exact name: it may be a different species.
            fuzzy = match.match_type == "FUZZY"
            if match.canonical_name and match.match_type != "HIGHERRANK" and not (fuzzy and record.hub_taxid):
                record.canonical_name = getattr(match, "accepted_name", None) or match.canonical_name
                record.rank = record.rank or (match.rank.lower() if match.rank else None)
                if fuzzy:
                    record.name_status = "fuzzy"
                elif match.is_synonym or "SYNONYM" in (match.status or ""):
                    record.name_status = "synonym"
                elif match.status in ("ACCEPTED", "DOUBTFUL"):
                    record.name_status = match.status.lower()

        # Classify offline matches against the taxdump's scientific name.
        if record.name_status in ("unmatched", "doubtful") and record.match_type == "taxdump":
            scientific_name = self.taxdump.name(record.hub_taxid)
            if scientific_name:
                record.name_status = (
                    "accepted" if name.strip().lower() == scientific_name.lower() else "synonym"
                )
            record.canonical_name = record.canonical_name or scientific_name

        return record

    def _taxdump_taxids(self, name: str, within: str | int | None) -> list[int]:
        if self.taxdump is None:
            return []
        options = {} if within is None else {"within": within}
        if hasattr(self.taxdump, "taxids_for_name"):
            return self.taxdump.taxids_for_name(name, **options)
        taxid = self.taxdump.taxid_for_name(name, **options)
        return [] if taxid is None else [taxid]

    def _ncbi_taxids(self, name: str, within: str | int | None) -> list[int]:
        if self.ncbi_fetcher is None:
            return []
        options = {} if within is None else {"within": within}
        if hasattr(self.ncbi_fetcher, "taxonomy_name_candidates"):
            return self.ncbi_fetcher.taxonomy_name_candidates([name], **options).get(name, [])
        taxid = self.ncbi_fetcher.taxonomy_name_to_id([name], **options).get(name)
        return [] if taxid is None else [taxid]

    @staticmethod
    def _set_taxid(record: TaxonRecord, taxids: list[int], match_type: str) -> None:
        if len(taxids) == 1:
            record.hub_taxid, record.match_type = taxids[0], match_type
        else:
            record.match_type = "ambiguous"
            warnings.warn(f"{record.query!r} is the name of several NCBI taxa {taxids}; left unresolved. "
                          "Pass within= a parent taxon to choose one.", stacklevel=3)

    def map_names(self, names: Iterable[str], source: str = "name",
                  *, within: str | int | None = None) -> pd.DataFrame:
        """Resolve names in order. *within* limits NCBI matches to a parent taxon's name or taxid."""
        records = [self.resolve(name, source=source, within=within) for name in names]
        return self._to_frame(records)

    def map_lineage(self, lineages: Iterable[str], source: str = "gtdb") -> pd.DataFrame:
        records = []
        for lineage in lineages:
            species = self._leaf_species(lineage)
            record = self.resolve(species, source=source, source_id=lineage)
            record.query = lineage
            records.append(record)
        return self._to_frame(records)

    @staticmethod
    def _leaf_species(lineage: str) -> str:
        if "s__" in lineage:
            return lineage.rsplit("s__", 1)[-1].strip()
        return lineage.split(";")[-1].strip()

    @staticmethod
    def _to_frame(records: list[TaxonRecord]) -> pd.DataFrame:
        frame = pd.DataFrame([asdict(r) for r in records])
        return plain_strings(frame.reindex(columns=MAPPING_COLUMNS))


def merge_on_hub(
    left: pd.DataFrame,
    right: pd.DataFrame,
    how: str = "outer",
    suffixes: tuple[str, str] = ("_a", "_b"),
) -> pd.DataFrame:
    """Join on ``hub_taxid``; unresolved IDs never match each other."""
    # pandas matches null keys; unresolved taxa must remain separate rows.
    null_key = object()  # A unique column label cannot overwrite caller data.
    left, right = left.copy(), right.copy()
    left[null_key] = left["hub_taxid"].isna()
    right[null_key] = False
    return left.merge(right, on=["hub_taxid", null_key], how=how, suffixes=suffixes).drop(columns=[null_key])
