"""Agent run lifecycle management — CRUD, state transitions, step logging."""

import uuid
from datetime import datetime
from typing import Optional
import structlog

from src.storage.database import Database
from src.models.agent_models import AgentRunStatus, AgentRunConfig

logger = structlog.get_logger(__name__)

# Valid state transitions
VALID_TRANSITIONS = {
    AgentRunStatus.pending: {AgentRunStatus.running, AgentRunStatus.stopped},
    AgentRunStatus.running: {AgentRunStatus.completed, AgentRunStatus.stopped, AgentRunStatus.failed},
}


class AgentService:
    """AgentRun CRUD, lifecycle management, and step logging."""

    def __init__(self, db: Database):
        self.db = db

    def create_run(self, agent_id: str, directive: str,
                   step_budget: int = 20, token_budget: int = 100000,
                   config: Optional[dict] = None) -> dict:
        """Create a new agent run in pending state."""
        # Ensure agent exists
        self.db.ensure_agent(agent_id)

        # Validate config if provided
        if config:
            AgentRunConfig.model_validate(config)

        run_id = f"arun_{uuid.uuid4().hex[:12]}"
        self.db.insert_agent_run(
            run_id=run_id, agent_id=agent_id, directive=directive,
            step_budget=step_budget, token_budget=token_budget, config=config
        )

        self.db.log_activity(
            "agent_run_created", agent_id=agent_id,
            entity_type="agent_run", entity_id=run_id,
            details={"directive": directive[:200], "step_budget": step_budget, "token_budget": token_budget}
        )

        logger.info("agent_run_created", run_id=run_id, agent_id=agent_id, directive=directive[:100])
        return self.db.get_agent_run(run_id)

    def get_run(self, run_id: str) -> Optional[dict]:
        """Get run details with step log."""
        run = self.db.get_agent_run(run_id)
        if run:
            run["log"] = self.db.get_agent_run_logs(run_id)
        return run

    def list_runs(self, agent_id: Optional[str] = None, status: Optional[str] = None,
                  limit: int = 20, offset: int = 0) -> tuple[list[dict], int]:
        """List agent runs with optional filters."""
        return self.db.list_agent_runs(agent_id=agent_id, status=status, limit=limit, offset=offset)

    def update_run_status(self, run_id: str, new_status: AgentRunStatus, **kwargs) -> Optional[dict]:
        """Transition run to a new status with validation."""
        run = self.db.get_agent_run(run_id)
        if not run:
            raise ValueError(f"Agent run not found: {run_id}")

        current = AgentRunStatus(run["status"])
        if current in VALID_TRANSITIONS:
            if new_status not in VALID_TRANSITIONS[current]:
                raise ValueError(
                    f"Invalid transition: {current.value} -> {new_status.value}. "
                    f"Allowed: {[s.value for s in VALID_TRANSITIONS[current]]}"
                )
        else:
            raise ValueError(f"Run in terminal state: {current.value}")

        update_fields = {"status": new_status.value, **kwargs}

        if new_status == AgentRunStatus.running and not run.get("started_at"):
            update_fields["started_at"] = datetime.now().isoformat()
        if new_status in (AgentRunStatus.completed, AgentRunStatus.stopped, AgentRunStatus.failed):
            update_fields["completed_at"] = datetime.now().isoformat()

        self.db.update_agent_run(run_id, **update_fields)

        self.db.log_activity(
            "agent_run_status_change", agent_id=run["agent_id"],
            entity_type="agent_run", entity_id=run_id,
            details={"from_status": current.value, "to_status": new_status.value}
        )

        logger.info("agent_run_status_changed", run_id=run_id,
                     from_status=current.value, to_status=new_status.value)
        return self.db.get_agent_run(run_id)

    def log_step(self, run_id: str, step_number: int, phase: str,
                 action_type: str, input_summary: Optional[str] = None,
                 output_summary: Optional[str] = None, tokens_used: int = 0,
                 entity_ids: Optional[list[str]] = None) -> None:
        """Log a step in the agent run and update counters."""
        self.db.insert_agent_run_log(
            run_id=run_id, step_number=step_number, phase=phase,
            action_type=action_type, input_summary=input_summary,
            output_summary=output_summary, tokens_used=tokens_used,
            entity_ids=entity_ids
        )

        # Update run counters
        run = self.db.get_agent_run(run_id)
        if run:
            self.db.update_agent_run(
                run_id,
                steps_taken=run["steps_taken"] + 1,
                tokens_used=run["tokens_used"] + tokens_used
            )

    def stop_run(self, run_id: str) -> Optional[dict]:
        """Request graceful stop of a running agent."""
        run = self.db.get_agent_run(run_id)
        if not run:
            raise ValueError(f"Agent run not found: {run_id}")

        current = AgentRunStatus(run["status"])
        if current == AgentRunStatus.pending:
            return self.update_run_status(run_id, AgentRunStatus.stopped)
        elif current == AgentRunStatus.running:
            # Mark as stopped — the loop checks this flag
            return self.update_run_status(run_id, AgentRunStatus.stopped)
        else:
            raise ValueError(f"Cannot stop run in state: {current.value}")

    def record_items_created(self, run_id: str, item_ids: list[str]) -> None:
        """Update the list of research items created during this run."""
        self.db.update_agent_run(run_id, items_created=item_ids)

    def record_experiments_created(self, run_id: str, experiment_ids: list[str]) -> None:
        """Update the list of experiments created during this run."""
        self.db.update_agent_run(run_id, experiments_created=experiment_ids)
