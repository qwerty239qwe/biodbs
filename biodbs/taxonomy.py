"""Public taxonomy mapping API.

Build a canonical / cross-database taxon mapping table around NCBI taxid:

    >>> from biodbs.taxonomy import TaxonomyMapper
    >>> from biodbs.fetch.NCBI import NCBI_Fetcher
    >>> from biodbs.fetch.GBIF import GBIF_Fetcher
    >>> mapper = TaxonomyMapper(ncbi_fetcher=NCBI_Fetcher(), gbif_fetcher=GBIF_Fetcher())
    >>> df = mapper.map_names(["Escherichia coli"])

Put whole databases in one table, one row per species:

    >>> from biodbs.fetch import homd_get_taxa, kegg_get_taxa, ncbi_download_taxdump
    >>> from biodbs.taxonomy import load_taxdump, merge_taxa
    >>> ncbi = load_taxdump(ncbi_download_taxdump("data/"))
    >>> table = merge_taxa({"kegg": kegg_get_taxa(), "homd": homd_get_taxa()}, ncbi)
"""

from biodbs._funcs.taxonomy import (
    MAPPING_COLUMNS,
    NCBITaxonomy,
    TaxonRecord,
    TaxonomyMapper,
    load_taxdump,
    merge_on_hub,
    merge_taxa,
)

__all__ = [
    "MAPPING_COLUMNS",
    "NCBITaxonomy",
    "TaxonRecord",
    "TaxonomyMapper",
    "load_taxdump",
    "merge_on_hub",
    "merge_taxa",
]
