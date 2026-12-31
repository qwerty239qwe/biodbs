# Changelog

## 0.5.1

### Fixed: errors

- `QuickGO_Fetcher.get_all` works again for gene-product searches. The 0.5.0 default of
  200 records per page exceeded that endpoint's limit of 100. Annotations still use 200;
  other searches use 100 again.
- `gtdb_ncbi_crosswalk`, `gtdb_get_metadata`, and `gtdb_download_metadata` accept the
  `.tsv.gz` files that GTDB now publishes. The crosswalk streams the table instead of
  loading it, and votes on species-level taxids rather than strain-level ones.
- NCBI gene translation to `refseq_mrna` and `refseq_protein` returns results instead of
  always coming back empty. Genes map to their MANE Select or RefSeq Select record when there is one, and a
  transcript maps to its own protein.
- MOMD listings and downloads use `momd.org`; `www.momd.org` no longer resolves.
- KEGG conversion accepts IDs without a prefix, such as `7157` or `P04637`.
- `pubchem_search_by_smiles` and the other PubChem lookups accept text with `/`, `#`, `?`, `%`,
  or `+`. They failed for every SMILES with a triple bond or a marked double bond.
- `uniprot_get_entries`, `uniprot_to_gene`, and `uniprot_get_sequences` accept more than 100
  accessions. UniProt rejects longer queries, so these calls failed.
- `to_json` on results of `UniProt_Fetcher.search_all` saves the entries instead of an empty list.
- With pandas 3 installed (the default on Python 3.11+), BioMart data converts to polars
  without pyarrow, and translators keep returning `None` for missing IDs instead of `NaN`.

### Fixed: wrong or misleading results

- Names shared by several NCBI taxa are no longer guessed. *Bacillus* is a bacterium and
  an insect, and 0.5.0 returned the insect. `hub_taxid` is now empty, `match_type` is
  `ambiguous`, and a warning lists the candidates. This applies online and with a taxdump.
- Ensembl requests return the format you ask for. Ensembl's cache could answer a FASTA
  request with JSON text, or a JSON request with FASTA, depending on earlier requests.
- With a taxdump, a scientific name now wins over another taxon's synonym or common name.
- NCBI names containing brackets, such as `[Clostridium] scindens`, are found online.
- GBIF results in `TaxonomyMapper`:
    - A species GBIF does not know is `unmatched`, not `accepted` under its genus name.
    - Synonyms report the accepted name: *Felis concolor* gives *Puma concolor*.
    - Spelling suggestions have the new status `fuzzy`.
    - Names GBIF marks as doubtful, currently including *Escherichia coli*, have the new
      status `doubtful` instead of `unmatched`. A loaded taxdump settles them.
- `GBIFMatch.is_synonym` is correct again; GBIF stopped sending the field it relied on.
- UniProt's `ensembl_gene_id` holds the gene (`ENSG00000141510`). It held a transcript
  (`ENST00000269305.9`) for every protein.
- Mouse genes translated to Ensembl with `database="uniprot"` no longer come back as ferret
  genes. UniProt lists a ferret gene (`ENSMPUG...`), often first, for most mouse proteins.
- `gene_to_uniprot` and the translators that use it return the protein of the gene you name.
  They took UniProt's first search hit, which could belong to another gene: `TCF3` gave the
  protein of `TCF7L1`, which was once called TCF3. They now also look up 100 genes per request,
  so long lists no longer run into UniProt's rate limit, and a failed request raises an error
  instead of quietly leaving genes out.
- `translate_gene_ids` from Entrez IDs with `database="ensembl"` returns the right gene. Ensembl
  matched the number in any of its sources, so `1956` (EGFR) could give CHRNA2.
- An invalid PubChem CID no longer changes the other CIDs in the table to decimals such as
  `2244.0`, and stays visible itself.
- `translate_chemical_ids` returns SMILES with stereochemistry. L-alanine is now
  `C[C@@H](C(=O)O)N`; the old `CC(C(=O)O)N` led back to a different compound. **This changes
  the SMILES of every compound with stereochemistry.** For the flat form, request
  `CanonicalSMILES` with `pubchem_get_properties`.
