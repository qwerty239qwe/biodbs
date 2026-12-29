# Taxonomy Mapping

Build a **canonical / cross-database mapping table** for taxonomic identifiers.
Every source resolves to one hub — the NCBI Taxonomy `taxid` — so mapping between
any two databases is a join on `hub_taxid`.

## Resolve names to a canonical taxon

```python
from biodbs.taxonomy import TaxonomyMapper
from biodbs.fetch.NCBI import NCBI_Fetcher
from biodbs.fetch.GBIF import GBIF_Fetcher

mapper = TaxonomyMapper(ncbi_fetcher=NCBI_Fetcher(), gbif_fetcher=GBIF_Fetcher())
df = mapper.map_names(["Escherichia coli", "Bacteroides fragilis"])
# columns: query, source, source_id, hub_taxid, canonical_name, rank,
#          name_status, match_type, lineage
```

## Translation namespace

Taxonomic name resolution is also available alongside the gene, protein, and
chemical translators:

```python
from biodbs.translate import translate_taxon_names

df = translate_taxon_names(["Escherichia coli"], mapper=mapper, source="silva")
```

This delegates to `mapper.map_names` and returns the same mapping DataFrame.
Without a mapper, the helper uses online NCBI name-to-taxid resolution only;
canonical-name/status/rank/lineage enrichment requires a configured mapper.
Taxdumps are never downloaded automatically. Existing `biodbs.taxonomy` imports remain supported. Taxdump loading,
lineage mapping, and `merge_on_hub` stay in the taxonomy API.

## Offline / bulk resolution with a taxdump

For full-reference persistence, SQLite export, and coverage limits, see
[Build Mapping Databases](../getting-started/mapping-databases.md).

```python
from biodbs.fetch import ncbi_download_taxdump
from biodbs.taxonomy import TaxonomyMapper, load_taxdump

archive = ncbi_download_taxdump("data/ncbi")     # new_taxdump.tar.gz (MD5-verified)
taxdump = load_taxdump(archive)                  # in-memory hub table
mapper = TaxonomyMapper(taxdump=taxdump)         # no network for taxid/rank/lineage
```

## Map a database's lineage strings

```python
from biodbs.fetch import gtdb_get_taxonomy, gtdb_ncbi_crosswalk
from biodbs.taxonomy import TaxonomyMapper, merge_on_hub

# Downloads about 290 MB for bacteria; use "ar53" for archaea (7 MB).
crosswalk = gtdb_ncbi_crosswalk()                # {gtdb species: ncbi species taxid}
mapper = TaxonomyMapper(taxdump=taxdump, gtdb_crosswalk=crosswalk)

gtdb_lineages = [row["classification"] for row in gtdb_get_taxonomy()]
gtdb_df = mapper.map_lineage(gtdb_lineages, source="gtdb")
```

## Join two databases

```python
silva_df = mapper.map_names(silva_names, source="silva")
combined = merge_on_hub(silva_df, gtdb_df, suffixes=("_silva", "_gtdb"))
```

Unresolved rows never match one another. The default outer join keeps them as
separate rows; an inner join includes only matching, non-missing taxids.

## What each field means

- `hub_taxid` — the canonical NCBI taxonomy id; the join key across databases.
- `canonical_name` / `name_status` — the name supplied by GBIF, or the taxdump's
  scientific name for offline matches. For a synonym this is the accepted name.
  Status is `accepted`, `synonym`, `doubtful` (GBIF accepts the name with
  reservations), `fuzzy` (GBIF's closest spelling, so check it), or `unmatched`.
  A resolved taxid can still have `unmatched` status when neither
  source establishes its name status.
- `match_type` — how the taxid was found: `taxdump`, `ncbi` (esearch), or
  `gtdb-crosswalk`. `ambiguous` means several taxa share the name; see below.
- `rank`, `lineage` — from the NCBI taxdump when a taxdump is loaded.

### Names shared by several taxa

*Bacillus* is both a bacterial genus and a genus of stick insects. The mapper does not
guess: `hub_taxid` stays empty, `match_type` is `ambiguous`, and a warning lists the
candidate taxids. Say which one you mean by naming a parent taxon, or its taxid:

```python
translate_taxon_names(["Bacillus"], within="Bacteria")  # hub_taxid 1386
mapper.map_names(["Bacillus"], within="Insecta")        # hub_taxid 55087
```

`within` applies to every name in the call. A name that exists only outside that parent
stays unmatched, and a parent that NCBI does not know raises `ValueError`. You can also
list the candidates:

```python
NCBI_Fetcher().taxonomy_name_candidates(["Bacillus"])  # {'Bacillus': [55087, 1386]}
taxdump.taxids_for_name("Bacillus")                    # offline equivalent
```

### Offline status

For offline taxdump matches, the scientific name is canonical. A query matching
that name (ignoring case and surrounding whitespace) is `accepted`; an alternate
name is a `synonym`. A GBIF accepted/synonym result takes precedence when supplied.
