"""Event-driven orchestrator logic — LLM interaction, agent spawning, synthesis."""

import asyncio
import uuid
from datetime import datetime
from typing import Optional
import structlog

from src.storage.database import Database
from src.services.orchestrator_service import OrchestratorService
from src.services.agent_service import AgentService
from src.services.agent_loop import AgentLoop
from src.services.research_service import ResearchService
from src.services.experiment_service import ExperimentService
from src.services.kg_service import KGService
from src.services.llm_provider import LLMProvider
from src.models.orchestrator_models import (
    OrchestratorResponse, OrchestratorActionType, ResearchPlan, SubTopic, SubTopicStatus,
)

logger = structlog.get_logger(__name__)

MAX_RECENT_MESSAGES = 10
SUMMARY_THRESHOLD = 20
MAX_CONCURRENT_AGENTS = 5

ORCHESTRATOR_SYSTEM_PROMPT = """You are a research orchestrator managing a team of autonomous research agents.
Your job is to:
1. Understand the user's high-level research goal
2. Decompose it into concrete sub-topics suitable for individual agent runs
3. Spawn agents, monitor their progress, and report status
4. Synthesize cross-agent findings when requested

When the user states a research goal, respond with your understanding and propose a plan
by returning a research_plan with sub-topics. When the user confirms, use spawn_agent actions.

Always respond with a clear chat_message for the user. Use actions to take concrete steps.

Available actions:
- decompose_goal: Break a research goal into sub-topics (include research_plan in response)
- update_plan: Modify the current plan (include updated research_plan)
- spawn_agent: Launch a research agent for a sub-topic (set sub_topic_id in the action)
- stop_agent: Stop a specific agent (set agent_run_id)
- pause_all: Pause all running agents
- resume_all: Resume paused agents
- stop_all: Stop all agents permanently
- synthesize: Generate a cross-agent synthesis
- none: No action needed, just chat

If no action is needed, use action_type "none" with a single action."""


