"""Optional reusable configuration for the function-based translation API."""

import warnings
from dataclasses import dataclass

import pandas as pd

from biodbs._species import Species
from biodbs.data._base import plain_strings


def id_list(ids):
    """List the IDs; a bare string would be searched one letter at a time."""
    if isinstance(ids, (str, bytes)):
        raise TypeError(f"ids must be a list, such as [{ids!r}], not a single string")
    return list(ids)


def finish(ids, result, from_type="", to_type=None, *, stacklevel=4):
    """Name the IDs that *result* leaves out, and keep None for missing values on every pandas version."""
    frame = isinstance(result, pd.DataFrame)
    if frame and from_type in (to_type if isinstance(to_type, list) else [to_type]):
        return plain_strings(result)  # e.g. name -> name: the targets replaced the source column
    # Backends may change an ID's case, type or prefix: 7157 -> "hsa:7157".
    found = {_bare(value) for value in (result.iloc[:, :1].to_numpy().ravel() if frame else result)}
    unique = list(dict.fromkeys(ids))
    missing = [str(value) for value in unique if _bare(value) not in found]
    if missing:
        shown = ", ".join([*missing[:5], "..."] if len(missing) > 5 else missing)
        warnings.warn(f"No result for {len(missing)} of {len(unique)} IDs: {shown}", stacklevel=stacklevel)
    return plain_strings(result) if frame else result


def _bare(value):
    return str(value).rpartition(":")[2].casefold()


@dataclass(frozen=True)
class GeneMapper:
    """Gene translation configuration; defaults to NCBI and human.

    ``database`` accepts existing gene backends or ``"kegg"``. ``species``
    accepts the same values as ``translate_gene_ids``. No results are cached.
    """

    database: str = "ncbi"
    species: Species | str | int = Species.HUMAN

    def map(self, ids, from_type, to_type, return_dict=False, *, bulk=False):
        """Translate using this mapper's backend and species."""
        from biodbs._funcs.translate.genes import _translate_gene_ids

        ids = id_list(ids)
        return finish(ids, _translate_gene_ids(
            ids, from_type, to_type, self.species, self.database, return_dict, bulk=bulk
        ), from_type, to_type)


@dataclass(frozen=True)
class ChemicalMapper:
    """Chemical translation configuration.

    ``database="auto"`` retains PubChem for existing ID types and selects
    ChEMBL or KEGG only for their explicit identifier types. Explicit backends
    are ``"pubchem"``, ``"chembl"``, and ``"kegg"``; no fallback is attempted.
    """

    database: str = "auto"

    def map(self, ids, from_type, to_type, return_dict=False, *, bulk=False):
        """Translate using this mapper's routing policy."""
        from biodbs._funcs.translate.chem import _translate_chemical_ids

        ids = id_list(ids)
        return finish(ids, _translate_chemical_ids(
            ids, from_type, to_type, return_dict, database=self.database, bulk=bulk
        ), from_type, to_type)


@dataclass(frozen=True)
class ProteinMapper:
    """UniProt translation configuration; human and reviewed entries by default.

    Organism and review filters apply to gene-name lookup. ``species`` is
    another name for ``organism`` and wins if both are given; either accepts the
    same values as ``GeneMapper.species``, or any other NCBI taxon ID. This object
    does not cache results or change the existing UniProt mapping policy.
    """

    organism: Species | str | int = 9606
    reviewed_only: bool = True
    species: Species | str | int | None = None

    def __post_init__(self):
        if self.species is not None:
            object.__setattr__(self, "organism", self.species)

    def map(self, ids, from_type, to_type, return_dict=False, *, all_matches=False):
        """Translate using this mapper's organism and review filter."""
        from biodbs._funcs.translate.proteins import _translate_protein_ids

        ids = id_list(ids)
        return finish(ids, _translate_protein_ids(
            ids, from_type, to_type, self.organism, return_dict,
            reviewed_only=self.reviewed_only, all_matches=all_matches,
        ), from_type, to_type)
