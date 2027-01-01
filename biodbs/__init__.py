"""biodbs - Biological Database Access Library.

This library provides easy access to various biological databases through
five main namespaces:

1. biodbs.fetch - Data fetching functions (low-level API wrappers)
   from biodbs.fetch import pubchem_get_compound, kegg_get, ensembl_lookup

2. biodbs.translate - ID translation functions
   from biodbs.translate import translate_gene_ids, translate_chemical_ids

3. biodbs.analysis - Analysis functions (ORA, enrichment, etc.)
   from biodbs.analysis import ora_kegg, ora_go, ora_enrichr

4. biodbs.graph - Knowledge graph construction and analysis
   from biodbs.graph import KnowledgeGraph, build_disease_graph, to_networkx

5. biodbs.taxonomy - Canonical / cross-database taxon mapping (NCBI taxid hub)
   from biodbs.taxonomy import TaxonomyMapper, merge_on_hub

All functions are also available at the top level for convenience:
   from biodbs import pubchem_get_compound, translate_gene_ids, ora_kegg
"""

# Keep in sync with pyproject.toml [project].version — guarded by
# tests/test_version_matches_pyproject.py so drift fails CI.
__version__ = "0.5.1"

# =============================================================================
# Exceptions (custom error hierarchy for API errors)
# =============================================================================
from biodbs.exceptions import (
    BiodBSError,
    APIError,
    APIServerError,
    APIRateLimitError,
    APINotFoundError,
    APITimeoutError,
    APIValidationError,
    IDTranslationError,
)

# =============================================================================
# Fetch functions (low-level API wrappers for biological databases)
# =============================================================================
from biodbs.fetch._func import *

# =============================================================================
# Submodule namespaces (for organized imports)
# =============================================================================
from biodbs import fetch
from biodbs import translate
from biodbs import analysis
from biodbs import graph
from biodbs import taxonomy

# =============================================================================
# Translate functions (ID mapping between databases)
# =============================================================================
from biodbs._funcs.translate import (
    GeneMapper,
    ChemicalMapper,
    ProteinMapper,
    Species,
    resolve_species,
    GeneIDType,
    TranslationDatabase,
    translate_gene_ids,
    translate_gene_ids_kegg,
    translate_chemical_ids,
    translate_chemical_ids_kegg,
    build_chemical_mapping_db,
    translate_chembl_to_pubchem,
    translate_pubchem_to_chembl,
    translate_taxon_names,
)

# =============================================================================
# Analysis functions (enrichment analysis, statistics, etc.)
# =============================================================================
from biodbs._funcs.analysis import (
    ora,
    ora_kegg,
    ora_go,
    ora_enrichr,
    ORAResult,
    hypergeometric_test,
    multiple_test_correction,
    load_gmt,
    save_gmt,
    fetch_gmt,
)

# =============================================================================
# Graph functions (knowledge graph construction and analysis)
# =============================================================================
from biodbs._funcs.graph import (
    # Core classes
    KnowledgeGraph,
    Node,
    Edge,
    # Enums
    NodeType,
    EdgeType,
    DataSource,
    # Builders
    build_graph,
    build_disease_graph,
    build_go_graph,
    build_reactome_graph,
    build_kegg_graph,
    merge_graphs,
    # Exporters
    to_networkx,
    to_json_ld,
    to_rdf,
    to_neo4j_csv,
    to_cypher,
    # Utilities
    find_shortest_path,
    find_all_paths,
    get_neighborhood,
    get_connected_component,
    find_hub_nodes,
    get_graph_statistics,
)

# =============================================================================
# Taxonomy functions (canonical / cross-database taxon mapping)
# =============================================================================
from biodbs._funcs.taxonomy import (
    MAPPING_COLUMNS,
    TaxonRecord,
    TaxonomyMapper,
    merge_on_hub,
    NCBITaxonomy,
    load_taxdump,
)


