"""Protein ID translation functions using UniProt."""

from typing import List, Dict, Union
import warnings
import pandas as pd
from requests.exceptions import RequestException

from biodbs.fetch.uniprot.funcs import (
    gene_to_uniprot,
    uniprot_to_gene,
    uniprot_map_ids,
)
from biodbs.data._base import plain_strings
from biodbs.data.uniprot._data_model import drop_ferret_ids
from biodbs.exceptions import APIError
from biodbs._funcs.translate._id_types import resolve_id_type
from biodbs._funcs.translate.mappers import ProteinMapper
from biodbs._species import Species, species_as

_EXPECTED_TRANSLATION_ERRORS = (
    APIError,
    RequestException,
    KeyError,
    IndexError,
    ValueError,
)


def translate_protein_ids(
    ids: List[str],
    from_type: str,
    to_type: Union[str, List[str]],
    organism: Species | str | int | None = None,
    return_dict: bool = False,
    *,
    species: Species | str | int | None = None,
    mapper: ProteinMapper | None = None,
    reviewed_only: bool | None = None,
    all_matches: bool = False,
) -> Union[Dict[str, str], Dict[str, Dict[str, str]], "pd.DataFrame"]:
    """Translate protein/gene IDs using UniProt ID mapping service.

    This function provides comprehensive ID translation between various
    biological databases using the UniProt ID mapping API.

    Args:
        ids: List of IDs to translate. A warning names any that have no result.
        from_type: Source ID type. Accepts the same :class:`GeneIDType` names as
            ``translate_gene_ids``, such as "uniprot_id", "entrez_id" or
            "gene_symbol", or UniProt's own names. Common options:
            - "UniProtKB_AC-ID": UniProt accession (e.g., "P04637")
            - "Gene_Name": Gene name/symbol (e.g., "TP53")
            - "GeneID": NCBI Gene ID (e.g., "7157")
            - "Ensembl": Ensembl gene ID (e.g., "ENSG00000141510")
            - "RefSeq_Protein": RefSeq protein ID
            - "PDB": PDB structure ID
        to_type: Target ID type(s). Can be a single string or a list of strings.
            When a list is provided, multiple target IDs are returned.
            Common options:
            - "UniProtKB": UniProt entry (returns accession)
            - "UniProtKB_AC-ID": UniProt accession
            - "GeneID": NCBI Gene ID
            - "Ensembl": Ensembl gene ID
            - "Ensembl_Protein": Ensembl protein ID
            - "RefSeq_Protein": RefSeq protein ID
            - "PDB": PDB structure ID
            - "STRING": STRING database ID
            - "ChEMBL": ChEMBL target ID
        organism: Organism as a :class:`Species` member, common name, scientific
            name, KEGG code or NCBI taxon ID (default: human).
            Only used for Gene_Name -> UniProt mapping.
        return_dict: If True, return dict mapping from_id -> to_id (or dict of to_ids
            when to_type is a list). If False, return DataFrame.
        species: Another name for ``organism``; wins if both are given.
        mapper: Optional ProteinMapper. Omitted organism/review settings use
            its configuration, or human/reviewed-only without a mapper.
            Explicit conflicting settings raise ValueError.
        reviewed_only: Review filter for gene-name lookup (effective default True).
        all_matches: Keep lists of target IDs in dictionaries instead of selecting
            one match. General single-target DataFrames already retain all hits.

    Returns:
        When to_type is a string:
            Dict mapping source IDs to target IDs, or DataFrame with mapping.
        When to_type is a list:
            Dict mapping source IDs to dicts of {target_type: target_id}, or
            DataFrame with from column and one column per target type.

    Example:
        UniProt to NCBI Gene ID:

        ```python
        result = translate_protein_ids(
            ["P04637", "P00533"],
            from_type="UniProtKB_AC-ID",
            to_type="GeneID",
        )
        print(result)
        #      from     to
        # 0  P04637   7157
        # 1  P00533   1956
        ```

        Gene names to UniProt:

        ```python
        result = translate_protein_ids(
            ["TP53", "EGFR"],
            from_type="Gene_Name",
            to_type="UniProtKB",
        )
        print(result)
        #    from       to
        # 0  TP53  P04637
        # 1  EGFR  P00533
        ```

        Multiple target types:

        ```python
        result = translate_protein_ids(
            ["P04637", "P00533"],
            from_type="UniProtKB_AC-ID",
            to_type=["GeneID", "Ensembl", "Gene_Name"],
        )
        print(result)
        #      from  GeneID           Ensembl Gene_Name
        # 0  P04637    7157  ENSG00000141510      TP53
        # 1  P00533    1956  ENSG00000146648      EGFR
        ```
    """
    if mapper is not None and not isinstance(mapper, ProteinMapper):
        raise TypeError("mapper must be a ProteinMapper")
    organism = species or organism
    if mapper is not None:
        if organism is not None and species_as(organism, "taxon_id") != species_as(mapper.organism, "taxon_id"):
            raise ValueError("organism conflicts with mapper.organism")
        if reviewed_only is not None and reviewed_only != mapper.reviewed_only:
            raise ValueError("reviewed_only conflicts with mapper.reviewed_only")
    else:
        mapper = ProteinMapper(
            organism=organism if organism is not None else 9606,
            reviewed_only=reviewed_only if reviewed_only is not None else True,
        )
    return mapper.map(ids, from_type, to_type, return_dict, all_matches=all_matches)


