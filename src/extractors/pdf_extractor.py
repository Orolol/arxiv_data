import json
import re
from pathlib import Path
from typing import Optional
from dataclasses import dataclass
import logging

from config.settings import settings
from src.storage.database import Database, Chunk, EnrichedChunk
from src.extractors.entity_extractor import EntityExtractor, ExtractedEntities

logger = logging.getLogger(__name__)


@dataclass
class ExtractionResult:
    """Result of PDF extraction."""
    paper_id: str
    markdown: str
    sections: dict[str, str]
    metadata: dict
    success: bool
    error: Optional[str] = None


class PDFExtractor:
    """Extract text from PDFs using Docling (IBM) with GPU acceleration."""

    # Common section headers in scientific papers
    SECTION_PATTERNS = [
        (r"^#+\s*(abstract|summary)\s*$", "abstract"),
        (r"^#+\s*(introduction|background)\s*$", "introduction"),
        (r"^#+\s*(related\s*work|literature\s*review|prior\s*work)\s*$", "related_work"),
        (r"^#+\s*(method|methodology|approach|methods)\s*$", "methodology"),
        (r"^#+\s*(experiment|experiments|evaluation|results)\s*$", "results"),
        (r"^#+\s*(discussion)\s*$", "discussion"),
        (r"^#+\s*(conclusion|conclusions|summary|concluding\s*remarks)\s*$", "conclusion"),
        (r"^#+\s*(acknowledge|acknowledgements|acknowledgments)\s*$", "acknowledgements"),
        (r"^#+\s*(reference|references|bibliography)\s*$", "references"),
        (r"^#+\s*(appendix|appendices|supplementary)\s*$", "appendix"),
    ]

    def __init__(
        self,
        db: Optional[Database] = None,
        use_gpu: bool = True,
        enable_entity_extraction: bool = True,
        use_llm_for_classification: bool = False
    ):
        self.db = db or Database()
        self.use_gpu = use_gpu
        self._converter = None

        # Entity extraction
        self.enable_entity_extraction = enable_entity_extraction and settings.enable_entity_extraction
        self.entity_extractor = None
        if self.enable_entity_extraction:
            self.entity_extractor = EntityExtractor(
                use_llm=use_llm_for_classification or settings.use_llm_for_classification,
                llm_model=settings.entity_extraction_llm
            )

    def _get_converter(self):
        """Lazy load Docling converter with GPU acceleration."""
        if self._converter is None:
            try:
                from docling.document_converter import DocumentConverter
                from docling.datamodel.pipeline_options import PdfPipelineOptions, AcceleratorOptions
                from docling.datamodel.base_models import InputFormat
                from docling.document_converter import PdfFormatOption

                # Configure accelerator options
                accelerator_device = "cpu"
                if self.use_gpu:
                    try:
                        import torch
                        if torch.cuda.is_available():
                            accelerator_device = "cuda"
                            logger.info(f"Docling using GPU: {torch.cuda.get_device_name(0)}")
                        else:
                            logger.info("CUDA not available, using CPU")
                    except ImportError:
                        logger.info("PyTorch not found, using CPU")

                # Configure pipeline for GPU acceleration
                pipeline_options = PdfPipelineOptions()
                pipeline_options.do_ocr = True
                pipeline_options.do_table_structure = True
                pipeline_options.accelerator_options = AcceleratorOptions(
                    device=accelerator_device,
                    num_threads=4
                )

                self._converter = DocumentConverter(
                    format_options={
                        InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)
                    }
                )
                logger.info("Docling converter initialized")

            except ImportError as e:
                logger.error(f"Docling not installed: {e}")
                raise ImportError(
                    "docling is required for PDF extraction. "
                    "Install with: pip install docling"
                )
        return self._converter

    def extract_pdf(self, pdf_path: Path, paper_id: str) -> ExtractionResult:
        """
        Extract text from a PDF file using Docling.

        Args:
            pdf_path: Path to the PDF file
            paper_id: arXiv paper ID

        Returns:
            ExtractionResult with markdown text and sections
        """
        if not pdf_path.exists():
            return ExtractionResult(
                paper_id=paper_id,
                markdown="",
                sections={},
                metadata={},
                success=False,
                error=f"PDF not found: {pdf_path}"
            )

        try:
            converter = self._get_converter()

            # Convert PDF to document
            result = converter.convert(str(pdf_path))

            # Export to markdown
            markdown_text = result.document.export_to_markdown()

            # Extract metadata
            metadata = {}
            if hasattr(result.document, 'metadata'):
                metadata = dict(result.document.metadata) if result.document.metadata else {}

            # Parse sections from markdown
            sections = self._parse_sections(markdown_text)

            return ExtractionResult(
                paper_id=paper_id,
                markdown=markdown_text,
                sections=sections,
                metadata=metadata,
                success=True
            )

        except Exception as e:
            logger.error(f"Failed to extract {pdf_path}: {e}")
            return ExtractionResult(
                paper_id=paper_id,
                markdown="",
                sections={},
                metadata={},
                success=False,
                error=str(e)
            )

    def _parse_sections(self, markdown: str) -> dict[str, str]:
        """
        Parse markdown into sections based on headers.

        Args:
            markdown: Full markdown text

        Returns:
            Dict mapping section names to content
        """
        sections = {}
        current_section = "preamble"
        current_content = []

        lines = markdown.split("\n")

        for line in lines:
            # Check if line is a section header
            matched_section = None
            for pattern, section_name in self.SECTION_PATTERNS:
                if re.match(pattern, line.strip(), re.IGNORECASE):
                    matched_section = section_name
                    break

            if matched_section:
                # Save previous section
                if current_content:
                    content = "\n".join(current_content).strip()
                    if content:
                        sections[current_section] = content

                current_section = matched_section
                current_content = []
            else:
                current_content.append(line)

        # Save last section
        if current_content:
            content = "\n".join(current_content).strip()
            if content:
                sections[current_section] = content

        return sections

    def save_extraction(
        self,
        result: ExtractionResult,
        save_markdown: bool = True
    ) -> Optional[Path]:
        """
        Save extraction result to file and update database.

        Args:
            result: ExtractionResult to save
            save_markdown: Whether to save markdown file

        Returns:
            Path to saved markdown file, or None
        """
        if not result.success:
            self.db.update_extraction_status(result.paper_id, "failed")
            return None

        # Get paper info for directory structure
        paper = self.db.get_paper(result.paper_id)
        if not paper:
            return None

        date_str = paper.published_date[:7] if paper.published_date else "unknown"
        markdown_dir = settings.markdown_dir / date_str
        markdown_dir.mkdir(parents=True, exist_ok=True)

        markdown_path = None

        if save_markdown:
            # Save markdown
            markdown_path = markdown_dir / f"{result.paper_id}.md"
            with open(markdown_path, "w", encoding="utf-8") as f:
                f.write(result.markdown)

            # Save metadata as JSON
            meta_path = markdown_dir / f"{result.paper_id}.json"
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump({
                    "paper_id": result.paper_id,
                    "sections": list(result.sections.keys()),
                    "metadata": result.metadata
                }, f, indent=2, default=str)

        # Update database
        self.db.update_extraction_status(
            result.paper_id,
            "completed",
            str(markdown_path) if markdown_path else None
        )

        return markdown_path

    def create_chunks(
        self,
        result: ExtractionResult,
        paper: Optional[object] = None
    ) -> list[Chunk]:
        """
        Create text chunks from extraction result.

        Args:
            result: ExtractionResult to chunk
            paper: Optional Paper object for abstract

        Returns:
            List of Chunk objects
        """
        chunks = []
        chunk_index = 0

        # Add abstract as first chunk (from paper metadata if available)
        if paper and paper.abstract:
            chunks.append(Chunk(
                paper_id=result.paper_id,
                chunk_index=chunk_index,
                chunk_type="abstract",
                content=paper.abstract,
                token_count=self._estimate_tokens(paper.abstract)
            ))
            chunk_index += 1
        elif "abstract" in result.sections:
            chunks.append(Chunk(
                paper_id=result.paper_id,
                chunk_index=chunk_index,
                chunk_type="abstract",
                content=result.sections["abstract"],
                token_count=self._estimate_tokens(result.sections["abstract"])
            ))
            chunk_index += 1

        # Process each section
        for section_name, content in result.sections.items():
            if section_name in ("abstract", "references", "acknowledgements", "preamble"):
                continue

            section_chunks = self._chunk_text(
                content,
                max_tokens=settings.chunk_size,
                overlap_tokens=settings.chunk_overlap
            )

            for i, chunk_text in enumerate(section_chunks):
                chunk_type = section_name if len(section_chunks) == 1 else f"{section_name}_{i}"
                chunks.append(Chunk(
                    paper_id=result.paper_id,
                    chunk_index=chunk_index,
                    chunk_type=chunk_type,
                    content=chunk_text,
                    token_count=self._estimate_tokens(chunk_text)
                ))
                chunk_index += 1

        return chunks

    def create_hierarchical_chunks(
        self,
        result: ExtractionResult,
        paper: Optional[object] = None
    ) -> list[EnrichedChunk]:
        """
        Create hierarchical chunks with three levels:
        - summary: Paper-level summary (abstract + key contributions)
        - section: Section-level chunks with semantic boundaries
        - atomic: Atomic facts/propositions for fine-grained search

        Args:
            result: ExtractionResult to chunk
            paper: Optional Paper object for metadata

        Returns:
            List of EnrichedChunk objects
        """
        chunks = []
        chunk_counters = {"summary": 0, "section": 0, "atomic": 0}

        # Level 1: Paper Summary
        summary_chunk = self._create_summary_chunk(result, paper, chunk_counters)
        if summary_chunk:
            chunks.append(summary_chunk)

        # Level 2: Section Chunks
        section_chunks = self._create_section_chunks(result, paper, chunk_counters)
        chunks.extend(section_chunks)

        # Level 3: Atomic Facts (only if enabled and entity extraction is available)
        if settings.extract_atomic_facts and self.entity_extractor:
            atomic_chunks = self._create_atomic_chunks(result, paper, section_chunks, chunk_counters)
            chunks.extend(atomic_chunks)

        return chunks

    def _create_summary_chunk(
        self,
        result: ExtractionResult,
        paper: Optional[object],
        counters: dict
    ) -> Optional[EnrichedChunk]:
        """Create a paper-level summary chunk."""
        # Build summary from abstract + introduction highlights
        summary_parts = []

        # Add abstract
        abstract = None
        if paper and paper.abstract:
            abstract = paper.abstract
        elif "abstract" in result.sections:
            abstract = result.sections["abstract"]

        if abstract:
            summary_parts.append(abstract)

        # Add first paragraph of introduction if available (for context)
        if "introduction" in result.sections:
            intro = result.sections["introduction"]
            # Get first paragraph
            first_para = intro.split("\n\n")[0]
            if first_para and len(first_para) > 100:
                summary_parts.append(first_para[:settings.summary_chunk_max_tokens * 4 - len(abstract or "")])

        if not summary_parts:
            return None

        content = "\n\n".join(summary_parts)

        # Extract entities for summary
        entities = ExtractedEntities()
        if self.entity_extractor:
            entities = self.entity_extractor.extract_entities(
                content,
                section_type="abstract",
                paper_title=paper.title if paper else None
            )

        chunk_id = f"{result.paper_id}_summary_{counters['summary']}"
        counters["summary"] += 1

        return EnrichedChunk(
            id=chunk_id,
            paper_id=result.paper_id,
            chunk_level="summary",
            section_type="abstract",
            content=content,
            token_count=self._estimate_tokens(content),
            techniques=entities.techniques,
            models_mentioned=entities.models_mentioned,
            benchmarks=entities.benchmarks,
            metrics=entities.metrics,
            contribution_type="core",  # Summary is always core
            is_key_result=bool(entities.metrics),  # Key result if it has metrics
        )

    def _create_section_chunks(
        self,
        result: ExtractionResult,
        paper: Optional[object],
        counters: dict
    ) -> list[EnrichedChunk]:
        """Create section-level chunks with semantic boundaries."""
        chunks = []

        # Skip these sections for section-level chunks
        skip_sections = {"abstract", "references", "acknowledgements", "preamble"}

        for section_name, content in result.sections.items():
            if section_name in skip_sections:
                continue

            # Split section by semantic boundaries (experiments, methods, etc.)
            sub_sections = self._split_by_semantic_boundaries(content, section_name)

            for sub_idx, sub_content in enumerate(sub_sections):
                if len(sub_content.strip()) < settings.min_chunk_size * 4:
                    continue

                # Extract entities for this section chunk
                entities = ExtractedEntities()
                if self.entity_extractor:
                    entities = self.entity_extractor.extract_entities(
                        sub_content,
                        section_type=section_name,
                        paper_title=paper.title if paper else None
                    )

                section_type = f"{section_name}_{sub_idx}" if len(sub_sections) > 1 else section_name
                chunk_id = f"{result.paper_id}_section_{counters['section']}"
                counters["section"] += 1

                chunks.append(EnrichedChunk(
                    id=chunk_id,
                    paper_id=result.paper_id,
                    chunk_level="section",
                    section_type=section_type,
                    content=sub_content,
                    token_count=self._estimate_tokens(sub_content),
                    techniques=entities.techniques,
                    models_mentioned=entities.models_mentioned,
                    benchmarks=entities.benchmarks,
                    metrics=entities.metrics,
                    contribution_type=entities.contribution_type,
                    is_key_result=entities.is_key_result,
                ))

        return chunks

    def _split_by_semantic_boundaries(
        self,
        content: str,
        section_name: str
    ) -> list[str]:
        """
        Split content by semantic boundaries appropriate for the section type.

        For results sections: split by experiment/table/figure
        For methodology: split by component/step
        For others: split by paragraph groups
        """
        max_tokens = settings.section_chunk_max_tokens
        max_chars = max_tokens * 4

        # If content is small enough, return as-is
        if len(content) <= max_chars:
            return [content]

        section_lower = section_name.lower()

        # Results sections: try to split by experiments/tables
        if "result" in section_lower or "experiment" in section_lower or "evaluation" in section_lower:
            # Look for table/figure references or experiment markers
            patterns = [
                r"(?=Table\s+\d+)",
                r"(?=Figure\s+\d+)",
                r"(?=\d+\.\d+\s+[A-Z])",  # Subsection numbering
                r"(?=\*\*[^*]+\*\*)",  # Bold headers
                r"(?=###?\s+)",  # Markdown headers
            ]

            for pattern in patterns:
                parts = re.split(pattern, content, flags=re.IGNORECASE)
                if len(parts) > 1:
                    # Merge small parts
                    return self._merge_small_parts(parts, max_chars)

        # Methodology: split by component/step markers
        if "method" in section_lower or "approach" in section_lower:
            patterns = [
                r"(?=\d+\.\d+\s+)",  # Subsection numbering
                r"(?=###?\s+)",  # Markdown headers
                r"(?=\*\*[^*]+\*\*)",  # Bold headers
            ]

            for pattern in patterns:
                parts = re.split(pattern, content)
                if len(parts) > 1:
                    return self._merge_small_parts(parts, max_chars)

        # Default: split by paragraph groups
        paragraphs = content.split("\n\n")
        return self._merge_small_parts(paragraphs, max_chars)

    def _merge_small_parts(
        self,
        parts: list[str],
        max_chars: int,
        min_chars: int = 200
    ) -> list[str]:
        """Merge small parts into reasonable chunks."""
        result = []
        current = ""

        for part in parts:
            part = part.strip()
            if not part:
                continue

            if not current:
                current = part
            elif len(current) + len(part) + 2 <= max_chars:
                current += "\n\n" + part
            else:
                if len(current) >= min_chars:
                    result.append(current)
                current = part

        if current and len(current) >= min_chars:
            result.append(current)
        elif current and result:
            # Append small remaining to last chunk if possible
            if len(result[-1]) + len(current) + 2 <= max_chars * 1.2:  # Allow slight overflow
                result[-1] += "\n\n" + current
            else:
                result.append(current)
        elif current:
            result.append(current)

        return result if result else ["\n\n".join(parts)]

    def _create_atomic_chunks(
        self,
        result: ExtractionResult,
        paper: Optional[object],
        section_chunks: list[EnrichedChunk],
        counters: dict
    ) -> list[EnrichedChunk]:
        """
        Create atomic fact chunks from section chunks.

        Atomic facts are fine-grained propositions like:
        - "DeltaNet achieves 85.3% on GLUE"
        - "Model uses 8 experts with top-2 routing"
        """
        atomic_chunks = []

        for section_chunk in section_chunks:
            # Only create atomic facts for results/methodology sections
            if not any(kw in section_chunk.section_type.lower()
                      for kw in ["result", "experiment", "evaluation", "method", "approach"]):
                continue

            # Skip if no entities extracted
            if not (section_chunk.models_mentioned or section_chunk.benchmarks or section_chunk.metrics):
                continue

            # Extract atomic facts using entity extractor
            if self.entity_extractor:
                entities = ExtractedEntities(
                    techniques=section_chunk.techniques,
                    models_mentioned=section_chunk.models_mentioned,
                    benchmarks=section_chunk.benchmarks,
                    metrics=section_chunk.metrics,
                    contribution_type=section_chunk.contribution_type,
                    is_key_result=section_chunk.is_key_result
                )

                facts = self.entity_extractor.extract_atomic_facts(
                    section_chunk.content,
                    entities
                )

                for fact in facts:
                    fact_content = fact.get("text", "")
                    if not fact_content or len(fact_content) < settings.atomic_chunk_min_tokens * 4:
                        continue

                    chunk_id = f"{result.paper_id}_atomic_{counters['atomic']}"
                    counters["atomic"] += 1

                    atomic_chunks.append(EnrichedChunk(
                        id=chunk_id,
                        paper_id=result.paper_id,
                        chunk_level="atomic",
                        section_type=section_chunk.section_type,
                        content=fact_content,
                        token_count=self._estimate_tokens(fact_content),
                        techniques=[fact.get("technique")] if fact.get("technique") else [],
                        models_mentioned=[fact.get("model")] if fact.get("model") else [],
                        benchmarks=[fact.get("benchmark")] if fact.get("benchmark") else [],
                        metrics={fact.get("metric"): fact.get("value")} if fact.get("metric") and fact.get("value") else {},
                        contribution_type=section_chunk.contribution_type,
                        is_key_result=fact.get("type") == "benchmark_result",
                    ))

        return atomic_chunks

    def _chunk_text(
        self,
        text: str,
        max_tokens: int = 1024,
        overlap_tokens: int = 100
    ) -> list[str]:
        """
        Split text into chunks with overlap.

        Args:
            text: Text to chunk
            max_tokens: Maximum tokens per chunk
            overlap_tokens: Overlap between chunks

        Returns:
            List of text chunks
        """
        # Rough estimate: 1 token ≈ 4 characters
        max_chars = max_tokens * 4
        overlap_chars = overlap_tokens * 4

        if len(text) <= max_chars:
            return [text] if text.strip() else []

        chunks = []
        start = 0

        while start < len(text):
            end = start + max_chars

            # Try to break at paragraph or sentence
            if end < len(text):
                # Look for paragraph break
                para_break = text.rfind("\n\n", start, end)
                if para_break > start + max_chars // 2:
                    end = para_break

                else:
                    # Look for sentence break
                    for sep in [". ", "? ", "! ", "\n"]:
                        sent_break = text.rfind(sep, start, end)
                        if sent_break > start + max_chars // 2:
                            end = sent_break + len(sep)
                            break

            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)

            # Move start with overlap
            start = end - overlap_chars if end < len(text) else len(text)

        return chunks

    def _estimate_tokens(self, text: str) -> int:
        """Rough estimate of token count."""
        return len(text) // 4

    def process_paper(
        self,
        paper_id: str,
        save_markdown: bool = True,
        create_chunks: bool = True,
        use_hierarchical: bool = True
    ) -> tuple[Optional[ExtractionResult], list]:
        """
        Full processing pipeline for a paper.

        Args:
            paper_id: arXiv paper ID
            save_markdown: Whether to save markdown
            create_chunks: Whether to create chunks
            use_hierarchical: Whether to use hierarchical chunking (v2)

        Returns:
            Tuple of (ExtractionResult, list of Chunks or EnrichedChunks)
        """
        paper = self.db.get_paper(paper_id)
        if not paper:
            logger.error(f"Paper not found: {paper_id}")
            return None, []

        if not paper.pdf_path:
            logger.error(f"No PDF path for paper: {paper_id}")
            return None, []

        pdf_path = Path(paper.pdf_path)
        result = self.extract_pdf(pdf_path, paper_id)

        if save_markdown:
            self.save_extraction(result)

        chunks = []
        if create_chunks and result.success:
            # Use hierarchical chunking if enabled
            use_hierarchical = use_hierarchical and settings.enable_hierarchical_chunking

            if use_hierarchical:
                chunks = self.create_hierarchical_chunks(result, paper)

                # Save enriched chunks to database
                if chunks:
                    self.db.delete_enriched_chunks_by_paper(paper_id)
                    self.db.insert_enriched_chunks(chunks)

                    logger.info(
                        f"Created {len(chunks)} hierarchical chunks for {paper_id}: "
                        f"{sum(1 for c in chunks if c.chunk_level == 'summary')} summary, "
                        f"{sum(1 for c in chunks if c.chunk_level == 'section')} section, "
                        f"{sum(1 for c in chunks if c.chunk_level == 'atomic')} atomic"
                    )
            else:
                # Legacy chunking
                chunks = self.create_chunks(result, paper)

                # Save chunks to database
                if chunks:
                    self.db.delete_chunks_by_paper(paper_id)
                    self.db.insert_chunks(chunks)

        return result, chunks

    def batch_process(
        self,
        paper_ids: list[str],
        progress_callback: Optional[callable] = None,
        use_hierarchical: bool = True
    ) -> dict:
        """
        Process multiple papers.

        Args:
            paper_ids: List of paper IDs to process
            progress_callback: Optional callback(paper_id, status)
            use_hierarchical: Whether to use hierarchical chunking (v2)

        Returns:
            Stats dict
        """
        stats = {
            "success": 0,
            "failed": 0,
            "skipped": 0,
            "chunks_created": 0,
            "summary_chunks": 0,
            "section_chunks": 0,
            "atomic_chunks": 0
        }

        for paper_id in paper_ids:
            try:
                paper = self.db.get_paper(paper_id)

                if not paper or not paper.pdf_path:
                    stats["skipped"] += 1
                    continue

                if paper.extraction_status == "completed":
                    stats["skipped"] += 1
                    continue

                result, chunks = self.process_paper(
                    paper_id,
                    use_hierarchical=use_hierarchical
                )

                if result and result.success:
                    stats["success"] += 1
                    stats["chunks_created"] += len(chunks)

                    # Count by level if hierarchical
                    if use_hierarchical and chunks:
                        for chunk in chunks:
                            if hasattr(chunk, 'chunk_level'):
                                if chunk.chunk_level == "summary":
                                    stats["summary_chunks"] += 1
                                elif chunk.chunk_level == "section":
                                    stats["section_chunks"] += 1
                                elif chunk.chunk_level == "atomic":
                                    stats["atomic_chunks"] += 1

                    if progress_callback:
                        progress_callback(paper_id, "completed")
                else:
                    stats["failed"] += 1
                    if progress_callback:
                        progress_callback(paper_id, "failed")

            except Exception as e:
                logger.error(f"Error processing {paper_id}: {e}")
                stats["failed"] += 1

        return stats