- KEGG dictionaries are keyed by the IDs you passed in. DataFrames keep KEGG's own
  prefixed `source_id` and `target_id`.

### Taxonomy tables

- New `gtdb_get_taxa`, `silva_get_taxa`, `kegg_get_taxa`, `ensembl_get_taxa`, and
  `homd_get_taxa` fetch every taxon of a database with the same columns: `id`, `name`, and
  NCBI `taxid`.
- New `biodbs.taxonomy.merge_taxa` puts them, or your own tables, in one table with a row per
  species and a column per database. `scripts/build_taxonomy_table.py` does this from saved
  files, so that you can rebuild the same table.
- `load_taxdump` reads the full NCBI archive in about half the time (34 s to 17 s), and
  `gtdb_ncbi_crosswalk` reads the bacterial metadata in about half the time (20 s to 10 s,
  after the download). Results are unchanged.
- GTDB taxids that NCBI has since merged are updated to the current taxid. 421 bacterial
  species in GTDB v232 kept an old number and could not be joined.
- HOMD tables (`homd_get_taxon_table`, `homd_get_taxonomic_hierarchy`, `homd_get_hmt_lineage`,
  `homd_get_genome_metadata`, `homd_get_phage_table`, `homd_get_crispr_table`) return the data
  again. After a change to the HOMD site they returned a web page read as a table.

### Easier to use

- Every function that takes an organism accepts a common name, scientific name, KEGG code,
  NCBI taxon ID, or `Species` member, and accepts it as `species`. `organism`, `taxon`, and
  `taxon_id` keep working. BioMart functions still take BioMart's own names, such as
  `mmusculus`. Before this, some spellings gave wrong answers without an error:
    - Reactome mixed all species together for `species="mouse"`.
    - `translate_gene_ids` found nothing for `"yeast"` or `"worm"` with the default backend.
    - `enrichr_get_libraries` returned the human libraries for spellings it did not know.
- Translators warn about IDs that have no result, such as `No result for 1 of 3 IDs:
  NOTAGENE`. These used to vanish from the output.
- Translating to or from ChEMBL IDs asks ChEMBL for 100 compounds per request instead of one,
  and warns if ChEMBL cannot be reached.
- Passing one string instead of a list to a translator raises `TypeError`. It used to be
  searched one letter at a time.
- `translate_protein_ids` accepts the same ID type names as `translate_gene_ids`, such as
  `uniprot_id` and `entrez_id`. It also converts between two non-UniProt databases, such
  as Ensembl to Entrez, which UniProt's service refuses to do directly.
- `within=` chooses between taxa that share a name:
  `translate_taxon_names(["Bacillus"], within="Bacteria")`.
- When you request several target types and one fails, a warning says so instead of only
  leaving the column empty.
- Examples in the README and documentation that used arguments that do not exist, such as
  `ora_kegg(gene_list=..., id_type=...)`, are corrected, and a test now checks them.

### Added

- `NCBI_Fetcher.taxonomy_name_candidates` and `NCBITaxonomy.taxids_for_name` list every
  taxid a name could mean.
- `GBIFMatch.accepted_name`.
- `products=True` on the `NCBI_Fetcher` gene lookups reads transcripts and proteins.
- CI also tests the newest dependency versions and a live GTDB crosswalk.

## 0.5.0

Adds a taxonomic ID **canonical / mapping table**: resolve organism names and
per-database lineage strings to one hub identifier (NCBI Taxonomy `taxid`) and join
any two reference databases on it.

- New `biodbs.taxonomy` API: `TaxonomyMapper` (`map_names`, `map_lineage`, `resolve`),
  `load_taxdump` (parse `new_taxdump.tar.gz` into an in-memory hub table), and
  `merge_on_hub` (cross-database join). Output is a pandas DataFrame keyed on
  `hub_taxid`.
- Added `biodbs.translate.translate_taxon_names` (also available at the top level)
  as a thin wrapper over a configured `TaxonomyMapper.map_names`. Existing
  taxonomy imports remain unchanged; offline regression checks cover the wrapper.