def _map_to_target(ids: List[str], from_db: str, to_db: str, organism) -> Dict[str, List[str]]:
    """Map IDs, using *organism* to spot the ferret IDs that UniProt lists for mouse."""
    mapping = uniprot_map_ids(ids, from_db=from_db, to_db=to_db)
    mouse = species_as(organism, "taxon_id") == 10090
    return {id_: drop_ferret_ids(targets, mouse) for id_, targets in mapping.items()}


def _translate_protein_ids(
    ids, from_type, to_type, organism, return_dict, *, reviewed_only=True, all_matches=False,
):
    if not ids:
        return {} if return_dict else pd.DataFrame()

    from_type = resolve_id_type(from_type, "uniprot")
    to_type = ([resolve_id_type(target, "uniprot") for target in to_type] if isinstance(to_type, list)
               else resolve_id_type(to_type, "uniprot"))

    # Handle multiple target types
    if isinstance(to_type, list):
        return _translate_protein_multiple_targets(
            ids, from_type, to_type, organism, return_dict,
            reviewed_only=reviewed_only, all_matches=all_matches and return_dict,
        )

    # ── Gene_Name ─────────────────────────────────────────────────────────────
    # UniProt ID mapping only allows Gene_Name → UniProtKB (full entry).
    # For any other target, chain: Gene_Name → UniProtKB_AC-ID → to_type.
    if from_type == "Gene_Name":
        if to_type in ("UniProtKB", "UniProtKB_AC-ID"):
            # Optimised path: search-based gene → accession lookup
            mapping = gene_to_uniprot(ids, organism=organism, reviewed_only=reviewed_only)
            if return_dict:
                return {k: [v] for k, v in mapping.items()} if all_matches else mapping
            records = [{"from": k, "to": v} for k, v in mapping.items()]
            return pd.DataFrame(records)
        else:
            # Two-step: Gene_Name → UniProt accession → to_type
            acc_map = gene_to_uniprot(ids, organism=organism, reviewed_only=reviewed_only)
            uniprot_ids = [acc_map[g] for g in ids if g in acc_map]
            if not uniprot_ids:
                return {} if return_dict else pd.DataFrame(columns=["from", "to"])
            target_map = _map_to_target(uniprot_ids, "UniProtKB_AC-ID", to_type, organism)
            mapping = {
                g: target_map[acc] if all_matches and return_dict else target_map[acc][0]
                for g in ids
                if (acc := acc_map.get(g)) and target_map.get(acc)
            }
            if return_dict:
                return mapping
            records = [{"from": k, "to": v} for k, v in mapping.items()]
            return pd.DataFrame(records)

    # ── UniProt → Gene_Name ───────────────────────────────────────────────────
    if from_type in ("UniProtKB", "UniProtKB_AC-ID") and to_type == "Gene_Name":
        mapping = uniprot_to_gene(ids)
        if return_dict:
            return {k: [v] for k, v in mapping.items()} if all_matches else mapping
        records = [{"from": k, "to": v} for k, v in mapping.items()]
        return pd.DataFrame(records)

    # ── Between two databases other than UniProt's own ────────────────────────
    # UniProt ID mapping only allows e.g. GeneID or Ensembl → UniProtKB.
    # For any other target, chain through UniProtKB.
    if from_type == "GeneID" or not (from_type.startswith("Uni") or to_type.startswith("Uni")):
        # Step 1: from_type → UniProtKB (returns full entries; map_ids extracts primaryAccession)
        raw = uniprot_map_ids(ids, from_db=from_type, to_db="UniProtKB")
        gene_to_acc = {g: accs[0] for g, accs in raw.items() if accs}
        if to_type in ("UniProtKB", "UniProtKB_AC-ID"):
            if return_dict:
                return raw if all_matches else gene_to_acc
            records = [{"from": k, "to": v} for k, v in gene_to_acc.items()]
            return pd.DataFrame(records)
        # Step 2: UniProt accession → to_type
        uniprot_ids = list(gene_to_acc.values())
        target_map = _map_to_target(uniprot_ids, "UniProtKB_AC-ID", to_type, organism)
        mapping = {
            g: target_map[acc] if all_matches and return_dict else target_map[acc][0]
            for g in ids
            if (acc := gene_to_acc.get(g)) and target_map.get(acc)
        }
        if return_dict:
            return mapping
        records = [{"from": k, "to": v} for k, v in mapping.items()]
        return pd.DataFrame(records)

    # ── General UniProt ID mapping (UniProtKB_AC-ID or other valid from_db) ──
    # "UniProtKB_AC-ID" is only valid as *from_db*; the correct *to_db* for
    # getting UniProt accessions is "UniProtKB" (map_ids extracts primaryAccession).
    effective_to = "UniProtKB" if to_type == "UniProtKB_AC-ID" else to_type
    mapping_result = _map_to_target(ids, from_type, effective_to, organism)

    if return_dict:
        if all_matches:
            return mapping_result
        return {k: v[0] if v else None for k, v in mapping_result.items()}

    records = []
    for from_id, to_ids in mapping_result.items():
        if to_ids:
            for to_id in to_ids:
                records.append({"from": from_id, "to": to_id})
        else:
            records.append({"from": from_id, "to": None})

    return pd.DataFrame(records)


