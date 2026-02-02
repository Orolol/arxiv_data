"""OAI-PMH fetcher for arXiv paper counts per week."""

import httpx
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from typing import Optional, Callable
import logging
import time

from src.storage.database import Database

logger = logging.getLogger(__name__)

OAI_PMH_BASE = "https://export.arxiv.org/oai2"


class OaiPmhFetcher:
    """Fetches aggregate paper counts from arXiv's OAI-PMH endpoint."""

    def __init__(self, db: Database):
        self.db = db

    def _get_week_dates(self, year: int, week: int) -> tuple[str, str]:
        """Get Monday and Sunday dates for an ISO week."""
        # ISO week: Monday is day 1
        jan4 = datetime(year, 1, 4)
        start_of_week1 = jan4 - timedelta(days=jan4.isoweekday() - 1)
        monday = start_of_week1 + timedelta(weeks=week - 1)
        sunday = monday + timedelta(days=6)
        return monday.strftime("%Y-%m-%d"), sunday.strftime("%Y-%m-%d")

    def _count_identifiers(self, date_from: str, date_to: str) -> int:
        """Count records from OAI-PMH ListIdentifiers for a date range."""
        count = 0
        params = {
            "verb": "ListIdentifiers",
            "metadataPrefix": "arXiv",
            "from": date_from,
            "until": date_to,
        }

        while True:
            try:
                resp = httpx.get(OAI_PMH_BASE, params=params, timeout=60.0)
                resp.raise_for_status()
            except (httpx.HTTPError, httpx.TimeoutException) as e:
                logger.warning("OAI-PMH request failed: %s", e)
                break

            root = ET.fromstring(resp.text)
            ns = {"oai": "http://www.openarchives.org/OAI/2.0/"}

            # Count headers in this page
            headers = root.findall(".//oai:ListIdentifiers/oai:header", ns)
            count += len(headers)

            # Check for resumption token
            token_el = root.find(".//oai:ListIdentifiers/oai:resumptionToken", ns)
            if token_el is not None and token_el.text:
                # If completeListSize is available, use it directly
                complete_size = token_el.get("completeListSize")
                if complete_size:
                    return int(complete_size)
                params = {"verb": "ListIdentifiers", "resumptionToken": token_el.text}
                time.sleep(1)  # Rate limiting
            else:
                break

        return count

    def fetch_weekly_counts(
        self,
        year_from: int = 2020,
        year_to: Optional[int] = None,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> dict:
        """
        Fetch paper counts per ISO week from arXiv OAI-PMH.

        Args:
            year_from: Start year
            year_to: End year (default: current year)
            progress_callback: Called with (completed_weeks, total_weeks)

        Returns:
            Dict with stats about the fetch operation
        """
        if year_to is None:
            year_to = datetime.now().year

        # Build list of (year, week) pairs to fetch
        weeks_to_fetch = []
        for year in range(year_from, year_to + 1):
            # ISO weeks: most years have 52, some have 53
            max_week = datetime(year, 12, 28).isocalendar()[1]
            for week in range(1, max_week + 1):
                weeks_to_fetch.append((year, week))

        # Filter out already-cached weeks
        existing = self.db.get_arxiv_weekly_counts(year_from, year_to)
        existing_keys = {(r["year"], r["week"]) for r in existing}
        weeks_to_fetch = [(y, w) for y, w in weeks_to_fetch if (y, w) not in existing_keys]

        total = len(weeks_to_fetch)
        fetched = 0

        logger.info("OAI-PMH: fetching %d weeks (%d-%d)", total, year_from, year_to)

        for year, week in weeks_to_fetch:
            date_from, date_to = self._get_week_dates(year, week)
            try:
                count = self._count_identifiers(date_from, date_to)
                self.db.upsert_arxiv_weekly_count(year, week, count)
                fetched += 1
                logger.debug("OAI-PMH: year=%d week=%d count=%d", year, week, count)
            except Exception as e:
                logger.error("OAI-PMH fetch failed for %d-W%02d: %s", year, week, e)

            if progress_callback:
                progress_callback(fetched, total)

            # Rate limit: be gentle with arXiv
            time.sleep(1)

        return {
            "total_weeks": total,
            "fetched": fetched,
            "year_range": [year_from, year_to],
        }