- Unify ChEMBL/PubChem and KEGG chemical conversion under `translate_chemical_ids`,
  and KEGG gene conversion under `translate_gene_ids`. Keep explicit SID/CID types,
  structure checks, and legacy helper output contracts.
- Add optional `GeneMapper`, `ChemicalMapper`, and `ProteinMapper` configuration
  objects. Ordinary calls retain their effective defaults; explicit mapper conflicts
  raise. Protein helpers share the main translator, with optional `all_matches`
  and review filters. Main KEGG routes require `bulk=True` for empty-input bulk
  queries; legacy KEGG wrappers retain their historical whole-database behavior.
- Allow taxonomic name translation without a mapper using online NCBI resolution;
  taxdumps are never downloaded automatically.
- Added the **GBIF** backbone fetcher (`gbif_match_name`/`gbif_match_names`) as the
  all-life canonical-name and synonym authority.
- Added `ncbi_taxonomy_name_to_id` (name → taxid via E-utilities esearch).
- Added `gtdb_ncbi_crosswalk` (GTDB species → NCBI taxid, majority vote from GTDB
  metadata) so GTDB lineage strings join the hub directly.

### Reliability fixes

- Fix MIDORI2 downloads after the upstream migration to Zenodo, resolving explicit
  releases from both the current and legacy archives. Preserve legacy version
  spellings and explicit direct-file mirrors. Verify the published bundle MD5,
  extract only the requested gzip file atomically, and remove temporary files;
  failed overwrites preserve existing output. Default `build_url` now requires a
  metadata lookup and returns the containing ZIP URL. Each uncached download needs
  temporary space for the full bundle plus the requested file. Add offline and
  bounded-download live regression checks; see the [MIDORI2 guide](docs/fetch/midori2.md).
- Surface Ensembl and ChEMBL/PubChem outages in live translator-quality checks
  before translators convert them to missing mappings. Keep exact-ID assertions
  strict for successful responses and add offline guard regression cases.
- Isolate PubChem PUG REST/View and QuickGO request parameters during concurrent
  fetching. Reuse per-thread HTTP connections in the retry helper, QuickGO, and
  Ensembl; close failed retry responses and bound QuickGO/Ensembl request timeouts.
- Separate batch request start rates from maximum in-flight concurrency (default
  10). Fetch QuickGO annotations in 200-record pages and validate the service limit.
- Batch chemical properties for up to 100 unique CIDs, deduplicate input lookups,
  match responses by CID, and isolate failed compounds with individual fallbacks.
- Isolate GO JSON caches by species, aspect, and evidence filters. Cache full
  fetched gene sets before term-size filtering and ignore old ambiguous cache keys.
- Add 71 offline fetching/chemical/cache regression cases, including actual
  loopback HTTP connection reuse and request-count comparisons on mock data.
- Discover current SILVA classifiers in live checks and documentation rather than
  relying on a retired release folder. Keep binary-header and MD5-listing checks.
- Give whole-organism QuickGO ORA checks a separate, longer CI job, and use GO IDs
  when annotation names are missing so pathway caches can be written and reused.
- Correct Ensembl symbol translation namespaces and stable-ID identity mappings.
- Read all UniProt mapping and explicit-ID NCBI gene-report pages.
- Preserve duplicate multi-target rows and chemical dictionary input keys; omit
  missing BioMart IDs instead of returning NaN mappings.
- Fetch each unique HGNC input once for all targets. Keep RefSeq protein and mRNA
  namespaces distinct; reject unsupported HGNC protein aliases and avoid guessing
  NCBI accession-to-gene associations.
- Verify ChEMBL–PubChem mappings by structure, and document KEGG PubChem SIDs.
- Add exact-ID and request-count translator regression checks, with live reference
  tests in integration CI and documented backend limitations.
- Prevent unresolved taxonomy IDs from joining to each other, while preserving
  unmatched rows in left, right, and outer joins.
- Classify offline taxdump matches as accepted scientific names or synonyms.
- Use atomic downloads for GTDB, HOMD, and GreenGenes, preserving existing files
  when replacement downloads fail.
