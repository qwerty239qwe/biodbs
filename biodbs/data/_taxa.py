"""The result every ``*_get_taxa`` function returns."""

from __future__ import annotations

from typing import Any, Iterable, Literal

import pandas as pd
import polars as pl

from biodbs.data._base import BaseFetchedData, plain_strings


class TaxaFetchedData(BaseFetchedData):
    """The taxa of one database, each with an ``id``, a ``name``, and an NCBI ``taxid``.

    ``taxid`` is None for taxa the database does not link to NCBI.
    """

    def __init__(self, taxa: Iterable[tuple[str, str, Any]]):
        self.results = [
            {"id": id_, "name": name, "taxid": int(taxid) if str(taxid).strip().isdigit() else None}
            for id_, name, taxid in taxa
        ]
        super().__init__(self.results)

    def __len__(self) -> int:
        return len(self.results)

    def _get_by_id(self, id_value: str) -> dict:
        for row in self.results:
            if row["id"] == id_value:
                return row
        raise KeyError(id_value)

    def as_dict(self) -> list[dict]:
        return self.results

    def as_dataframe(self, engine: Literal["pandas", "polars"] = "pandas"):
        if engine == "polars":
            return pl.DataFrame(self.results, schema={"id": pl.String, "name": pl.String, "taxid": pl.Int64})
        if engine != "pandas":
            raise ValueError(f"Unsupported engine: {engine!r}. Use 'pandas' or 'polars'.")
        columns = {name: [row[name] for row in self.results] for name in ("id", "name", "taxid")}
        columns["taxid"] = pd.array(columns["taxid"], dtype="Int64")
        return plain_strings(pd.DataFrame(columns))

    def to_csv(self, file_name, mode="w"):
        self.as_dataframe().to_csv(file_name, mode=mode, index=False)
