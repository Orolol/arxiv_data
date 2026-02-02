import arxiv
import httpx
import asyncio
import aiofiles
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Optional, Iterator, AsyncIterator
from dataclasses import dataclass
import re

from config.settings import settings
from src.storage.database import Database, Paper

import logging

logger = logging.getLogger(__name__)


class ArxivFetcher:
    """Fetcher for arXiv papers with rate limiting and incremental sync."""

    def __init__(self, db: Optional[Database] = None):
        self.db = db or Database()
        self.client = arxiv.Client(
            page_size=settings.arxiv_page_size,
            delay_seconds=settings.arxiv_delay_seconds,
            num_retries=settings.arxiv_num_retries
        )
        self.categories = settings.arxiv_categories

    def _build_category_query(self) -> str:
        """Build arXiv query string for all categories."""
        return " OR ".join([f"cat:{cat}" for cat in self.categories])

    def _extract_arxiv_id(self, entry_id: str) -> str:
        """Extract clean arXiv ID from entry URL."""
        # entry_id format: http://arxiv.org/abs/2401.12345v1
        match = re.search(r"(\d{4}\.\d{4,5})(v\d+)?$", entry_id)
        if match:
            return match.group(1)
        # Fallback for old format
        match = re.search(r"/([^/]+)v?\d*$", entry_id)
        return match.group(1) if match else entry_id

    def _extract_version(self, entry_id: str) -> int:
        """Extract version number from entry URL."""
        match = re.search(r"v(\d+)$", entry_id)
        return int(match.group(1)) if match else 1

    def _result_to_paper(self, result: arxiv.Result) -> Paper:
        """Convert arxiv.Result to Paper dataclass."""
        arxiv_id = self._extract_arxiv_id(result.entry_id)
        version = self._extract_version(result.entry_id)

        return Paper(
            id=arxiv_id,
            title=result.title.replace("\n", " ").strip(),
            abstract=result.summary.replace("\n", " ").strip(),
            authors=[author.name for author in result.authors],
            categories=[cat for cat in result.categories],
            primary_category=result.primary_category,
            published_date=result.published.isoformat() if result.published else None,
            updated_date=result.updated.isoformat() if result.updated else None,
            doi=result.doi,
            journal_ref=result.journal_ref,
            pdf_url=result.pdf_url,
            version=version
        )

    def fetch_recent(
        self,
        days: int = 30,
        max_results: int = 10000
    ) -> Iterator[Paper]:
        """
        Fetch papers from the last N days.

        Args:
            days: Number of days to look back
            max_results: Maximum papers to fetch

        Yields:
            Paper objects
        """
        query = self._build_category_query()

        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.SubmittedDate,
            sort_order=arxiv.SortOrder.Descending
        )

        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)

        for result in self.client.results(search):
            if result.published and result.published < cutoff_date:
                break
            yield self._result_to_paper(result)

    def fetch_incremental(self, max_results: int = 1000) -> Iterator[Paper]:
        """
        Fetch new papers since last sync.

        Args:
            max_results: Maximum papers to fetch

        Yields:
            Paper objects that are new or updated
        """
        sync_state = self.db.get_sync_state()
        last_sync = sync_state.last_sync_date

        query = self._build_category_query()

        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.SubmittedDate,
            sort_order=arxiv.SortOrder.Descending
        )

        for result in self.client.results(search):
            paper = self._result_to_paper(result)

            # Check if paper already exists
            if self.db.paper_exists(paper.id):
                existing = self.db.get_paper(paper.id)
                # Check if this is a newer version
                if existing and paper.version <= existing.version:
                    # If we're seeing papers we already have, we can stop
                    if last_sync and result.published:
                        if result.published.isoformat() < last_sync:
                            break
                    continue

            yield paper

    def fetch_date_range(
        self,
        date_from: str,
        date_to: str,
        max_results: int = 10000
    ) -> Iterator[Paper]:
        """
        Fetch papers published within a specific date range.

        Args:
            date_from: Start date in YYYY-MM-DD format
            date_to: End date in YYYY-MM-DD format
            max_results: Maximum papers to fetch

        Yields:
            Paper objects
        """
        category_query = self._build_category_query()
        # arXiv API date range query format
        date_query = f"submittedDate:[{date_from.replace('-', '')}0000 TO {date_to.replace('-', '')}2359]"
        query = f"({category_query}) AND {date_query}"

        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.SubmittedDate,
            sort_order=arxiv.SortOrder.Descending
        )

        for result in self.client.results(search):
            yield self._result_to_paper(result)

    def sync_papers(
        self,
        papers: Iterator[Paper],
        download_pdfs: bool = True,
        progress_callback: Optional[callable] = None
    ) -> dict:
        """
        Sync papers to database and optionally download PDFs.

        Args:
            papers: Iterator of Paper objects
            download_pdfs: Whether to download PDFs
            progress_callback: Optional callback(paper_id, status)

        Returns:
            Stats dict with counts
        """
        stats = {
            "new": 0,
            "updated": 0,
            "skipped": 0,
            "pdf_downloaded": 0,
            "pdf_failed": 0
        }

        # Update sync status
        self.db.update_sync_state(sync_status="in_progress")

        try:
            for paper in papers:
                try:
                    if self.db.paper_exists(paper.id):
                        existing = self.db.get_paper(paper.id)
                        if existing and paper.version > existing.version:
                            self.db.update_paper(paper)
                            stats["updated"] += 1
                        else:
                            stats["skipped"] += 1
                            continue
                    else:
                        self.db.insert_paper(paper)
                        stats["new"] += 1

                    if progress_callback:
                        progress_callback(paper.id, "saved")

                    # Download PDF
                    if download_pdfs and paper.pdf_url:
                        pdf_path = self._download_pdf_sync(paper)
                        if pdf_path:
                            self.db.update_pdf_path(paper.id, str(pdf_path))
                            stats["pdf_downloaded"] += 1
                            if progress_callback:
                                progress_callback(paper.id, "pdf_downloaded")
                        else:
                            stats["pdf_failed"] += 1

                except Exception as e:
                    logger.error(f"Error processing paper {paper.id}: {e}")
                    continue

            # Update sync state
            self.db.update_sync_state(
                last_sync_date=datetime.now().isoformat(),
                papers_fetched=stats["new"] + stats["updated"],
                sync_status="completed"
            )

        except Exception as e:
            logger.error(f"Sync failed: {e}")
            self.db.update_sync_state(sync_status="failed")
            raise

        return stats

    def _download_pdf_sync(self, paper: Paper) -> Optional[Path]:
        """Download PDF synchronously."""
        if not paper.pdf_url:
            return None

        # Create directory structure: pdfs/YYYY-MM/
        date_str = paper.published_date[:7] if paper.published_date else "unknown"
        pdf_dir = settings.pdf_dir / date_str
        pdf_dir.mkdir(parents=True, exist_ok=True)

        pdf_path = pdf_dir / f"{paper.id}.pdf"

        # Skip if already exists
        if pdf_path.exists():
            return pdf_path

        try:
            with httpx.Client(timeout=60.0, follow_redirects=True) as client:
                response = client.get(paper.pdf_url)
                response.raise_for_status()

                with open(pdf_path, "wb") as f:
                    f.write(response.content)

                return pdf_path

        except Exception as e:
            logger.error(f"Failed to download PDF for {paper.id}: {e}")
            return None

    async def download_pdf_async(self, paper: Paper) -> Optional[Path]:
        """Download PDF asynchronously."""
        if not paper.pdf_url:
            return None

        # Create directory structure
        date_str = paper.published_date[:7] if paper.published_date else "unknown"
        pdf_dir = settings.pdf_dir / date_str
        pdf_dir.mkdir(parents=True, exist_ok=True)

        pdf_path = pdf_dir / f"{paper.id}.pdf"

        if pdf_path.exists():
            return pdf_path

        try:
            async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
                response = await client.get(paper.pdf_url)
                response.raise_for_status()

                async with aiofiles.open(pdf_path, "wb") as f:
                    await f.write(response.content)

                return pdf_path

        except Exception as e:
            logger.error(f"Failed to download PDF for {paper.id}: {e}")
            return None

    async def download_pdfs_batch(
        self,
        papers: list[Paper],
        concurrency: int = 3,
        progress_callback: Optional[callable] = None
    ) -> dict:
        """
        Download PDFs for multiple papers with controlled concurrency.

        Args:
            papers: List of papers to download
            concurrency: Max concurrent downloads
            progress_callback: Optional async callback(paper_id, status)

        Returns:
            Stats dict
        """
        semaphore = asyncio.Semaphore(concurrency)
        stats = {"success": 0, "failed": 0}

        async def download_with_semaphore(paper: Paper):
            async with semaphore:
                # Rate limiting between requests
                await asyncio.sleep(settings.arxiv_delay_seconds)

                result = await self.download_pdf_async(paper)
                if result:
                    self.db.update_pdf_path(paper.id, str(result))
                    stats["success"] += 1
                    if progress_callback:
                        await progress_callback(paper.id, "downloaded")
                else:
                    stats["failed"] += 1
                    if progress_callback:
                        await progress_callback(paper.id, "failed")

        tasks = [download_with_semaphore(p) for p in papers]
        await asyncio.gather(*tasks, return_exceptions=True)

        return stats

    def search_arxiv(
        self,
        query: str,
        max_results: int = 50
    ) -> list[Paper]:
        """
        Search arXiv with a custom query.

        Args:
            query: Search query string
            max_results: Maximum results

        Returns:
            List of Paper objects
        """
        # Combine with category filter
        full_query = f"({query}) AND ({self._build_category_query()})"

        search = arxiv.Search(
            query=full_query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.Relevance
        )

        papers = []
        for result in self.client.results(search):
            papers.append(self._result_to_paper(result))

        return papers