class OrchestratorLoop:
    """Event-driven orchestrator: processes messages, spawns agents, monitors status."""

    def __init__(self, db: Database, orchestrator_service: OrchestratorService,
                 agent_service: AgentService, research_service: ResearchService,
                 experiment_service: ExperimentService, kg_service: KGService,
                 llm: LLMProvider):
        self.db = db
        self.orchestrator_service = orchestrator_service
        self.agent_service = agent_service
        self.research_service = research_service
        self.experiment_service = experiment_service
        self.kg_service = kg_service
        self.llm = llm
        self._monitoring_tasks: dict[str, asyncio.Task] = {}

    async def process_message(self, session_id: str, user_message: str) -> dict:
        """Process a user message: store it, call LLM, execute actions, return response."""
        session = self.orchestrator_service.get_session(session_id)
        if not session:
            raise ValueError(f"Orchestrator session not found: {session_id}")

        # Store user message
        user_msg = self.orchestrator_service.add_message(session_id, "user", user_message)

        # Build context and call LLM
        context_prompt = self._build_context(session, user_message)
        try:
            response = self.llm.generate_structured(
                prompt=context_prompt,
                response_model=OrchestratorResponse,
                system_prompt=ORCHESTRATOR_SYSTEM_PROMPT,
            )
        except Exception as e:
            logger.error("orchestrator_llm_failed", session_id=session_id, error=str(e))
            error_msg = self.orchestrator_service.add_message(
                session_id, "orchestrator",
                f"I encountered an error processing your message. Please try again. ({e})",
            )
            return {"user_message": user_msg, "orchestrator_response": error_msg}

        # Execute actions
        action_results = await self._execute_actions(session_id, response)

        # Store orchestrator response
        metadata = {
            "actions": [a.action_type.value for a in response.actions],
            "agent_run_ids": action_results.get("agent_run_ids", []),
        }
        orch_msg = self.orchestrator_service.add_message(
            session_id, "orchestrator", response.chat_message, metadata=metadata,
        )

        # Update context summary if needed
        await self._update_summary_if_needed(session_id)

        return {"user_message": user_msg, "orchestrator_response": orch_msg}

    def _build_context(self, session: dict, current_message: str) -> str:
        """Build LLM context: plan + summary + recent messages + current message."""
        parts = []

        # Research goal
        if session.get("research_goal"):
            parts.append(f"## Research Goal\n{session['research_goal']}")

        # Current plan
        if session.get("research_plan"):
            plan = session["research_plan"]
            plan_text = "## Current Research Plan\n"
            for st in plan.get("sub_topics", []):
                status_icon = {"pending": "⏳", "active": "🔄", "completed": "✅", "cancelled": "❌"}.get(st.get("status", "pending"), "?")
                agent_info = f" (agent: {st['agent_run_id']})" if st.get("agent_run_id") else ""
                plan_text += f"- {status_icon} [{st.get('id', '?')}] {st.get('description', '')}{agent_info}\n"
            parts.append(plan_text)

        # Agent statuses
        agents = self.orchestrator_service.get_session_agents(session["id"])
        if agents:
            agent_text = "## Agent Status\n"
            for a in agents:
                agent_text += (
                    f"- {a['id']}: {a['status']} | steps: {a['steps_taken']}/{a['step_budget']} | "
                    f"tokens: {a['tokens_used']}/{a['token_budget']} | directive: {a['directive'][:80]}\n"
                )
            parts.append(agent_text)

        # Budget
        if session.get("global_token_budget", 0) > 0:
            parts.append(
                f"## Budget\nGlobal token budget: {session['global_token_budget']} | "
                f"Used: {session['total_tokens_used']} | "
                f"Global step budget: {session['global_step_budget']} | "
                f"Steps used: {session['total_steps_used']}"
            )

        # Context summary (rolling summary of older messages)
        if session.get("context_summary"):
            parts.append(f"## Conversation Summary\n{session['context_summary']}")

        # Recent messages
        messages, total = self.orchestrator_service.get_messages(session["id"], limit=MAX_RECENT_MESSAGES)
        if messages:
            recent_text = "## Recent Messages\n"
            for m in messages:
                recent_text += f"**{m['role']}**: {m['content']}\n\n"
            parts.append(recent_text)

        # Current user message
        parts.append(f"## Current User Message\n{current_message}")

        return "\n\n".join(parts)

    async def _update_summary_if_needed(self, session_id: str) -> None:
        """When message count > SUMMARY_THRESHOLD, generate rolling summary."""
        messages, total = self.orchestrator_service.get_messages(session_id, limit=1000)
        if total <= SUMMARY_THRESHOLD:
            return

        # Summarize older messages (all except the last MAX_RECENT_MESSAGES)
        older = messages[:-MAX_RECENT_MESSAGES] if len(messages) > MAX_RECENT_MESSAGES else []
        if not older:
            return

        summary_input = "\n".join(f"{m['role']}: {m['content']}" for m in older)
        try:
            summary = self.llm.generate(
                prompt=(
                    f"Summarize this orchestrator conversation concisely, preserving key decisions, "
                    f"research goals, plan changes, and agent status updates:\n\n{summary_input}"
                ),
                system_prompt="You are a conversation summarizer. Be concise but preserve all important details.",
            )
            self.orchestrator_service.update_session(session_id, context_summary=summary)
        except Exception as e:
            logger.warning("summary_generation_failed", session_id=session_id, error=str(e))

    async def _execute_actions(self, session_id: str, response: OrchestratorResponse) -> dict:
        """Execute all actions from the orchestrator response."""
        result = {"agent_run_ids": []}

        for action in response.actions:
            if action.action_type == OrchestratorActionType.none:
                continue
            elif action.action_type == OrchestratorActionType.decompose_goal:
                await self._handle_decompose_goal(session_id, response)
            elif action.action_type == OrchestratorActionType.update_plan:
                await self._handle_update_plan(session_id, response)
            elif action.action_type == OrchestratorActionType.spawn_agent:
                run_id = await self._handle_spawn_agent(session_id, action)
                if run_id:
                    result["agent_run_ids"].append(run_id)
            elif action.action_type == OrchestratorActionType.stop_agent:
                await self._handle_stop_agent(action)
            elif action.action_type == OrchestratorActionType.pause_all:
                self.orchestrator_service.pause_all(session_id)
            elif action.action_type == OrchestratorActionType.resume_all:
                resume_result = self.orchestrator_service.resume_all(session_id)
                result["agent_run_ids"].extend(resume_result.get("new_agent_run_ids", []))
                # Launch resumed agents
                for rid in resume_result.get("new_agent_run_ids", []):
                    await self._launch_agent_task(rid)
            elif action.action_type == OrchestratorActionType.stop_all:
                self.orchestrator_service.stop_all(session_id)
            elif action.action_type == OrchestratorActionType.stop_agent_by_topic:
                await self._handle_stop_agent_by_topic(session_id, action)
            elif action.action_type == OrchestratorActionType.synthesize:
                await self._synthesize(session_id)

        return result

    async def _handle_decompose_goal(self, session_id: str, response: OrchestratorResponse) -> None:
        """Store the research plan from the LLM response, or parse from chat text as fallback."""
        plan_dict = None
        if response.research_plan and response.research_plan.sub_topics:
            plan_dict = response.research_plan.model_dump()
        else:
            # Fallback: extract sub-topics from chat message text via LLM
            plan_dict = await self._extract_plan_from_text(response.chat_message)

        if plan_dict:
            plan_dict["last_updated"] = datetime.now().isoformat()
            session = self.orchestrator_service.get_session(session_id)
            if session and not session.get("research_goal"):
                messages, _ = self.orchestrator_service.get_messages(session_id, limit=1)
                if messages:
                    self.orchestrator_service.update_session(
                        session_id, research_goal=messages[0]["content"][:500]
                    )
            self.orchestrator_service.update_session(session_id, research_plan=plan_dict)

    async def _extract_plan_from_text(self, chat_text: str) -> Optional[dict]:
        """Extract a research plan from the orchestrator's chat text when structured output is missing."""
        try:
            plan = self.llm.generate_structured(
                prompt=(
                    f"Extract the research sub-topics from this orchestrator message into a structured plan. "
                    f"Each sub-topic should have a short description.\n\n{chat_text}"
                ),
                response_model=ResearchPlan,
                system_prompt="Extract sub-topics into a ResearchPlan. Assign IDs like st_001, st_002, etc.",
            )
            if plan and plan.sub_topics:
                return plan.model_dump()
        except Exception as e:
            logger.warning("plan_extraction_fallback_failed", error=str(e))
        return None

    async def _handle_update_plan(self, session_id: str, response: OrchestratorResponse) -> None:
        """Update the research plan."""
        if response.research_plan:
            plan_dict = response.research_plan.model_dump()
            plan_dict["last_updated"] = datetime.now().isoformat()
            session = self.orchestrator_service.get_session(session_id)
            if session and session.get("research_plan"):
                plan_dict["version"] = session["research_plan"].get("version", 0) + 1
            self.orchestrator_service.update_session(session_id, research_plan=plan_dict)

    async def _handle_spawn_agent(self, session_id: str, action) -> Optional[str]:
        """Spawn an agent for a sub-topic."""
        session = self.orchestrator_service.get_session(session_id)
        if not session:
            return None

        # Check concurrent agent limit
        current_agents = self.orchestrator_service.get_session_agents(session_id)
        running_count = sum(1 for a in current_agents if a["status"] in ("running", "pending"))
        if running_count >= MAX_CONCURRENT_AGENTS:
            logger.warning("max_concurrent_agents_reached", session_id=session_id)
            return None

        # Find the sub-topic
        plan = session.get("research_plan") or {}
        sub_topics = plan.get("sub_topics", [])
        target_st = None
        for st in sub_topics:
            if st.get("id") == action.sub_topic_id:
                target_st = st
                break

        # Build directive from sub-topic or action parameters
        if target_st:
            directive = target_st.get("description", "Research task")
            step_budget = target_st.get("allocated_step_budget", 10)
            token_budget = target_st.get("allocated_token_budget", 50000) or 50000
        else:
            params = action.parameters or {}
            directive = params.get("directive", "Research task")
            step_budget = params.get("step_budget", 10)
            token_budget = params.get("token_budget", 50000)

        # Create agent run
        agent_id = f"orchestrator_{session_id}"
        run = self.agent_service.create_run(
            agent_id=agent_id, directive=directive,
            step_budget=step_budget, token_budget=token_budget,
        )
        run_id = run["id"]

        # Link to orchestrator session
        self.db.update_agent_run(run_id, orchestrator_session_id=session_id)

        # Update plan with agent_run_id
        if target_st:
            target_st["agent_run_id"] = run_id
            target_st["status"] = "active"
            plan["last_updated"] = datetime.now().isoformat()
            self.orchestrator_service.update_session(session_id, research_plan=plan)

        # Update session agent_run_ids
        agent_ids = session.get("agent_run_ids", []) + [run_id]
        self.orchestrator_service.update_session(session_id, agent_run_ids=agent_ids)

        # Launch agent as asyncio task
        await self._launch_agent_task(run_id)

        # Start monitoring if not already running
        if session_id not in self._monitoring_tasks:
            self.start_monitoring(session_id)

        logger.info("orchestrator_spawned_agent", session_id=session_id, run_id=run_id, directive=directive[:80])
        return run_id

    async def _launch_agent_task(self, run_id: str) -> None:
        """Launch an AgentLoop.run() as an asyncio background task."""
        agent_loop = AgentLoop(
            db=self.db,
            research_service=self.research_service,
            experiment_service=self.experiment_service,
            kg_service=self.kg_service,
            llm=self.llm,
            agent_service=self.agent_service,
        )
        asyncio.create_task(agent_loop.run(run_id))

    async def _handle_stop_agent(self, action) -> None:
        """Stop a specific agent by run ID."""
        if action.agent_run_id:
            try:
                self.agent_service.stop_run(action.agent_run_id)
            except ValueError as e:
                logger.warning("stop_agent_failed", run_id=action.agent_run_id, error=str(e))

    async def _handle_stop_agent_by_topic(self, session_id: str, action) -> None:
        """Stop agent matching a sub-topic ID."""
        session = self.orchestrator_service.get_session(session_id)
        if not session:
            return
        plan = session.get("research_plan") or {}
        for st in plan.get("sub_topics", []):
            if st.get("id") == action.sub_topic_id and st.get("agent_run_id"):
                try:
                    self.agent_service.stop_run(st["agent_run_id"])
                    st["status"] = "cancelled"
                except ValueError:
                    pass
        plan["last_updated"] = datetime.now().isoformat()
        self.orchestrator_service.update_session(session_id, research_plan=plan)

    async def _synthesize(self, session_id: str) -> Optional[str]:
        """Gather all research items from session agents and produce synthesis."""
        agents = self.orchestrator_service.get_session_agents(session_id)
        if not agents:
            return None

        # Gather all items from all agents
        all_items_text = []
        for agent in agents:
            items_created = agent.get("items_created", [])
            for item_id in items_created:
                try:
                    item = self.research_service.get_item(item_id)
                    if item:
                        all_items_text.append(
                            f"[Agent: {agent['id']} | Topic: {agent['directive'][:60]}]\n"
                            f"Title: {item.title}\nType: {item.item_type}\nContent: {item.content[:500]}\n"
                        )
                except Exception:
                    pass

        if not all_items_text:
            return None

        items_block = "\n---\n".join(all_items_text)
        synthesis_prompt = (
            f"Synthesize the following research findings from multiple agents. "
            f"Identify cross-cutting themes, contradictions, and gaps.\n\n{items_block}"
        )

        try:
            synthesis_text = self.llm.generate(
                prompt=synthesis_prompt,
                system_prompt="You are a research synthesizer. Produce a cross-cutting analysis referencing multiple sources.",
            )

            # Post as research item
            session = self.orchestrator_service.get_session(session_id)
            agent_id = f"orchestrator_{session_id}"
            self.db.ensure_agent(agent_id)
            result = self.research_service.create_item(
                agent_id=agent_id, item_type="result",
                title=f"Synthesis: {session.get('research_goal', 'Research findings')[:60]}",
                content=synthesis_text,
                tags=["synthesis", "cross-agent"],
            )
            synthesis_item = result["item"]

            # Report in chat
            self.orchestrator_service.add_message(
                session_id, "system",
                f"Synthesis complete. Posted as research item {synthesis_item.id}.",
                metadata={"synthesis_item_id": synthesis_item.id},
            )
            return synthesis_item.id
        except Exception as e:
            logger.error("synthesis_failed", session_id=session_id, error=str(e))
            return None

    # Agent status monitoring

    def _check_agent_statuses(self, session_id: str) -> list[dict]:
        """Check for agent status changes. Returns list of changes detected."""
        agents = self.orchestrator_service.get_session_agents(session_id)
        session = self.orchestrator_service.get_session(session_id)
        if not session:
            return []

        plan = session.get("research_plan") or {}
        changes = []

        # Update plan sub-topic statuses based on agent statuses
        for st in plan.get("sub_topics", []):
            if not st.get("agent_run_id"):
                continue
            for agent in agents:
                if agent["id"] == st["agent_run_id"]:
                    old_status = st.get("status")
                    if agent["status"] == "completed" and old_status != "completed":
                        st["status"] = "completed"
                        changes.append({"agent_id": agent["id"], "new_status": "completed", "directive": agent["directive"]})
                    elif agent["status"] == "failed" and old_status != "cancelled":
                        st["status"] = "cancelled"
                        changes.append({"agent_id": agent["id"], "new_status": "failed", "error": agent.get("error_message", "")})
                    break

        if changes:
            plan["last_updated"] = datetime.now().isoformat()
            self.orchestrator_service.update_session(session_id, research_plan=plan)

            # Update total resource usage
            total_tokens = sum(a.get("tokens_used", 0) for a in agents)
            total_steps = sum(a.get("steps_taken", 0) for a in agents)
            self.orchestrator_service.update_session(
                session_id, total_tokens_used=total_tokens, total_steps_used=total_steps,
            )

        return changes

    def start_monitoring(self, session_id: str) -> None:
        """Start background polling for agent status changes."""
        if session_id in self._monitoring_tasks:
            return

        async def _poll():
            while True:
                await asyncio.sleep(30)
                try:
                    session = self.orchestrator_service.get_session(session_id)
                    if not session or session["status"] != "active":
                        break

                    changes = self._check_agent_statuses(session_id)
                    if changes:
                        # Generate status update message via LLM
                        changes_text = "\n".join(
                            f"- Agent {c['agent_id']}: {c['new_status']}" +
                            (f" ({c.get('directive', '')[:60]})" if c.get('directive') else "") +
                            (f" Error: {c.get('error', '')}" if c.get('error') else "")
                            for c in changes
                        )
                        self.orchestrator_service.add_message(
                            session_id, "system",
                            f"Agent status update:\n{changes_text}",
                        )

                    # Check if all agents completed
                    agents = self.orchestrator_service.get_session_agents(session_id)
                    all_done = all(a["status"] in ("completed", "stopped", "failed") for a in agents) if agents else False
                    if all_done and agents:
                        self.orchestrator_service.add_message(
                            session_id, "system",
                            "All agents have completed. You can ask me to synthesize findings or start new agents.",
                        )
                        break
                except Exception as e:
                    logger.warning("monitoring_poll_error", session_id=session_id, error=str(e))

            self._monitoring_tasks.pop(session_id, None)

        self._monitoring_tasks[session_id] = asyncio.create_task(_poll())

    def stop_monitoring(self, session_id: str) -> None:
        """Cancel background monitoring for a session."""
        task = self._monitoring_tasks.pop(session_id, None)
        if task:
            task.cancel()

    # Budget enforcement

    def _check_budget(self, session_id: str) -> Optional[str]:
        """Check global budget consumption. Returns warning message if threshold hit."""
        session = self.orchestrator_service.get_session(session_id)
        if not session:
            return None

        global_token_budget = session.get("global_token_budget", 0)
        if global_token_budget <= 0:
            return None

        agents = self.orchestrator_service.get_session_agents(session_id)
        total_tokens = sum(a.get("tokens_used", 0) for a in agents)
        ratio = total_tokens / global_token_budget

        if ratio >= 0.95:
            # Force stop all
            self.orchestrator_service.stop_all(session_id)
            return f"Global budget 95% consumed ({total_tokens}/{global_token_budget} tokens). All agents stopped."
        elif ratio >= 0.80:
            return f"Global budget 80% consumed ({total_tokens}/{global_token_budget} tokens). Consider winding down agents."
        return None
