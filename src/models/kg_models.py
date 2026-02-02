"""Knowledge Graph data models for structured extraction and graph storage."""

import json
from enum import Enum
from typing import Optional
from dataclasses import dataclass, field
from pydantic import BaseModel, Field as PydanticField, field_validator, model_validator


class NodeType(str, Enum):
    CONCEPT = "concept"
    METHOD = "method"
    RESULT = "result"
    LIMITATION = "limitation"
    FUTURE_DIRECTION = "future_direction"
    DATASET = "dataset"
    METRIC = "metric"


class RelationType(str, Enum):
    IMPROVES = "IMPROVES"
    EXTENDS = "EXTENDS"
    CONTRADICTS = "CONTRADICTS"
    COMPARES = "COMPARES"
    USES = "USES"
    BUILDS_ON = "BUILDS_ON"
    MOTIVATED_BY = "MOTIVATED_BY"
    EVALUATED_ON = "EVALUATED_ON"
    ACHIEVES = "ACHIEVES"


@dataclass
class KGNode:
    """Knowledge Graph node."""
    id: str
    node_type: str  # NodeType value
    name: str
    description: str
    aliases: list[str] = field(default_factory=list)
    source_paper_ids: list[str] = field(default_factory=list)
    properties: dict = field(default_factory=dict)
    cluster_id: Optional[str] = None
    embedding_id: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


@dataclass
class KGEdge:
    """Knowledge Graph edge."""
    id: str
    source_node_id: str
    target_node_id: str
    relation_type: str  # RelationType value
    description: str
    source_paper_id: str
    confidence: float = 0.5
    evidence_chunk_ids: list[str] = field(default_factory=list)
    created_at: Optional[str] = None


@dataclass
class KGCluster:
    """Knowledge Graph cluster."""
    id: str
    name: str
    description: str = ""
    parent_cluster_id: Optional[str] = None
    node_count: int = 0
    paper_count: int = 0
    summary: str = ""
    key_findings: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    last_summary_node_count: int = 0
    embedding_id: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


# Pydantic models for LLM structured extraction output

class ExtractedClaim(BaseModel):
    text: str
    confidence: float = PydanticField(default=0.5, ge=0.0, le=1.0)
    evidence_type: str = "empirical"  # empirical, theoretical, survey


class ExtractedMethod(BaseModel):
    name: str
    description: str
    aliases: list[str] = PydanticField(default_factory=list)
    builds_on: list[str] = PydanticField(default_factory=list)


class ExtractedResult(BaseModel):
    method: str
    metric: str
    value: str
    dataset: str = ""
    baselines: list[str] = PydanticField(default_factory=list)


class ExtractedRelation(BaseModel):
    source: str
    target: str
    relation_type: str  # Should be a RelationType value
    description: str
    confidence: float = PydanticField(default=0.5, ge=0.0, le=1.0)


class PaperKnowledge(BaseModel):
    """Structured extraction output from a single paper."""
    paper_id: str
    claims: list[ExtractedClaim] = PydanticField(default_factory=list)
    methods: list[ExtractedMethod] = PydanticField(default_factory=list)
    results: list[ExtractedResult] = PydanticField(default_factory=list)
    relations: list[ExtractedRelation] = PydanticField(default_factory=list)
    limitations: list[str] = PydanticField(default_factory=list)
    future_directions: list[str] = PydanticField(default_factory=list)

    @field_validator("claims", "methods", "results", "relations", "limitations",
                     "future_directions", mode="before")
    @classmethod
    def coerce_string_to_list(cls, v):
        """Some LLMs return '[]' as a string instead of an actual list; some return [null]."""
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    v = parsed
            except (json.JSONDecodeError, ValueError):
                pass
        # Filter out None/null items (Gemini returns [null] for empty structured fields)
        if isinstance(v, list):
            return [item for item in v if item is not None]
        return v

    @field_validator("claims", mode="before")
    @classmethod
    def coerce_claim_items(cls, v):
        """Coerce string items into ExtractedClaim objects."""
        if not isinstance(v, list):
            return v
        result = []
        for item in v:
            if isinstance(item, str):
                # Parse "claim text (0.9)" or just "claim text"
                conf = 0.5
                text = item.strip()
                if text.endswith(")") and "(" in text:
                    try:
                        conf = float(text[text.rfind("(") + 1 : -1])
                        text = text[: text.rfind("(")].strip()
                    except ValueError:
                        pass
                result.append({"text": text, "confidence": conf})
            else:
                result.append(item)
        return result

    @field_validator("methods", mode="before")
    @classmethod
    def coerce_method_items(cls, v):
        """Coerce string items into ExtractedMethod objects."""
        if not isinstance(v, list):
            return v
        result = []
        for item in v:
            if isinstance(item, str):
                parts = item.split(":", 1)
                name = parts[0].strip()
                desc = parts[1].strip() if len(parts) > 1 else name
                result.append({"name": name, "description": desc})
            else:
                result.append(item)
        return result

    @field_validator("results", mode="before")
    @classmethod
    def coerce_result_items(cls, v):
        """Coerce string items into ExtractedResult objects."""
        if not isinstance(v, list):
            return v
        result = []
        for item in v:
            if isinstance(item, str):
                result.append({"method": "", "metric": "", "value": item.strip()})
            else:
                result.append(item)
        return result

    @field_validator("relations", mode="before")
    @classmethod
    def coerce_relation_items(cls, v):
        """Coerce string items like 'A IMPROVES B' into ExtractedRelation objects."""
        if not isinstance(v, list):
            return v
        valid_types = {e.value for e in RelationType}
        result = []
        for item in v:
            if isinstance(item, str):
                # Parse "Source RELATION_TYPE Target"
                parts = item.strip().split()
                matched = False
                for i, token in enumerate(parts):
                    if token in valid_types:
                        source = " ".join(parts[:i])
                        target = " ".join(parts[i + 1 :])
                        result.append({
                            "source": source,
                            "target": target,
                            "relation_type": token,
                            "description": item.strip(),
                        })
                        matched = True
                        break
                if not matched:
                    # Cannot parse — drop rather than create empty source/target
                    continue
            else:
                result.append(item)
        return result

    @model_validator(mode="after")
    def filter_empty_relations(self):
        """Drop relations with empty source or target."""
        self.relations = [
            r for r in self.relations if r.source.strip() and r.target.strip()
        ]
        return self
