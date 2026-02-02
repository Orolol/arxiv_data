"""LLM-based structured knowledge extraction from papers."""

import re
import time
import structlog
from typing import Optional

from src.models.kg_models import (
    PaperKnowledge, ExtractedClaim, ExtractedMethod,
    ExtractedResult, ExtractedRelation
)
from src.services.llm_provider import LLMProvider, get_llm_provider

logger = structlog.get_logger(__name__)

# Section patterns reused from PDF extractor
SECTION_PATTERNS = {
    "abstract": r"(?i)^#{1,3}\s*abstract",
    "introduction": r"(?i)^#{1,3}\s*\d*\.?\s*introduction",
    "related_work": r"(?i)^#{1,3}\s*\d*\.?\s*(related\s+work|background|prior\s+work|literature\s+review)",
    "methodology": r"(?i)^#{1,3}\s*\d*\.?\s*(method|approach|model|architecture|framework|proposed|system\s+design)",
    "results": r"(?i)^#{1,3}\s*\d*\.?\s*(results?|experiments?|evaluation|empirical|analysis|performance)",
    "discussion": r"(?i)^#{1,3}\s*\d*\.?\s*(discussion|interpretation|implications)",
    "conclusion": r"(?i)^#{1,3}\s*\d*\.?\s*(conclusion|summary|future\s+work|limitations)",
}

SYSTEM_PROMPT = """You are a research paper analysis expert. Extract structured knowledge from academic papers.
Be precise and factual. Only extract information explicitly stated in the text.
For confidence scores: 1.0 = explicitly stated with evidence, 0.7 = strongly implied, 0.5 = mentioned but uncertain."""


class OverviewExtraction(PaperKnowledge):
    """Used for Call 1: overview extraction."""
    pass


class ResultsExtraction(PaperKnowledge):
    """Used for Call 2: results extraction."""
    pass