__all__ = [
    # Submodules
    "fetch",
    "translate",
    "analysis",
    "graph",
    "taxonomy",

    # ==========================================================================
    # EXCEPTIONS - Custom error hierarchy
    # ==========================================================================
    "BiodBSError",
    "APIError",
    "APIServerError",
    "APIRateLimitError",
    "APINotFoundError",
    "APITimeoutError",
    "APIValidationError",
    "IDTranslationError",

    # ==========================================================================
    # FETCH FUNCTIONS - Low-level API wrappers
    # ==========================================================================
    # PubChem
    "pubchem_get_compound",
    "pubchem_get_compounds",
    "pubchem_search_by_name",
    "pubchem_search_by_smiles",
    "pubchem_search_by_inchikey",
    "pubchem_search_by_formula",
    "pubchem_get_properties",
    "pubchem_get_synonyms",
    "pubchem_get_description",
    "pubchem_get_safety",
    "pubchem_get_pharmacology",
    "pubchem_get_drug_info",
    # BioMart/Ensembl
    "biomart_get_genes",
    "biomart_get_genes_by_name",
    "biomart_get_genes_by_region",
    "biomart_get_transcripts",
    "biomart_get_go_annotations",
    "biomart_get_homologs",
    "biomart_convert_ids",
    "biomart_query",
    "biomart_list_datasets",
    "biomart_list_attributes",
    "biomart_list_filters",
    # HPA
    "hpa_get_gene",
    "hpa_get_genes",
    "hpa_get_tissue_expression",
    "hpa_get_blood_expression",
    "hpa_get_brain_expression",
    "hpa_get_subcellular_location",
    "hpa_get_pathology",
    "hpa_get_protein_class",
    "hpa_search",
    # ChEMBL
    "chembl_get_molecule",
    "chembl_get_target",
    "chembl_search_molecules",
    "chembl_get_activities_for_target",
    "chembl_get_activities_for_molecule",
    "chembl_get_approved_drugs",
    "chembl_get_drug_indications",
    "chembl_get_mechanisms",
    # KEGG
    "kegg_info",
    "kegg_list",
    "kegg_find",
    "kegg_get",
    "kegg_get_batch",
    "kegg_conv",
    "kegg_link",
    "kegg_get_taxa",
    "kegg_ddi",
    # QuickGO
    "quickgo_search_terms",
    "quickgo_get_terms",
    "quickgo_get_term_children",
    "quickgo_get_term_ancestors",
    "quickgo_search_annotations",
    "quickgo_search_annotations_all",
    "quickgo_download_annotations",
    "quickgo_get_gene_product",
    # FDA
    "fda_search",
    "fda_search_all",
    "fda_drug_events",
    "fda_drug_labels",
    "fda_drug_enforcement",
    "fda_drug_ndc",
    "fda_drug_drugsfda",
    "fda_device_events",
    "fda_device_classification",
    "fda_device_510k",
    "fda_device_pma",
    "fda_device_recall",
    "fda_device_udi",
    "fda_food_events",
    "fda_food_enforcement",
    "fda_animalandveterinary_events",
    "fda_tobacco_problem",
    # EnrichR
    "enrichr_get_libraries",
    "enrichr_enrich",
    "enrichr_enrich_multiple",
    "enrichr_enrich_with_background",
    "enrichr_kegg",
    "enrichr_go_bp",
    "enrichr_go_mf",
    "enrichr_go_cc",
    "enrichr_reactome",
    "enrichr_wikipathways",
    # Ensembl REST API
    "ensembl_lookup",
    "ensembl_lookup_batch",
    "ensembl_lookup_symbol",
    "ensembl_get_sequence",
    "ensembl_get_sequence_batch",
    "ensembl_get_sequence_region",
    "ensembl_get_overlap_id",
    "ensembl_get_overlap_region",
    "ensembl_get_xrefs",
    "ensembl_get_xrefs_symbol",
    "ensembl_get_homology",
    "ensembl_get_homology_symbol",
    "ensembl_get_variation",
    "ensembl_vep_hgvs",
    "ensembl_vep_id",
    "ensembl_vep_region",
    "ensembl_map_assembly",
    "ensembl_get_phenotype_gene",
    "ensembl_get_phenotype_region",
    "ensembl_get_ontology_term",
    "ensembl_get_ontology_ancestors",
    "ensembl_get_ontology_descendants",
    "ensembl_get_genetree",
    "ensembl_get_genetree_member",
    "ensembl_get_assembly_info",
    "ensembl_get_species_info",
    "ensembl_get_taxa",
    # HGNC
    "hgnc_info",
    "hgnc_fetch",
    "hgnc_search",
    "hgnc_fetch_by_symbol",
    "hgnc_fetch_by_hgnc_id",
    "hgnc_fetch_by_entrez_id",
    "hgnc_fetch_by_ensembl_id",
    "hgnc_fetch_by_uniprot_id",
    "hgnc_fetch_by_refseq",
    "hgnc_search_symbol",

    # ==========================================================================
    # LPSN FUNCTIONS - Prokaryotic nomenclature
    # ==========================================================================
    "lpsn_fetch",
    "lpsn_advanced_search",
    "lpsn_flexible_search",
    "lpsn_search_and_fetch",

    # ==========================================================================
    # SILVA FUNCTIONS - rRNA release files and classifier resources
    # ==========================================================================
    "silva_get_version",
    "silva_list_current_files",
    "silva_list_archive_releases",
    "silva_get_readme",
    "silva_get_citation",
    "silva_get_taxa",
    "silva_download_file",
    "silva_download_classifier",

    # ==========================================================================
    # HOMD FUNCTIONS - Human Oral Microbiome Database public downloads
    # ==========================================================================
    "homd_list_ftp",
    "homd_list_downloads",
    "homd_download_file",
    "homd_get_table",
    "homd_get_text",
    "homd_get_taxon_table",
    "homd_get_taxa",
    "homd_get_taxonomic_hierarchy",
    "homd_get_hmt_lineage",
    "homd_get_genome_metadata",
    "homd_get_gtdb_taxonomy",
    "homd_get_phage_table",
    "homd_get_crispr_table",
    "homd_list_16s_refseq",
    "homd_download_16s_refseq",
    "homd_download_16s_taxonomy",

    # ==========================================================================
    # GTDB FUNCTIONS - Genome Taxonomy Database release files
    # ==========================================================================
    "gtdb_list_releases",
    "gtdb_list_release_files",
    "gtdb_get_version",
    "gtdb_get_release_notes",
    "gtdb_get_file_descriptions",
    "gtdb_get_md5sums",
    "gtdb_get_taxonomy",
    "gtdb_get_taxa",
    "gtdb_get_metadata",
    "gtdb_get_tree",
    "gtdb_download_file",
    "gtdb_download_taxonomy",
    "gtdb_download_metadata",
    "gtdb_download_tree",

    # ==========================================================================
    # PR2 FUNCTIONS - Protist Ribosomal Reference release files
    # ==========================================================================
    "pr2_list_releases",
    "pr2_list_assets",
    "pr2_download_asset",

    # ==========================================================================
    # GREENGENES FUNCTIONS - GreenGenes release directory files
    # ==========================================================================
    "greengenes_list_releases",
    "greengenes_list_files",
    "greengenes_download_file",

    # ==========================================================================
    # EUKARYOME FUNCTIONS - eukaryotic rRNA reference archives
    # ==========================================================================
    "eukaryome_build_url",
    "eukaryome_download",

    # ==========================================================================
    # MIDORI2 FUNCTIONS - mitochondrial reference files
    # ==========================================================================
    "midori2_build_url",
    "midori2_download",

    # ==========================================================================
    # UNITE FUNCTIONS - fungal/eukaryote ITS reference archives (via PlutoF)
    # ==========================================================================
    "unite_resolve_doi",
    "unite_get_download_url",
    "unite_download",

    # ==========================================================================
    # CLINVAR FUNCTIONS - Clinical variant data
    # ==========================================================================
    "clinvar_search",
    "clinvar_count",
    "clinvar_fetch_by_id",
    "clinvar_search_gene",
    "clinvar_search_condition",
    "clinvar_fetch_vcv",
    "clinvar_fetch_rcv",
    "clinvar_link_pubmed",

    # ==========================================================================
    # GBIF FUNCTIONS - Backbone taxonomy name matching (canonical names + synonyms)
    # ==========================================================================
    "gbif_match_name",
    "gbif_match_names",

    # ==========================================================================
    # TRANSLATE FUNCTIONS - ID mapping between databases
    # ==========================================================================
    "GeneMapper",
    "ChemicalMapper",
    "ProteinMapper",
    "translate_gene_ids",
    "translate_gene_ids_kegg",
    "translate_chemical_ids",
    "translate_chemical_ids_kegg",
    "build_chemical_mapping_db",
    "translate_chembl_to_pubchem",
    "translate_pubchem_to_chembl",
    "translate_taxon_names",

    # ==========================================================================
    # ANALYSIS FUNCTIONS - Enrichment analysis, statistics
    # ==========================================================================
    "ora",
    "ora_kegg",
    "ora_go",
    "ora_enrichr",
    "ORAResult",
    "hypergeometric_test",
    "multiple_test_correction",
    "load_gmt",
    "save_gmt",
    "fetch_gmt",

    # ==========================================================================
    # GRAPH FUNCTIONS - Knowledge graph construction and analysis
    # ==========================================================================
    # Core classes
    "KnowledgeGraph",
    "Node",
    "Edge",
    # Enums
    "NodeType",
    "EdgeType",
    "DataSource",
    # Builders
    "build_graph",
    "build_disease_graph",
    "build_go_graph",
    "build_reactome_graph",
    "build_kegg_graph",
    "merge_graphs",
    # Exporters
    "to_networkx",
    "to_json_ld",
    "to_rdf",
    "to_neo4j_csv",
    "to_cypher",
    # Utilities
    "find_shortest_path",
    "find_all_paths",
    "get_neighborhood",
    "get_connected_component",
    "find_hub_nodes",
    "get_graph_statistics",

    # ==========================================================================
    # TAXONOMY FUNCTIONS - Canonical / cross-database taxon mapping
    # ==========================================================================
    "MAPPING_COLUMNS",
    "TaxonRecord",
    "TaxonomyMapper",
    "merge_on_hub",
    "NCBITaxonomy",
    "load_taxdump",
]
