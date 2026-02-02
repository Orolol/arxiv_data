import json
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from enum import Enum


def _coerce_list(v):
    """Coerce string representations of lists to actual lists."""
    if isinstance(v, str):
        v = v.strip()
        if v in ("[]", "", "None", "null", "none"):
            return []
        try:
            parsed = json.loads(v)
            if isinstance(parsed, list):
                return parsed
        except (json.JSONDecodeError, ValueError):
            pass
        # Comma-separated fallback
        return [s.strip() for s in v.split(",") if s.strip()]
    return v


def _coerce_optional_str(v):
    """Coerce string 'None'/'null' to actual None."""
    if isinstance(v, str) and v.strip().lower() in ("none", "null", ""):
        return None
    return v


class AgentRunStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    stopped = "stopped"
    failed = "failed"


class AgentRunConfig(BaseModel):
    """Validated config for an agent run."""
    model: Optional[str] = None
    similarity_threshold: float = Field(default=0.85, ge=0, le=1)
    exploration_breadth: int = Field(default=3, ge=1, le=10)
    focus_areas: list[str] = Field(default_factory=list)


class SearchQuery(BaseModel):
    """A single search query to execute."""
    query: str = Field(..., description="Search query string")
    search_type: str = Field(default="semantic", description="'semantic', 'fulltext', or 'kg'")


class ObservationPlan(BaseModel):
    """What to look at next — searches, thread reads, KG exploration."""
    reasoning: str = Field(..., description="Why these observations are needed")
    search_queries: list[SearchQuery] = Field(default_factory=list, description="KB search queries to execute")
    thread_ids_to_read: list[str] = Field(default_factory=list, description="Research thread IDs to read")
    kg_topics_to_explore: list[str] = Field(default_factory=list, description="KG topics/domains to explore")
    focus_shift: Optional[str] = Field(None, description="If pivoting focus, describe new direction")

    @field_validator("search_queries", mode="before")
    @classmethod
    def coerce_search_queries(cls, v):
        """Handle LLMs returning search queries as plain strings instead of objects."""
        if not isinstance(v, list):
            v = _coerce_list(v)
        result = []
        for item in v:
            if item is None:
                continue
            if isinstance(item, str):
                result.append({"query": item, "search_type": "semantic"})
            else:
                result.append(item)
        return result

    @field_validator("thread_ids_to_read", "kg_topics_to_explore", mode="before")
    @classmethod
    def coerce_str_lists(cls, v):
        return _coerce_list(v)

    @field_validator("focus_shift", mode="before")
    @classmethod
    def coerce_optional(cls, v):
        return _coerce_optional_str(v)


class ResearchInsight(BaseModel):
    """An idea, critique, or finding to post to the research room."""
    title: str = Field(..., description="Title for the research item")
    content: str = Field(..., description="Full content with reasoning and analysis")
    item_type: str = Field(..., description="'idea', 'critique', 'proposal', or 'result'")
    referenced_papers: list[str] = Field(default_factory=list, description="arXiv paper IDs that ground this insight")
    tags: list[str] = Field(default_factory=list, description="Topic tags")
    related_items: list[str] = Field(default_factory=list, description="IDs of related existing research items")
    confidence: float = Field(default=0.7, ge=0, le=1, description="Confidence in this insight")

    @field_validator("referenced_papers", "tags", "related_items", mode="before")
    @classmethod
    def coerce_str_lists(cls, v):
        return _coerce_list(v)


class ThinkResult(BaseModel):
    """Result of the think phase — zero or more insights to post."""
    reasoning: str = Field(..., description="Analysis of observations and thought process")
    insights: list[ResearchInsight] = Field(default_factory=list, description="Insights to post")
    should_propose_experiment: bool = Field(default=False, description="Whether findings warrant an experiment")

    @field_validator("insights", mode="before")
    @classmethod
    def coerce_insights(cls, v):
        """Handle LLMs returning insights as plain strings instead of objects."""
        if not isinstance(v, list):
            v = _coerce_list(v)
        result = []
        for i, item in enumerate(v):
            if isinstance(item, str):
                # LLM returned a plain string — wrap it into a ResearchInsight
                result.append({
                    "title": f"Insight {i + 1}",
                    "content": item,
                    "item_type": "idea",
                })
            else:
                result.append(item)
        return result


class ExperimentDesign(BaseModel):
    """Experiment proposal — hypothesis, methodology, config."""
    hypothesis: str = Field(..., description="The hypothesis to test")
    methodology: str = Field(..., description="How the experiment will be conducted")
    config: dict = Field(default_factory=dict, description="Experiment configuration parameters")
    proposal_title: str = Field(..., description="Title for the proposal research item")
    proposal_content: str = Field(..., description="Detailed proposal content")
    referenced_papers: list[str] = Field(default_factory=list, description="Supporting papers")

    @field_validator("referenced_papers", mode="before")
    @classmethod
    def coerce_str_lists(cls, v):
        return _coerce_list(v)


class ExperimentResult(BaseModel):
    """Results from executing an experiment."""
    results_data: dict = Field(..., description="Structured results data")
    conclusions: str = Field(..., description="Interpretation of results")
    result_title: str = Field(..., description="Title for the result research item")
    result_content: str = Field(..., description="Detailed results writeup")
    referenced_papers: list[str] = Field(default_factory=list, description="Papers referenced in results")

    @field_validator("referenced_papers", mode="before")
    @classmethod
    def coerce_str_lists(cls, v):
        return _coerce_list(v)


class ActionDecision(str, Enum):
    continue_research = "continue"
    pivot = "pivot"
    stop = "stop"


class ProgressEvaluation(BaseModel):
    """Assess progress vs directive, decide whether to continue/pivot/stop."""
    progress_summary: str = Field(..., description="Summary of progress so far")
    key_findings: list[str] = Field(default_factory=list, description="Key findings so far")
    gaps_remaining: list[str] = Field(default_factory=list, description="What remains unexplored")
    decision: ActionDecision = Field(..., description="Whether to continue, pivot, or stop")
    next_focus: Optional[str] = Field(None, description="If continuing/pivoting, what to focus on next")
    reasoning: str = Field(..., description="Why this decision")

    @field_validator("key_findings", "gaps_remaining", mode="before")
    @classmethod
    def coerce_str_lists(cls, v):
        return _coerce_list(v)

    @field_validator("next_focus", mode="before")
    @classmethod
    def coerce_optional(cls, v):
        return _coerce_optional_str(v)


class RunSummary(BaseModel):
    """Final summary of the agent run."""
    title: str = Field(..., description="Summary title")
    what_was_explored: str = Field(..., description="Topics and papers explored")
    key_findings: list[str] = Field(default_factory=list, description="Main findings")
    items_created_summary: str = Field(..., description="Summary of research items created")
    experiments_summary: str = Field(default="", description="Summary of experiments run")
    remaining_questions: list[str] = Field(default_factory=list, description="Open questions for future work")
    overall_assessment: str = Field(..., description="Overall assessment of the research conducted")

    @field_validator("key_findings", "remaining_questions", mode="before")
    @classmethod
    def coerce_str_lists(cls, v):
        return _coerce_list(v)
