import uuid
from datetime import datetime
from typing import Optional
import structlog

from src.storage.database import Database, Experiment, ExperimentStateLog
from src.services.research_service import ResearchService

logger = structlog.get_logger(__name__)

# Valid state transitions: from_state -> set of valid to_states
VALID_TRANSITIONS = {
    "proposed": {"claimed"},
    "claimed": {"in_progress", "proposed"},  # proposed via release_claim
    "in_progress": {"completed", "failed"},
}


class ExperimentService:
    def __init__(self, db: Database, research_service: ResearchService):
        self.db = db
        self.research_service = research_service

    def _validate_transition(self, current_state: str, new_state: str) -> None:
        allowed = VALID_TRANSITIONS.get(current_state, set())
        if new_state not in allowed:
            raise ValueError(
                f"Invalid state transition: {current_state} -> {new_state}. "
                f"Allowed transitions from '{current_state}': {allowed}"
            )

    def _log_transition(self, experiment_id: str, from_state: Optional[str],
                        to_state: str, agent_id: Optional[str] = None,
                        metadata: Optional[dict] = None) -> None:
        log_entry = ExperimentStateLog(
            experiment_id=experiment_id,
            from_state=from_state,
            to_state=to_state,
            agent_id=agent_id,
            metadata=metadata or {}
        )
        self.db.insert_experiment_state_log(log_entry)
        self.db.log_activity(
            "experiment_state_change",
            agent_id=agent_id,
            entity_type="experiment",
            entity_id=experiment_id,
            details={"from_state": from_state, "to_state": to_state, **(metadata or {})}
        )

    def create_experiment(self, agent_id: str, proposal_item_id: str,
                          hypothesis: str, methodology: str,
                          config: Optional[dict] = None) -> Experiment:
        # Ensure agent exists
        self.db.ensure_agent(agent_id)

        # Validate proposal exists
        proposal = self.db.get_research_item(proposal_item_id)
        if not proposal:
            raise ValueError(f"Proposal item not found: {proposal_item_id}")

        experiment_id = f"exp_{uuid.uuid4().hex[:12]}"
        experiment = Experiment(
            id=experiment_id,
            proposal_item_id=proposal_item_id,
            state="proposed",
            hypothesis=hypothesis,
            methodology=methodology,
            config=config or {}
        )

        self.db.insert_experiment(experiment)
        self._log_transition(experiment_id, None, "proposed", agent_id,
                             {"action": "created", "proposal_item_id": proposal_item_id})

        logger.info("experiment_created", experiment_id=experiment_id, agent_id=agent_id)
        return self.db.get_experiment(experiment_id)

    def claim_experiment(self, experiment_id: str, agent_id: str) -> Experiment:
        self.db.ensure_agent(agent_id)
        experiment = self.db.get_experiment(experiment_id)
        if not experiment:
            raise ValueError(f"Experiment not found: {experiment_id}")

        self._validate_transition(experiment.state, "claimed")

        self.db.update_experiment(experiment_id, state="claimed", claimed_by_agent_id=agent_id)
        self._log_transition(experiment_id, experiment.state, "claimed", agent_id)

        logger.info("experiment_claimed", experiment_id=experiment_id, agent_id=agent_id)
        return self.db.get_experiment(experiment_id)

    def start_experiment(self, experiment_id: str, agent_id: str) -> Experiment:
        experiment = self.db.get_experiment(experiment_id)
        if not experiment:
            raise ValueError(f"Experiment not found: {experiment_id}")

        self._validate_transition(experiment.state, "in_progress")

        if experiment.claimed_by_agent_id != agent_id:
            raise ValueError(
                f"Experiment is claimed by {experiment.claimed_by_agent_id}, not {agent_id}"
            )

        self.db.update_experiment(experiment_id, state="in_progress",
                                  started_at=datetime.now().isoformat())
        self._log_transition(experiment_id, experiment.state, "in_progress", agent_id)

        logger.info("experiment_started", experiment_id=experiment_id, agent_id=agent_id)
        return self.db.get_experiment(experiment_id)

    def complete_experiment(self, experiment_id: str, agent_id: str,
                            results_data: dict, conclusions: str) -> Experiment:
        experiment = self.db.get_experiment(experiment_id)
        if not experiment:
            raise ValueError(f"Experiment not found: {experiment_id}")

        self._validate_transition(experiment.state, "completed")

        if experiment.claimed_by_agent_id != agent_id:
            raise ValueError(
                f"Experiment is claimed by {experiment.claimed_by_agent_id}, not {agent_id}"
            )

        # Auto-create a result ResearchItem via research_service
        result = self.research_service.create_item(
            agent_id=agent_id,
            item_type="result",
            title=f"Experiment result: {experiment.hypothesis[:80]}",
            content=conclusions,
            tags=["experiment-result", f"exp:{experiment_id}"]
        )
        result_item = result["item"]

        completed_at = datetime.now().isoformat()
        self.db.update_experiment(
            experiment_id,
            state="completed",
            result_item_id=result_item.id,
            results_data=results_data,
            conclusions=conclusions,
            completed_at=completed_at
        )

        # Increment agent experiment_count
        self.db.increment_agent_counter(agent_id, "experiment_count")

        self._log_transition(experiment_id, experiment.state, "completed", agent_id,
                             {"result_item_id": result_item.id})

        logger.info("experiment_completed", experiment_id=experiment_id, agent_id=agent_id)
        return self.db.get_experiment(experiment_id)

    def fail_experiment(self, experiment_id: str, agent_id: str,
                        error_message: str) -> Experiment:
        experiment = self.db.get_experiment(experiment_id)
        if not experiment:
            raise ValueError(f"Experiment not found: {experiment_id}")

        self._validate_transition(experiment.state, "failed")

        self.db.update_experiment(experiment_id, state="failed",
                                  completed_at=datetime.now().isoformat())
        self._log_transition(experiment_id, experiment.state, "failed", agent_id,
                             {"error_message": error_message})

        logger.info("experiment_failed", experiment_id=experiment_id, agent_id=agent_id,
                     error=error_message)
        return self.db.get_experiment(experiment_id)

    def release_claim(self, experiment_id: str, agent_id: str) -> Experiment:
        experiment = self.db.get_experiment(experiment_id)
        if not experiment:
            raise ValueError(f"Experiment not found: {experiment_id}")

        self._validate_transition(experiment.state, "proposed")

        if experiment.claimed_by_agent_id != agent_id:
            raise ValueError(
                f"Experiment is claimed by {experiment.claimed_by_agent_id}, not {agent_id}"
            )

        # We need to clear claimed_by_agent_id - use a direct update since None is filtered by update_experiment
        with self.db._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE experiments SET state = 'proposed', claimed_by_agent_id = NULL, "
                "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (experiment_id,)
            )

        self._log_transition(experiment_id, experiment.state, "proposed", agent_id,
                             {"action": "release_claim"})

        logger.info("experiment_claim_released", experiment_id=experiment_id, agent_id=agent_id)
        return self.db.get_experiment(experiment_id)

    def list_experiments(self, state: Optional[str] = None, agent_id: Optional[str] = None,
                         limit: int = 20, offset: int = 0) -> tuple[list[Experiment], int]:
        return self.db.list_experiments(state=state, agent_id=agent_id, limit=limit, offset=offset)

    def detect_timed_out_experiments(self, timeout_hours: int = 24) -> list[Experiment]:
        """
        Find experiments stuck in 'in_progress' state for longer than timeout_hours
        without any update, and mark them as failed.

        This method is designed to be called as a background task to clean up
        stale experiments that may have been abandoned or crashed.

        Args:
            timeout_hours: Number of hours after which an in_progress experiment
                          with no update is considered timed out. Default: 24.

        Returns:
            List of experiments that were marked as failed due to timeout.
        """
        timed_out = []
        with self.db._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM experiments
                WHERE state = 'in_progress'
                  AND datetime(updated_at) < datetime('now', ? || ' hours')
            """, (f"-{timeout_hours}",))
            rows = cursor.fetchall()

        for row in rows:
            experiment_id = row["id"]
            agent_id = row["claimed_by_agent_id"]
            try:
                # Transition directly: in_progress -> failed is valid
                self.db.update_experiment(
                    experiment_id,
                    state="failed",
                    completed_at=datetime.now().isoformat()
                )
                self._log_transition(
                    experiment_id, "in_progress", "failed",
                    agent_id=agent_id,
                    metadata={
                        "reason": "timeout",
                        "timeout_hours": timeout_hours,
                        "message": f"Experiment timed out after {timeout_hours}h without update"
                    }
                )
                experiment = self.db.get_experiment(experiment_id)
                if experiment:
                    timed_out.append(experiment)

                logger.warning(
                    "experiment_timed_out",
                    experiment_id=experiment_id,
                    agent_id=agent_id,
                    timeout_hours=timeout_hours
                )
            except Exception as e:
                logger.error(
                    "timeout_detection_error",
                    experiment_id=experiment_id,
                    error=str(e)
                )

        if timed_out:
            logger.info("timeout_detection_complete", timed_out_count=len(timed_out))
        return timed_out

    def get_experiment_with_history(self, experiment_id: str) -> Optional[dict]:
        experiment = self.db.get_experiment(experiment_id)
        if not experiment:
            return None
        history = self.db.get_experiment_state_history(experiment_id)
        return {"experiment": experiment, "state_history": history}
