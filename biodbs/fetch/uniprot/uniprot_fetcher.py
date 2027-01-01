"""UniProt REST API fetcher following the standardized pattern."""

from typing import Dict, Any, List, Optional, Union
import logging
import time
import re

from biodbs.fetch._base import BaseAPIConfig, NameSpace, BaseDataFetcher
from biodbs.fetch._rate_limit import request_with_retry, get_rate_limiter
from biodbs._species import species_as
from biodbs.exceptions import raise_for_status
from biodbs.data.uniprot._data_model import (
    UniProtBase,
    UniProtEndpoint,
    UniProtSearchRequest,
    drop_ferret_ids,
)
from biodbs.data.uniprot.data import (
    UniProtFetchedData,
    UniProtSearchResult,
)

logger = logging.getLogger(__name__)


_MAX_TERMS = 100  # UniProt rejects longer OR queries


def _organism_filter(organism) -> str:
    """Search by taxon ID when we can: ``organism_name:human`` also matches human viruses."""
    organism = species_as(organism, "taxon_id")
    return f"organism_id:{organism}" if isinstance(organism, int) else f"organism_name:{organism}"


def _combine(results: List[UniProtSearchResult], query_ids: List[str]) -> UniProtFetchedData:
    """Join search results, both the parsed entries and the raw ones that ``to_json`` saves."""
    combined = UniProtFetchedData({"results": []}, query_ids=query_ids)
    for result in results:
        combined.entries += result.entries
        combined._content["results"] += result._content["results"]
    combined.total_count = len(combined.entries)
    return combined


class UniProt_APIConfig(BaseAPIConfig):
    """API configuration for UniProt REST API.

    UniProt has rate limits but they are generally generous for
    programmatic access. The API supports various output formats.
    """

    # Host identifier for rate limiting
    HOST = "rest.uniprot.org"

    # Rate limit (requests per second) - UniProt is relatively generous
    RATE_LIMIT = 10

    def __init__(
        self,
        base_url: str = UniProtBase.BASE.value,
    ):
        super().__init__()
        self._base_url = base_url

        # Register rate limit with global limiter
        self._register_rate_limit()

    def _register_rate_limit(self):
        """Register rate limit with global rate limiter."""
        limiter = get_rate_limiter()
        limiter.set_rate(self.HOST, self.RATE_LIMIT)

    def get_url(self, endpoint: str) -> str:
        """Build full URL for an endpoint."""
        return f"{self._base_url}/{endpoint}"

    def get_headers(self) -> Dict[str, str]:
        """Get request headers."""
        return {
            "Accept": "application/json",
        }


