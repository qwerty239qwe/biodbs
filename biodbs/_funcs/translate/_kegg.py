"""Shared KEGG conversion behavior for gene and chemical translators."""

import pandas as pd

from biodbs._funcs.translate.mappers import id_list
from biodbs.data._base import plain_strings

# KEGG's ID prefix where it differs from the database name.
_PREFIXES = {"uniprot": "up", "compound": "cpd", "drug": "dr", "glycan": "gl"}


def _kegg_id(value, from_db):
    """Add or normalise the namespace prefix that KEGG expects and echoes back."""
    namespace, separator, accession = str(value).rpartition(":")
    if not separator and from_db == "genes":
        return accession  # spans every organism, so there is no prefix to infer
    namespace = (namespace or from_db).lower()
    return f"{_PREFIXES.get(namespace, namespace)}:{accession}"


def convert_kegg(ids, from_db, to_db, convert, *, bulk=False, return_dict=False):
    """Keep one-to-many rows; bulk queries are explicit.

    IDs may omit their KEGG prefix. Dictionaries are keyed by the caller's IDs;
    DataFrames keep KEGG's prefixed ``source_id`` and ``target_id``.
    """
    ids = id_list(ids)
    kegg_ids = {value: _kegg_id(value, from_db) for value in ids}
    if not ids and not bulk:
        frame = pd.DataFrame(columns=["source_id", "target_id"])
    else:
        source = list(dict.fromkeys(kegg_ids.values())) if ids else from_db
        frame = convert(target_db=to_db, source=source).as_dataframe()
    if return_dict:
        # Match existing scalar dictionary semantics: keep the first mapping.
        first = dict(frame.drop_duplicates("source_id").loc[:, ["source_id", "target_id"]]
                     .itertuples(index=False, name=None))
        if not ids:
            return first
        return {value: first[kegg_id] for value, kegg_id in kegg_ids.items() if kegg_id in first}
    return plain_strings(frame)
