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

The join needs the same taxid on both sides, so both tables must be at the same rank.
SILVA's taxa stop at genus and GTDB's are species, so the join above finds no matches
until you replace each species taxid with its genus. `merge_taxa`, below, does that.

## One table for all databases

Every database has a function that fetches all its taxa as `id`, `name`, and NCBI `taxid`.
`merge_taxa` puts them in one table:

```python
from biodbs.fetch import (
    ensembl_get_taxa,
    gtdb_get_taxa,
    homd_get_taxa,
    kegg_get_taxa,
    ncbi_download_taxdump,
    silva_get_taxa,
)
from biodbs.taxonomy import load_taxdump, merge_taxa

ncbi = load_taxdump(ncbi_download_taxdump("data/"))  # needs about 2.5 GB of memory

table = merge_taxa({
    "gtdb": gtdb_get_taxa(),  # downloads about 290 MB
    "silva": silva_get_taxa(),
    "kegg": kegg_get_taxa(),
    "ensembl": ensembl_get_taxa(),
    "homd": homd_get_taxa(),
}, ncbi)
```

The table has one row per NCBI species or genus and one column per database. Strains count
towards their species, and several IDs are joined by `;`:

| taxid | name | rank | genus_taxid | gtdb | silva | kegg | ensembl | homd |
| ---: | --- | --- | ---: | --- | --- | --- | --- | --- |
| 2190 | Methanocaldococcus jannaschii | species | 196118 | s__Methanocaldococcus jannaschii | 57706 | mja | methanocaldococcus_jannaschii_dsm_2661_gca_000091665 | |

Pass `wide=False` for one row per database ID instead, with its NCBI taxon, rank, species,
and genus. Its `match_type` says where the link comes from: `published` by the database,
matched by `name`, or `none`. Taxa above genus appear only there.

You can leave databases out, or add your own: any DataFrame with the columns `id`, `name`,
and `taxid` works. Rows without a taxid are matched by name.

| Database | IDs | With a taxid | Matched by |
| --- | ---: | ---: | --- |
| GTDB v232 | 199,923 | 199,923 | The NCBI taxid most of its genomes carry |
| Ensembl 116 | 34,076 | 34,076 | Its taxid |
| SILVA 144 | 12,405 | 9,036 | Name, within the same domain |
| KEGG | 11,962 | 11,962 | Its taxid |
| HOMD 4.3.1 | 900 | 844 | Its taxid (836) or name (8) |

On 2026-12-29 this gave 58,413 species and genera, 15,179 of them in at least two of GTDB,
KEGG, Ensembl, and HOMD.

Know these limits before relying on the table:

- A GTDB link says how NCBI labels the genomes. About 1,000 GTDB species carry the taxid of
  a species from another genus because of mislabelled genomes. IDs whose name matches NCBI's
  are listed first.
- SILVA stops at genus, so its column shows the genus's ID on the row of each species. SILVA
  taxa without an NCBI counterpart, such as `Escherichia-Shigella` and `Incertae Sedis`, stay
  empty.
- GBIF is not included. Its API matches one name per request, about 0.2 s each.

The databases change over time. To get the same table every time, save what you fetched.
`scripts/build_taxonomy_table.py` in the biodbs repository does that: it writes both tables
and keeps every download in the folder, so later runs need no network.

```bash
python scripts/build_taxonomy_table.py data/taxonomy
```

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
