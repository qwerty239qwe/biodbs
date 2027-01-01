# Analysis Overview

The `biodbs.analysis` module provides statistical analysis functions for biological data.

**Related sections:**

- [API Reference](../api/analysis.md) - Complete function and class documentation
- [Data Fetching](../fetch/index.md) - Fetch gene sets and pathway data
- [ID Translation](../translate/index.md) - Convert gene IDs before analysis
- [Knowledge Graph](../graph/index.md) - Visualize enrichment results

## Available Analyses

| Analysis | Function | Description |
|----------|----------|-------------|
| [ORA](ora.md) | `ora_kegg`, `ora_go`, `ora_enrichr`, `ora_reactome` | Over-representation analysis |
| [GMT I/O](ora.md#custom-gene-sets-with-gmt-files) | `load_gmt`, `save_gmt`, `fetch_gmt` | Load/save/fetch GMT gene set files |

## Quick Start

```python
from biodbs.analysis import ora_kegg, ora_go, ora_enrichr

# KEGG pathway enrichment
result = ora_kegg(
    genes=["TP53", "BRCA1", "BRCA2", "ATM", "CHEK2"],
    species="human",
    from_id_type="symbol"
)

# View results
print(result.summary())
df = result.as_dataframe()
```

## Over-Representation Analysis

ORA (Over-Representation Analysis) tests whether a gene set is enriched for genes from specific pathways or functional categories.

### Supported Resources

| Function | Resource | Gene ID Type |
|----------|----------|--------------|
| `ora_kegg` | KEGG Pathways | Entrez ID, Symbol |
| `ora_go` | Gene Ontology (via QuickGO) | UniProt |
| `ora_enrichr` | EnrichR (100+ libraries) | Symbol |
| `ora_reactome` | Reactome (API) | Symbol |
| `ora_reactome_local` | Reactome (local, no API call) | Symbol |

### Basic Usage

```python
from biodbs.analysis import ora_kegg

result = ora_kegg(
    genes=["TP53", "BRCA1", "BRCA2", "ATM"],
    species="human",
    from_id_type="symbol"  # Auto-converts to Entrez
)

# Get significant pathways
significant = result.significant_terms(p_threshold=0.05)
print(significant.as_dataframe())
```

## Working with Results

### ORAResult Object

```python
result = ora_kegg(gene_list, species="human")

# Summary
print(result.summary())

# Number of terms tested
print(f"Tested: {len(result)} terms")

# As DataFrame
df = result.as_dataframe()

# Filter significant
significant = result.significant_terms(p_threshold=0.05)
significant = result.significant_terms(p_threshold=0.1, use_adjusted=True)
```

### Result Columns

| Column | Description |
|--------|-------------|
| `term_id` | Pathway/term identifier |
| `term_name` | Pathway/term name |
| `p_value` | Raw p-value |
| `adjusted_p_value` | FDR-adjusted p-value |
| `overlap_count` | Number of genes overlapping |
| `term_size` | Total genes in term |
| `overlap_genes` | List of overlapping genes |
| `fold_enrichment` | Enrichment score |

## Next Steps

- [Detailed ORA documentation](ora.md) - Complete ORA guide with examples
- [API Reference](../api/analysis.md) - Full API documentation with enums
- [UniProt ID translation](../translate/proteins.md) - Required for GO analysis
- [KEGG pathway data](../fetch/kegg.md) - Fetch pathway gene sets
- [EnrichR libraries](../fetch/enrichr.md) - 100+ gene set libraries