class KnowledgeExtractor:
    """Extracts structured knowledge from paper markdown using LLM calls."""

    def __init__(self, llm_provider: Optional[LLMProvider] = None):
        self.llm = llm_provider or get_llm_provider()

    def extract(self, paper_id: str, markdown: str, abstract: str = "") -> PaperKnowledge:
        """
        Extract structured knowledge from a paper.

        Makes 2-3 LLM calls targeting different sections:
        - Call 1: Abstract + Intro + Conclusion → claims, methods, relations, limitations, future_directions
        - Call 2: Results/Experiments → quantitative results with baselines
        - Call 3 (optional): Related Work → inter-paper relations
        """
        t_total = time.perf_counter()
        logger.info("knowledge_extraction_started", paper_id=paper_id)

        t0 = time.perf_counter()
        sections = self._split_sections(markdown)
        logger.info("timing_section_split", paper_id=paper_id,
                    duration_ms=round((time.perf_counter() - t0) * 1000, 1),
                    sections_found=list(sections.keys()))
        combined = PaperKnowledge(paper_id=paper_id)

        # Call 1: Overview extraction (abstract + intro + conclusion)
        overview_text = self._build_overview_text(abstract, sections)
        if overview_text.strip():
            try:
                t0 = time.perf_counter()
                overview = self._extract_overview(paper_id, overview_text)
                logger.info("timing_llm_overview", paper_id=paper_id,
                            duration_ms=round((time.perf_counter() - t0) * 1000, 1),
                            input_chars=len(overview_text))
                combined.claims.extend(overview.claims)
                combined.methods.extend(overview.methods)
                combined.relations.extend(overview.relations)
                combined.limitations.extend(overview.limitations)
                combined.future_directions.extend(overview.future_directions)
            except Exception as e:
                logger.warning("overview_extraction_failed", paper_id=paper_id, error=str(e))

        # Call 2: Results extraction
        results_text = sections.get("results", "")
        if not results_text:
            # Try to find results in methodology section
            results_text = sections.get("methodology", "")
        if results_text.strip():
            try:
                t0 = time.perf_counter()
                results = self._extract_results(paper_id, results_text)
                logger.info("timing_llm_results", paper_id=paper_id,
                            duration_ms=round((time.perf_counter() - t0) * 1000, 1),
                            input_chars=len(results_text))
                combined.results.extend(results.results)
                # Also capture any additional relations from results
                combined.relations.extend(results.relations)
            except Exception as e:
                logger.warning("results_extraction_failed", paper_id=paper_id, error=str(e))

        # Call 3: Related work (optional, only if section exists)
        related_text = sections.get("related_work", "")
        if related_text.strip() and len(related_text) > 200:
            try:
                t0 = time.perf_counter()
                related = self._extract_related_work(paper_id, related_text)
                logger.info("timing_llm_related_work", paper_id=paper_id,
                            duration_ms=round((time.perf_counter() - t0) * 1000, 1),
                            input_chars=len(related_text))
                combined.relations.extend(related.relations)
            except Exception as e:
                logger.warning("related_work_extraction_failed", paper_id=paper_id, error=str(e))

        logger.info("timing_extraction_total", paper_id=paper_id,
                    duration_ms=round((time.perf_counter() - t_total) * 1000, 1))
        logger.info("knowledge_extraction_completed", paper_id=paper_id,
                    claims=len(combined.claims), methods=len(combined.methods),
                    results=len(combined.results), relations=len(combined.relations),
                    limitations=len(combined.limitations),
                    future_directions=len(combined.future_directions))

        return combined

    def _split_sections(self, markdown: str) -> dict[str, str]:
        """Split markdown into sections using header patterns."""
        sections = {}
        lines = markdown.split("\n")
        current_section = "unknown"
        current_content = []

        for line in lines:
            matched = False
            for section_name, pattern in SECTION_PATTERNS.items():
                if re.match(pattern, line):
                    # Save previous section
                    if current_content:
                        sections[current_section] = "\n".join(current_content)
                    current_section = section_name
                    current_content = []
                    matched = True
                    break
            if not matched:
                current_content.append(line)

        # Save last section
        if current_content:
            sections[current_section] = "\n".join(current_content)

        return sections

    def _build_overview_text(self, abstract: str, sections: dict) -> str:
        """Build the overview text from abstract, intro, and conclusion."""
        parts = []
        if abstract:
            parts.append(f"ABSTRACT:\n{abstract}")
        if "introduction" in sections:
            intro = sections["introduction"][:3000]  # Limit length
            parts.append(f"INTRODUCTION:\n{intro}")
        if "conclusion" in sections:
            conclusion = sections["conclusion"][:2000]
            parts.append(f"CONCLUSION:\n{conclusion}")
        return "\n\n".join(parts)

    def _extract_overview(self, paper_id: str, text: str) -> PaperKnowledge:
        """Call 1: Extract overview knowledge."""
        prompt = f"""Analyze this research paper excerpt and extract structured knowledge.

{text[:6000]}

Extract:
1. **claims**: Main claims made by the paper (with confidence 0.0-1.0)
2. **methods**: Methods/techniques proposed or used (with name, description, aliases, what they build on)
3. **relations**: Relationships between concepts. Each relation MUST have:
   - "source": name of the source concept/method (non-empty string)
   - "target": name of the target concept/method (non-empty string)
   - "relation_type": one of IMPROVES, EXTENDS, CONTRADICTS, COMPARES, USES, BUILDS_ON, MOTIVATED_BY, EVALUATED_ON, ACHIEVES
   - "description": brief description of the relationship
   Example: {{"source": "TransformerXL", "target": "LSTM", "relation_type": "IMPROVES", "description": "TransformerXL improves upon LSTM for long-range dependencies"}}
4. **limitations**: Identified limitations
5. **future_directions**: Suggested future work

Be precise. Only include what is explicitly stated or strongly implied."""

        result = self.llm.generate_structured(
            prompt=prompt,
            response_model=PaperKnowledge,
            system_prompt=SYSTEM_PROMPT
        )
        result.paper_id = paper_id
        return result

    def _extract_results(self, paper_id: str, text: str) -> PaperKnowledge:
        """Call 2: Extract quantitative results."""
        prompt = f"""Analyze the results/experiments section and extract quantitative findings.

{text[:6000]}

Extract:
1. **results**: Quantitative results with method, metric, value, dataset, and baselines compared against
2. **relations**: Any performance relationships. Each MUST have non-empty "source" and "target" fields, and "relation_type" from: IMPROVES, ACHIEVES, EVALUATED_ON

Focus on numerical results, benchmark scores, and comparisons."""

        result = self.llm.generate_structured(
            prompt=prompt,
            response_model=PaperKnowledge,
            system_prompt=SYSTEM_PROMPT
        )
        result.paper_id = paper_id
        return result

    def _extract_related_work(self, paper_id: str, text: str) -> PaperKnowledge:
        """Call 3: Extract inter-paper relations from related work."""
        prompt = f"""Analyze the related work section and extract relationships between methods and concepts.

{text[:4000]}

Extract:
1. **relations**: Relationships between concepts/methods. Each MUST have non-empty "source" and "target" fields, and "relation_type" from: IMPROVES, EXTENDS, CONTRADICTS, COMPARES, USES, BUILDS_ON, MOTIVATED_BY
2. **methods**: Any methods described with their relationships

Focus on how different approaches relate to each other."""

        result = self.llm.generate_structured(
            prompt=prompt,
            response_model=PaperKnowledge,
            system_prompt=SYSTEM_PROMPT
        )
        result.paper_id = paper_id
        return result
