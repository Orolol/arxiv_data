"""Orchestrator session CRUD, chat storage, and fleet control."""

import uuid
from datetime import datetime
from typing import Optional
import structlog

from src.storage.database import Database
from src.services.agent_service import AgentService
from src.models.orchestrator_models import OrchestratorSessionStatus

logger = structlog.get_logger(__name__)


class OrchestratorService:
    """Session CRUD, chat message storage, fleet control."""

    def __init__(self, db: Database, agent_service: AgentService):
        self.db = db
        self.agent_service = agent_service

    def create_session(self, research_goal: str = "",
                       global_token_budget: int = 0,
                       global_step_budget: int = 0) -> dict:
        session_id = f"osess_{uuid.uuid4().hex[:12]}"
        self.db.insert_orchestrator_session(
            session_id=session_id,
            research_goal=research_goal,
            global_token_budget=global_token_budget,
            global_step_budget=global_step_budget,
        )
        logger.info("orchestrator_session_created", session_id=session_id, goal=research_goal[:100])
        return self.db.get_orchestrator_session(session_id)

    def get_session(self, session_id: str) -> Optional[dict]:
        return self.db.get_orchestrator_session(session_id)

    def list_sessions(self, status: Optional[str] = None,
                      limit: int = 20, offset: int = 0) -> tuple[list[dict], int]:
        return self.db.list_orchestrator_sessions(status=status, limit=limit, offset=offset)

    def update_session(self, session_id: str, **kwargs) -> Optional[dict]:
        self.db.update_orchestrator_session(session_id, **kwargs)
        return self.db.get_orchestrator_session(session_id)

    def add_message(self, session_id: str, role: str, content: str,
                    metadata: Optional[dict] = None) -> dict:
        msg_id = f"cmsg_{uuid.uuid4().hex[:12]}"
        self.db.insert_chat_message(msg_id, session_id, role, content, metadata)
        return {
            "id": msg_id, "session_id": session_id, "role": role,
            "content": content, "metadata": metadata,
            "timestamp": datetime.now().isoformat(),
        }

    def get_messages(self, session_id: str, limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
        return self.db.get_chat_messages(session_id, limit=limit, offset=offset)

    def get_or_create_active_session(self, research_goal: str = "",
                                      global_token_budget: int = 0,
                                      global_step_budget: int = 0) -> dict:
        """Return existing active session or create a new one (singleton enforcement)."""
        session = self.db.get_active_orchestrator_session()
        if session:
            return session
        return self.create_session(
            research_goal=research_goal,
            global_token_budget=global_token_budget,
            global_step_budget=global_step_budget,
        )

    def get_session_agents(self, session_id: str) -> list[dict]:
        """Get all agent runs for a session."""
        return self.db.get_agent_runs_by_session(session_id)

    # Fleet control

    def pause_all(self, session_id: str) -> dict:
        """Stop all running agents for this session."""
        agents = self.db.get_agent_runs_by_session(session_id)
        paused_ids = []
        for agent in agents:
            if agent["status"] in ("running", "pending"):
                try:
                    self.agent_service.stop_run(agent["id"])
                    paused_ids.append(agent["id"])
                except ValueError:
                    pass
        self.db.update_orchestrator_session(session_id, status="paused")
        logger.info("orchestrator_pause_all", session_id=session_id, paused_count=len(paused_ids))
        return {"paused_count": len(paused_ids), "agent_run_ids": paused_ids}

    def resume_all(self, session_id: str) -> dict:
        """Create new runs continuing stopped agents' work."""
        agents = self.db.get_agent_runs_by_session(session_id)
        new_ids = []
        for agent in agents:
            if agent["status"] == "stopped":
                remaining_steps = max(1, agent["step_budget"] - agent["steps_taken"])
                remaining_tokens = max(1000, agent["token_budget"] - agent["tokens_used"])
                new_run = self.agent_service.create_run(
                    agent_id=agent["agent_id"],
                    directive=agent["directive"],
                    step_budget=remaining_steps,
                    token_budget=remaining_tokens,
                    config=agent.get("config"),
                )
                # Link new run to orchestrator session
                self.db.update_agent_run(new_run["id"], orchestrator_session_id=session_id)
                new_ids.append(new_run["id"])

        # Update session agent_run_ids
        session = self.db.get_orchestrator_session(session_id)
        if session:
            all_ids = session.get("agent_run_ids", []) + new_ids
            self.db.update_orchestrator_session(session_id, agent_run_ids=all_ids, status="active")

        logger.info("orchestrator_resume_all", session_id=session_id, resumed_count=len(new_ids))
        return {"resumed_count": len(new_ids), "new_agent_run_ids": new_ids}

    def stop_all(self, session_id: str) -> dict:
        """Permanently stop all agents."""
        agents = self.db.get_agent_runs_by_session(session_id)
        stopped_ids = []
        total_tokens = 0
        total_steps = 0
        for agent in agents:
            if agent["status"] in ("running", "pending"):
                try:
                    self.agent_service.stop_run(agent["id"])
                    stopped_ids.append(agent["id"])
                except ValueError:
                    pass
            total_tokens += agent.get("tokens_used", 0)
            total_steps += agent.get("steps_taken", 0)

        self.db.update_orchestrator_session(
            session_id, status="completed",
            total_tokens_used=total_tokens, total_steps_used=total_steps,
        )
        logger.info("orchestrator_stop_all", session_id=session_id, stopped_count=len(stopped_ids))
        return {
            "stopped_count": len(stopped_ids),
            "total_tokens_consumed": total_tokens,
            "total_steps_taken": total_steps,
        }
