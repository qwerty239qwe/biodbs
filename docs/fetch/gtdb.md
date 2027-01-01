# GTDB

GTDB provides Genome Taxonomy Database release files, including taxonomy tables, metadata, trees, release notes, checksums, and large genome/protein archives. biodbs supports GTDB as a public release-file catalog and downloader.

## List Releases

```python
from biodbs.fetch.GTDB import GTDB_Fetcher

fetcher = GTDB_Fetcher()
releases = fetcher.list_releases()

print(releases.names())
```

## List Release Files

```python
files = fetcher.list_release_files("latest")
rep_files = fetcher.list_release_files("latest", "genomic_files_reps")
```

## Fetch Small Text Files

```python
version = fetcher.get_version()
notes = fetcher.get_release_notes()
descriptions = fetcher.get_file_descriptions()
md5sums = fetcher.get_md5sums()

print(version.text)
```

## Fetch Tables

```python
taxonomy = fetcher.get_taxonomy(domain="bac120")
metadata = fetcher.get_metadata(domain="ar53")

df = taxonomy.as_dataframe()
```

Supported domains are `bac120` and `ar53`.

## Download Files

```python
path = fetcher.download_taxonomy("bac120", dest="data/gtdb/")
```

Existing files are kept by default. Use `overwrite=True` to download again.
Files stream to a temporary `.part` file and replace the destination only after
success. Failed transfers remove the temporary file and preserve any existing
destination. A trailing separator makes `dest` a directory even if it does not
exist yet.

## All Taxa

```python
from biodbs.fetch import gtdb_get_taxa

taxa = gtdb_get_taxa()
taxa.as_dataframe()  # columns: id, name, taxid
taxa["s__Escherichia coli"]["taxid"]  # 562
```

This covers every bacterial and archaeal species and downloads about 290 MB. GTDB does not
publish one taxid per species, so `taxid` is the one most of its genomes carry. To combine it with other databases, see
[One table for all databases](../taxonomy/mapping.md#one-table-for-all-databases).

## Convenience Functions

```python
from biodbs.fetch import gtdb_get_taxonomy, gtdb_list_releases

releases = gtdb_list_releases()
taxonomy = gtdb_get_taxonomy("bac120")
```

## Notes

GTDB genome and protein archives can be very large. The normal offline test suite does not download archives.