def _translate_protein_multiple_targets(
    ids: List[str],
    from_type: str,
    to_types: List[str],
    organism: int,
    return_dict: bool,
    *,
    reviewed_only: bool = True,
    all_matches: bool = False,
) -> Union[Dict[str, Dict[str, str]], "pd.DataFrame"]:
    """Translate protein IDs to multiple target types."""
    # Collect results for each target type
    all_results = {id_val: dict.fromkeys(to_types) for id_val in ids}

    for target_type in to_types:
        try:
            result = _translate_protein_ids(
                list(all_results), from_type, target_type, organism, return_dict=True,
                reviewed_only=reviewed_only, all_matches=all_matches,
            )
            for from_id, to_id in result.items():
                if from_id in all_results:
                    all_results[from_id][target_type] = to_id
        except _EXPECTED_TRANSLATION_ERRORS as exc:
            # If a target type fails, set None for all IDs
            warnings.warn(f"Translation to {target_type} failed, so it is empty for every ID: {exc}", stacklevel=5)
            for from_id in ids:
                if from_id in all_results:
                    all_results[from_id][target_type] = None

    if return_dict:
        return all_results

    # Convert to DataFrame
    records = []
    for from_id in ids:
        targets = all_results[from_id]
        record = {"from": from_id}
        record.update(targets)
        records.append(record)

    return pd.DataFrame(records, columns=list(dict.fromkeys(["from", *to_types])))


def translate_gene_to_uniprot(
    gene_names: List[str],
    organism: Species | str | int = 9606,
    reviewed_only: bool = True,
    return_dict: bool = True,
    *,
    species: Species | str | int | None = None,
) -> Union[Dict[str, str], "pd.DataFrame"]:
    """Translate gene names/symbols to UniProt accessions.

    This is a convenience function for the common use case of mapping
    gene symbols to their canonical UniProt protein accessions.

    Args:
        gene_names: List of gene names/symbols (e.g., ["TP53", "BRCA1"]).
        organism: Species member, name, KEGG code or NCBI taxon ID (default: human).
        reviewed_only: Only return reviewed (Swiss-Prot) entries.
        return_dict: If True, return dict. If False, return DataFrame.
        species: Another name for ``organism``; wins if both are given.

    Returns:
        Dict or DataFrame mapping gene names to UniProt accessions.

    Example:
        ```python
        mapping = translate_gene_to_uniprot(["TP53", "BRCA1", "EGFR"])
        print(mapping)
        # {'TP53': 'P04637', 'BRCA1': 'P38398', 'EGFR': 'P00533'}
        ```
    """
    mapping = translate_protein_ids(
        gene_names, "Gene_Name", "UniProtKB_AC-ID", species or organism, True,
        reviewed_only=reviewed_only,
    )

    if return_dict:
        return mapping

    records = [{"gene_name": k, "uniprot_accession": v} for k, v in mapping.items()]
    return plain_strings(pd.DataFrame(records))