class UniProt_Fetcher(BaseDataFetcher):
    """Fetcher for UniProt REST API.

    Provides access to UniProtKB protein data including:

    - Entry retrieval by accession
    - Search by query
    - ID mapping between databases
    - Batch retrieval

    Example:
        ```python
        fetcher = UniProt_Fetcher()

        # Get protein by accession
        entry = fetcher.get_entry("P05067")  # APP protein
        print(entry.entries[0].protein_name)

        # Search for proteins
        results = fetcher.search("gene:TP53 AND organism_id:9606")
        print(results.as_dataframe())

        # Get multiple entries
        entries = fetcher.get_entries(["P05067", "P04637", "P00533"])

        # Map IDs
        mapping = fetcher.map_ids(
            ["P05067", "P04637"],
            from_db="UniProtKB_AC-ID",
            to_db="GeneID"
        )
        ```
    """

    def __init__(self):
        """Initialize UniProt fetcher."""
        self._api_config = UniProt_APIConfig()
        super().__init__(
            self._api_config, NameSpace(UniProtSearchRequest), self._api_config.get_headers()
        )

    def _make_request(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        method: str = "GET",
        data: Optional[Dict[str, Any]] = None,
        accept: str = "application/json",
    ) -> Any:
        """Make an API request with rate limiting and automatic retry.

        Args:
            endpoint: API endpoint path.
            params: Query parameters.
            method: HTTP method.
            data: Form data for POST requests.
            accept: Accept header value.

        Returns:
            JSON response or text depending on accept header.

        Raises:
            ConnectionError: If the request fails after retries.
        """
        url = self._api_config.get_url(endpoint)
        headers = {"Accept": accept}

        if method == "POST" and data:
            headers["Content-Type"] = "application/x-www-form-urlencoded"

        response = request_with_retry(
            url=url,
            method=method,
            params=params,
            headers=headers,
            data=data,
            max_retries=3,
            initial_delay=1.0,
            rate_limit=True,
        )

        if response.status_code not in (200, 303):
            raise_for_status(response, "UniProt", url=url)

        # Handle redirect for ID mapping
        if response.status_code == 303:
            return {"redirect": response.headers.get("Location")}

        if "application/json" in accept:
            return response.json()
        return response.text

    def _extract_next_cursor(self, response_headers: Dict) -> Optional[str]:
        """Extract next cursor from Link header.

        Args:
            response_headers: Response headers.

        Returns:
            Next cursor value or None.
        """
        link = response_headers.get("Link", "")
        if 'rel="next"' in link:
            match = re.search(r'cursor=([^&>]+)', link)
            if match:
                return match.group(1)
        return None

    # ----- Entry Retrieval Methods -----

    def get_entry(
        self,
        accession: str,
        fields: Optional[str] = None,
    ) -> UniProtFetchedData:
        """Get a UniProt entry by accession.

        Args:
            accession: UniProt accession (e.g., "P05067").
            fields: Comma-separated list of fields to return.

        Returns:
            UniProtFetchedData with the entry.

        Example:
            ```python
            fetcher = UniProt_Fetcher()
            entry = fetcher.get_entry("P05067")
            print(entry.entries[0].protein_name)
            ```
        """
        endpoint = UniProtEndpoint.ENTRY.value.format(accession=accession)
        params = {}
        if fields:
            params["fields"] = fields

        data = self._make_request(endpoint, params=params)
        return UniProtFetchedData(data, query_ids=[accession])

    def get_entries(
        self,
        accessions: List[str],
        fields: Optional[str] = None,
    ) -> UniProtFetchedData:
        """Get multiple UniProt entries by accessions.

        Args:
            accessions: List of UniProt accessions.
            fields: Comma-separated list of fields to return.

        Returns:
            UniProtFetchedData with all entries.

        Example:
            ```python
            fetcher = UniProt_Fetcher()
            entries = fetcher.get_entries(["P05067", "P04637", "P00533"])
            print(entries.get_gene_names())
            ```
        """
        if not accessions:
            return UniProtFetchedData([], query_ids=[])

        accessions = list(dict.fromkeys(accessions))
        results = []
        for start in range(0, len(accessions), _MAX_TERMS):
            batch = accessions[start:start + _MAX_TERMS]
            query = " OR ".join(f"accession:{accession}" for accession in batch)
            results.append(self.search(query, fields=fields, size=len(batch)))
        return _combine(results, accessions)

    # ----- Search Methods -----

    def search(
        self,
        query: str,
        fields: Optional[str] = None,
        sort: Optional[str] = None,
        size: int = 25,
        include_isoform: bool = False,
        cursor: Optional[str] = None,
    ) -> UniProtSearchResult:
        """Search UniProtKB.

        Args:
            query: Search query (e.g., "gene:TP53 AND organism_id:9606").
            fields: Comma-separated list of fields to return.
            sort: Sort field and direction (e.g., "accession desc").
            size: Number of results per page (max 500).
            include_isoform: Include isoforms in results.
            cursor: Cursor for pagination.

        Returns:
            UniProtSearchResult with matching entries.

        Example:
            ```python
            fetcher = UniProt_Fetcher()
            results = fetcher.search("gene:BRCA1 AND reviewed:true")
            print(results.as_dataframe())
            ```
        """
        params = {
            "query": query,
            "size": min(size, 500),
        }
        if fields:
            params["fields"] = fields
        if sort:
            params["sort"] = sort
        if include_isoform:
            params["includeIsoform"] = "true"
        if cursor:
            params["cursor"] = cursor

        response = request_with_retry(
            url=self._api_config.get_url(UniProtEndpoint.SEARCH.value),
            method="GET",
            params=params,
            headers={"Accept": "application/json"},
            max_retries=3,
            rate_limit=True,
        )

        if response.status_code != 200:
            raise_for_status(response, "UniProt", url=self._api_config.get_url(UniProtEndpoint.SEARCH.value))

        # Extract next cursor from headers
        next_cursor = self._extract_next_cursor(dict(response.headers))

        data = response.json()
        return UniProtSearchResult(data, query=query, next_cursor=next_cursor)

    def search_all(
        self,
        query: str,
        fields: Optional[str] = None,
        sort: Optional[str] = None,
        max_results: int = 10000,
        include_isoform: bool = False,
    ) -> UniProtFetchedData:
        """Search and retrieve all results with pagination.

        Args:
            query: Search query.
            fields: Fields to return.
            sort: Sort field and direction.
            max_results: Maximum results to retrieve.
            include_isoform: Include isoforms.

        Returns:
            UniProtFetchedData with all matching entries.
        """
        pages = []
        cursor = None
        retrieved = 0

        while retrieved < max_results:
            batch_size = min(500, max_results - retrieved)
            result = self.search(
                query=query,
                fields=fields,
                sort=sort,
                size=batch_size,
                include_isoform=include_isoform,
                cursor=cursor,
            )

            pages.append(result)
            retrieved += len(result.entries)

            if not result.has_next or len(result.entries) == 0:
                break

            cursor = result.next_cursor

        return _combine(pages, [query])

    # ----- Convenience Search Methods -----

    def search_by_gene(
        self,
        gene_name: str,
        organism: Optional[Union[int, str]] = None,
        reviewed_only: bool = False,
        size: int = 25,
    ) -> UniProtSearchResult:
        """Search by gene name.

        Args:
            gene_name: Gene name to search.
            organism: Organism tax ID or name.
            reviewed_only: Only return reviewed entries.
            size: Results per page.

        Returns:
            UniProtSearchResult with matching entries.

        Example:
            ```python
            fetcher = UniProt_Fetcher()
            results = fetcher.search_by_gene("TP53", organism=9606, reviewed_only=True)
            ```
        """
        query_parts = [f"gene:{gene_name}"]
        if organism:
            query_parts.append(_organism_filter(organism))
        if reviewed_only:
            query_parts.append("reviewed:true")

        query = " AND ".join(query_parts)
        return self.search(query, size=size)

    def search_by_organism(
        self,
        organism: Union[int, str],
        reviewed_only: bool = False,
        size: int = 25,
    ) -> UniProtSearchResult:
        """Search by organism.

        Args:
            organism: Organism tax ID or name.
            reviewed_only: Only return reviewed entries.
            size: Results per page.

        Returns:
            UniProtSearchResult with matching entries.
        """
        query = _organism_filter(organism)

        if reviewed_only:
            query += " AND reviewed:true"

        return self.search(query, size=size)

    def search_by_keyword(
        self,
        keyword: str,
        organism: Optional[Union[int, str]] = None,
        reviewed_only: bool = False,
        size: int = 25,
    ) -> UniProtSearchResult:
        """Search by keyword.

        Args:
            keyword: Keyword to search (e.g., "kinase", "receptor").
            organism: Optional organism filter.
            reviewed_only: Only return reviewed entries.
            size: Results per page.

        Returns:
            UniProtSearchResult with matching entries.
        """
        query_parts = [f"keyword:{keyword}"]
        if organism:
            query_parts.append(_organism_filter(organism))
        if reviewed_only:
            query_parts.append("reviewed:true")

        query = " AND ".join(query_parts)
        return self.search(query, size=size)

    # ----- ID Mapping Methods -----

    def map_ids(
        self,
        ids: List[str],
        from_db: str = "UniProtKB_AC-ID",
        to_db: str = "UniProtKB",
        poll_interval: float = 1.0,
        max_wait: float = 60.0,
    ) -> Dict[str, List[str]]:
        """Map IDs between databases.

        Args:
            ids: List of IDs to map.
            from_db: Source database (e.g., "UniProtKB_AC-ID", "Gene_Name", "GeneID").
            to_db: Target database (e.g., "UniProtKB", "GeneID", "PDB").
            poll_interval: Seconds between status checks.
            max_wait: Maximum seconds to wait for job completion.

        Returns:
            Dictionary mapping input IDs to lists of output IDs.

        Example:
            ```python
            fetcher = UniProt_Fetcher()
            mapping = fetcher.map_ids(
                ["P05067", "P04637"],
                from_db="UniProtKB_AC-ID",
                to_db="GeneID"
            )
            ```
        """
        if not ids:
            return {}

        # Submit mapping job
        data = {
            "ids": ",".join(ids),
            "from": from_db,
            "to": to_db,
        }

        response = request_with_retry(
            url=self._api_config.get_url(UniProtEndpoint.IDMAPPING_RUN.value),
            method="POST",
            data=data,
            headers={"Accept": "application/json"},
            max_retries=3,
            rate_limit=True,
        )

        if response.status_code != 200:
            raise_for_status(response, "UniProt", url=self._api_config.get_url(UniProtEndpoint.IDMAPPING_RUN.value))

        job_id = response.json().get("jobId")
        if not job_id:
            raise ConnectionError("No job ID returned from ID mapping")

        # Poll for job completion and get redirect URL
        import requests as req
        start_time = time.time()
        results_url = None

        while time.time() - start_time < max_wait:
            status_endpoint = UniProtEndpoint.IDMAPPING_STATUS.value.format(job_id=job_id)
            # Use requests directly with allow_redirects=False to capture redirect
            status_response = req.get(
                self._api_config.get_url(status_endpoint),
                headers={"Accept": "application/json"},
                allow_redirects=False,
                timeout=30.0,
            )

            if status_response.status_code == 303:
                # Job complete, get results URL from redirect
                results_url = status_response.headers.get("Location")
                break
            elif status_response.status_code == 200:
                status_data = status_response.json()
                if status_data.get("jobStatus") == "FINISHED":
                    # Use generic results endpoint
                    results_url = f"https://rest.uniprot.org/idmapping/results/{job_id}"
                    break
                elif status_data.get("jobStatus") == "ERROR":
                    raise ConnectionError(f"ID mapping job failed: {status_data}")

            time.sleep(poll_interval)
        else:
            raise ConnectionError(f"ID mapping job timed out after {max_wait} seconds")

        if not results_url:
            raise ConnectionError("Failed to get results URL from ID mapping")

        # Follow every result page; missing inputs keep an empty list.
        mapping: Dict[str, List[str]] = {id_: [] for id_ in ids}
        while results_url:
            results_response = request_with_retry(
                url=results_url,
                method="GET",
                headers={"Accept": "application/json"},
                max_retries=3,
                rate_limit=True,
            )
            if results_response.status_code != 200:
                raise_for_status(results_response, "UniProt", url=results_url)
            for result in results_response.json().get("results", []):
                from_id = result.get("from")
                to_entry = result.get("to")
                if from_id and to_entry:
                    if isinstance(to_entry, dict):
                        to_id = to_entry.get("primaryAccession", to_entry.get("id"))
                    else:
                        to_id = str(to_entry)
                    if to_id and from_id in mapping:
                        mapping[from_id].append(to_id)
            results_url = results_response.links.get("next", {}).get("url")

        return {id_: drop_ferret_ids(list(dict.fromkeys(values))) for id_, values in mapping.items()}

    # ----- Convenience Methods -----

    def gene_to_uniprot(
        self,
        gene_names: List[str],
        organism: int = 9606,
        reviewed_only: bool = True,
    ) -> Dict[str, str]:
        """Map gene names to UniProt accessions.

        A protein whose main gene name matches wins over one that only lists the
        name as a synonym, locus or ORF name. Case is ignored.

        Args:
            gene_names: List of gene names.
            organism: Organism tax ID (default human).
            reviewed_only: Only return reviewed entries. Otherwise unreviewed ones
                are used for genes without a reviewed entry.

        Returns:
            Dictionary mapping gene names to accessions.

        Example:
            ```python
            fetcher = UniProt_Fetcher()
            mapping = fetcher.gene_to_uniprot(["TP53", "BRCA1", "EGFR"])
            ```
        """
        mapping = {}
        # Unreviewed entries only fill the gaps: a gene can have dozens of them.
        for reviewed in ("true",) if reviewed_only else ("true", "false"):
            missing = [gene for gene in dict.fromkeys(gene_names) if gene not in mapping]
            for start in range(0, len(missing), _MAX_TERMS):
                batch = missing[start:start + _MAX_TERMS]
                names = " OR ".join('gene_exact:"%s"' % re.sub(r'["\\]', "", str(gene).strip()) for gene in batch)
                query = " AND ".join([f"({names})", *([_organism_filter(organism)] if organism else []), f"reviewed:{reviewed}"])
                primary, other = {}, {}
                for entry in self.search_all(query, fields="accession,gene_names", max_results=100_000).entries:
                    for listed in entry.genes or []:
                        if listed.geneName:
                            primary.setdefault(listed.geneName.value.casefold(), entry.primaryAccession)
                        for name in [*(listed.synonyms or []), *(listed.orderedLocusNames or []), *(listed.orfNames or [])]:
                            other.setdefault(name.value.casefold(), entry.primaryAccession)
                for gene in batch:
                    name = str(gene).strip().casefold()
                    if accession := primary.get(name) or other.get(name):
                        mapping[gene] = accession
        return {gene: mapping[gene] for gene in gene_names if gene in mapping}

    def uniprot_to_gene(
        self,
        accessions: List[str],
    ) -> Dict[str, str]:
        """Map UniProt accessions to gene names.

        Args:
            accessions: List of UniProt accessions.

        Returns:
            Dictionary mapping accessions to gene names.
        """
        entries = self.get_entries(accessions)
        return entries.to_gene_mapping()

    def get_sequences(
        self,
        accessions: List[str],
    ) -> Dict[str, str]:
        """Get protein sequences for accessions.

        Args:
            accessions: List of UniProt accessions.

        Returns:
            Dictionary mapping accessions to sequences.
        """
        entries = self.get_entries(accessions, fields="accession,sequence")
        return entries.get_sequences()