- Fix retries for real HTTP error responses and enforce batch request rates
  using a shared monotonic start schedule; reject non-positive rates.
- Isolate live Disease Ontology, NCBI, and UniProt tests from the unit suite and
  include them in integration CI. Add 74 regression cases for these fixes.

## 0.4.1

Fixes SILVA discovery/download integrity after SILVA's site migration and adds
fetch-only access to the exact HOMD, MOMD, and NCBI artifacts used by FOMC-inspired
oral-microbiome pipelines.

### SILVA fixes

- Fixed SILVA file and classifier downloads after SILVA's site migration: files
  are now fetched from `fileadmin/silva_databases/current/` (the `current-release/`
  paths became CMS browse pages that were being saved as HTML). A download that
  receives an HTML page now raises a clear error instead of silently saving it.
- Fixed SILVA listings (`list_current_files`, `list_archive_releases`), which
  returned nothing because SILVA's CMS uses root-relative links; listings now
  return both sub-directories and downloadable file leaves (with `is_dir`), so
  classifier filenames and their `.md5` sidecars are discoverable.
- `download_classifier` now takes the nested path below the classifier directory
  and verifies the download against SILVA's published `.md5` by default
  (`verify=False` to skip); `download_file` gained an opt-in `verify_md5`.
- `download_file` now treats a suffix-less destination (e.g. `"data/silva"`) as a
  directory instead of a filename.

### New fetch capabilities

- Added a shared atomic downloader: every large download streams to a temporary
  file and is moved into place only after the transfer (and any published MD5)
  succeeds, so an interrupted download is never cached as a valid file.
- **HOMD/MOMD** — `list_16s_refseq`, `download_16s_refseq`, and the new
  `download_16s_taxonomy` are now version- and source-aware (`version="15.22"`,
  `source="homd"|"momd"`), selecting the unaligned `.fasta` and `.qiime.taxonomy`
  for a pinned release. MOMD is served from its own `momd.org` host.
- **NCBI** — added `download_blast_database` (e.g. `16S_ribosomal_RNA`) and
  `download_taxdump` (`new_taxdump`), both MD5-verified against NCBI's sidecars.
- Added the [FOMC Reference Sources](docs/fetch/fomc-references.md) fetch-only recipe and
  live contract tests (SILVA leaf/MD5 discovery, HOMD/MOMD listings, NCBI archive
  reachability) with `homd` and `ncbi` added to the CI integration matrix.

## 0.4.0

- Added reference-database fetchers matching the databases supported by RESCRIPt:
  - **PR2** — Protist Ribosomal Reference release files via the GitHub Releases API.
  - **GreenGenes** — release-directory browsing and downloads over `ftp.microbio.me`.
  - **EUKARYOME** — eukaryote-wide rRNA (SSU/LSU/ITS/longread) reference archives.
  - **MIDORI2** — QIIME-formatted mitochondrial reference files (fasta + taxon sidecar).
  - **UNITE** — fungal/eukaryote ITS release archives resolved via the PlutoF DOI API.
- Added the **GTDB** and **HOMD** fetchers.
- Each fetcher ships offline (mocked) unit tests and live integration tests, plus
  API docs and user guides.
- Routed PubChem requests through the shared rate-limited `request_with_retry`
  helper so the configured per-host rate limit and 429 backoff take effect.
- Hardened live integration CI by rerunning only failed tests
  (`pytest-rerunfailures`) to absorb third-party API throttling of CI IP ranges.
- BOLD is not yet included: its legacy API endpoint is retired and the current
  Portal API needs a multi-step token flow (tracked in `docs/dev/rescript-parity-plan.md`).

## 0.3.1

- Isolated live KEGG and QuickGO API tests behind the `integration` marker.
- Added offline mocked KEGG coverage for URL construction across REST operations.
- Replaced broad JSON parsing exception handlers in fetch utilities with explicit decode-related handling.
- Established an enforceable `ruff check .` baseline with targeted ignores for intentional public re-export modules and deprecated compatibility code.
- Documented the offline test gate and live integration test command for contributors.