def translate_uniprot_to_gene(
    accessions: List[str],
    return_dict: bool = True,
) -> Union[Dict[str, str], "pd.DataFrame"]:
    """Translate UniProt accessions to gene names/symbols.

    Args:
        accessions: List of UniProt accessions (e.g., ["P04637", "P00533"]).
        return_dict: If True, return dict. If False, return DataFrame.

    Returns:
        Dict or DataFrame mapping UniProt accessions to gene names.

    Example:
        ```python
        mapping = translate_uniprot_to_gene(["P04637", "P00533"])
        print(mapping)
        # {'P04637': 'TP53', 'P00533': 'EGFR'}
        ```
    """
    mapping = translate_protein_ids(accessions, "UniProtKB_AC-ID", "Gene_Name", return_dict=True)

    if return_dict:
        return mapping

    records = [{"uniprot_accession": k, "gene_name": v} for k, v in mapping.items()]
    return plain_strings(pd.DataFrame(records))


def translate_uniprot_to_pdb(
    accessions: List[str],
    return_dict: bool = True,
) -> Union[Dict[str, List[str]], "pd.DataFrame"]:
    """Translate UniProt accessions to PDB structure IDs.

    Note: One protein may have multiple PDB structures.

    Args:
        accessions: List of UniProt accessions.
        return_dict: If True, return dict. If False, return DataFrame.

    Returns:
        Dict mapping accessions to lists of PDB IDs, or DataFrame.

    Example:
        ```python
        result = translate_uniprot_to_pdb(["P04637"])
        print(result)
        # {'P04637': ['1A1U', '1AIE', '1C26', '1DT7', ...]}
        ```
    """
    mapping = translate_protein_ids(
        accessions, "UniProtKB_AC-ID", "PDB", return_dict=True, all_matches=True
    )

    if return_dict:
        return mapping

    records = []
    for acc, pdb_ids in mapping.items():
        if pdb_ids:
            for pdb_id in pdb_ids:
                records.append({"uniprot_accession": acc, "pdb_id": pdb_id})
        else:
            records.append({"uniprot_accession": acc, "pdb_id": None})

    return plain_strings(pd.DataFrame(records))


def translate_uniprot_to_ensembl(
    accessions: List[str],
    return_dict: bool = True,
) -> Union[Dict[str, str], "pd.DataFrame"]:
    """Translate UniProt accessions to Ensembl gene IDs.

    Args:
        accessions: List of UniProt accessions.
        return_dict: If True, return dict. If False, return DataFrame.

    Returns:
        Dict or DataFrame mapping UniProt accessions to Ensembl IDs.

    Example:
        ```python
        result = translate_uniprot_to_ensembl(["P04637", "P00533"])
        print(result)
        # {'P04637': 'ENSG00000141510', 'P00533': 'ENSG00000146648'}
        ```
    """
    mapping = translate_protein_ids(accessions, "UniProtKB_AC-ID", "Ensembl", return_dict=True)

    if return_dict:
        return mapping

    records = []
    for acc, ensembl_id in mapping.items():
        records.append({"uniprot_accession": acc, "ensembl_id": ensembl_id})

    return plain_strings(pd.DataFrame(records))


def translate_uniprot_to_refseq(
    accessions: List[str],
    return_dict: bool = True,
) -> Union[Dict[str, List[str]], "pd.DataFrame"]:
    """Translate UniProt accessions to RefSeq protein IDs.

    Args:
        accessions: List of UniProt accessions.
        return_dict: If True, return dict. If False, return DataFrame.

    Returns:
        Dict mapping accessions to lists of RefSeq IDs, or DataFrame.

    Example:
        ```python
        result = translate_uniprot_to_refseq(["P04637"])
        print(result)
        # {'P04637': ['NP_000537.3', 'NP_001119584.1', ...]}
        ```
    """
    mapping = translate_protein_ids(
        accessions, "UniProtKB_AC-ID", "RefSeq_Protein", return_dict=True, all_matches=True
    )

    if return_dict:
        return mapping

    records = []
    for acc, refseq_ids in mapping.items():
        if refseq_ids:
            for refseq_id in refseq_ids:
                records.append({"uniprot_accession": acc, "refseq_id": refseq_id})
        else:
            records.append({"uniprot_accession": acc, "refseq_id": None})

    return plain_strings(pd.DataFrame(records))
