"""Pydantic models for the research orchestrator structured LLM outputs."""

from pydantic import BaseModel, Field, field_validator
from typing import Optional, Any
from enum import Enum


class ChatMessageRole(str, Enum):
    user = "user"
    orchestrator = "orchestrator"
    system = "system"


class OrchestratorSessionStatus(str, Enum):
    active = "active"
    paused = "paused"
    completed = "completed"


class SubTopicStatus(str, Enum):
    pending = "pending"
    active = "active"
    completed = "completed"
    cancelled = "cancelled"


class SubTopic(BaseModel):
    """A single sub-topic in the research plan."""
    id: str = Field(..., description="Sub-topic ID, format: st_NNN")
    description: str = Field(..., description="Description of the sub-topic to explore")
    priority: int = Field(default=1, ge=1, le=10, description="Priority (1=highest)")
    agent_run_id: Optional[str] = Field(None, description="Assigned agent run ID if spawned")
    allocated_token_budget: int = Field(default=0, description="Token budget allocated to this sub-topic")
    allocated_step_budget: int = Field(default=10, description="Step budget allocated to this sub-topic")
    status: SubTopicStatus = Field(default=SubTopicStatus.pending, description="Current status")


class ResearchPlan(BaseModel):
    """The orchestrator's decomposition of a research goal into sub-topics."""
    sub_topics: list[SubTopic] = Field(default_factory=list, description="List of sub-topics")
    version: int = Field(default=1, description="Plan version number")
    last_updated: Optional[str] = Field(None, description="ISO timestamp of last update")


class OrchestratorActionType(str, Enum):
    decompose_goal = "decompose_goal"
    update_plan = "update_plan"
    spawn_agent = "spawn_agent"
    stop_agent = "stop_agent"
    pause_all = "pause_all"
    resume_all = "resume_all"
    stop_all = "stop_all"
    stop_agent_by_topic = "stop_agent_by_topic"
    synthesize = "synthesize"
    none = "none"


class OrchestratorAction(BaseModel):
    """A single action the orchestrator wants to take."""
    action_type: OrchestratorActionType = Field(..., description="Type of action to execute")
    sub_topic_id: Optional[str] = Field(None, description="Sub-topic ID for targeted actions")
    agent_run_id: Optional[str] = Field(None, description="Agent run ID for agent-specific actions")
    parameters: Optional[dict] = Field(None, description="Additional parameters for the action")


class OrchestratorResponse(BaseModel):
    """Structured response from the orchestrator LLM."""
    chat_message: str = Field(..., description="Message to display to the user in chat")
    actions: list[OrchestratorAction] = Field(
        default_factory=list,
        description="Actions to execute (spawn_agent, stop_agent, update_plan, synthesize, etc.)"
    )
    research_plan: Optional[ResearchPlan] = Field(
        None,
        description="Updated research plan if decompose_goal or update_plan action"
    )

    @field_validator("actions", mode="before")
    @classmethod
    def coerce_actions(cls, v: Any) -> Any:
        """Handle LLMs returning actions as plain strings instead of objects."""
        if not isinstance(v, list):
            return v
        result = []
        for item in v:
            if isinstance(item, str):
                result.append({"action_type": item})
            else:
                result.append(item)
        return result

    @field_validator("research_plan", mode="before")
    @classmethod
    def coerce_research_plan(cls, v: Any) -> Any:
        """Handle LLMs returning research_plan as a plain string."""
        if v is None or isinstance(v, (dict, ResearchPlan)):
            return v
        if isinstance(v, str):
            # Parse free-text plan into sub-topics
            lines = [l.strip() for l in v.strip().split("\n") if l.strip()]
            sub_topics = []
            for i, line in enumerate(lines):
                # Strip leading numbering like "1. " or "1: " or "- "
                desc = line.lstrip("0123456789.*-) ").strip(": ").strip()
                if desc:
                    sub_topics.append({
                        "id": f"st_{i+1:03d}",
                        "description": desc,
                        "priority": i + 1,
                    })
            return {"sub_topics": sub_topics} if sub_topics else None
        return v
