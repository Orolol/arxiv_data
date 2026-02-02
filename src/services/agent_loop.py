"""Core autonomous agent loop — observe/think/act/evaluate."""

import asyncio
from datetime import datetime
from typing import Optional
import structlog

from src.storage.database import Database
from src.services.research_service import ResearchService
from src.services.experiment_service import ExperimentService
from src.services.kg_service import KGService
from src.services.llm_provider import LLMProvider
from src.services.agent_service import AgentService
from src.models.agent_models import (
    AgentRunStatus, AgentRunConfig, ObservationPlan, ThinkResult,
    ResearchInsight, ExperimentDesign, ProgressEvaluation, RunSummary,
    ActionDecision,
)

logger = structlog.get_logger(__name__)

SYSTEM_PROMPT = """You are an autonomous research agent exploring a knowledge base of ML/AI papers.
You work methodically: observe what's in the knowledge base, think about what you find,
act by posting research items and designing experiments, then evaluate your progress.
Ground all claims in specific papers. Be concise but thorough."""


class AgentLoop:
    """Core autonomous loop: observe → think → act → evaluate."""

    def __init__(self, db: Database, research_service: ResearchService,
                 experiment_service: ExperimentService, kg_service: KGService,
                 llm: LLMProvider, agent_service: AgentService):
        self.db = db
        self.research_service = research_service
        self.experiment_service = experiment_service
        self.kg_service = kg_service
        self.llm = llm
        self.agent_service = agent_service
        self._stop_requested = False

    async def run(self, run_id: str) -> None:
        """Execute the agent loop until budget exhausted or directive satisfied."""
        run = self.agent_service.get_run(run_id)
        if not run:
            raise ValueError(f"Agent run not found: {run_id}")

        agent_id = run["agent_id"]
        directive = run["directive"]
        step_budget = run["step_budget"]
        token_budget = run["token_budget"]
        config = AgentRunConfig.model_validate(run["config"] or {})

        # Transition to running
        self.agent_service.update_run_status(run_id, AgentRunStatus.running)

        # Track created items/experiments
        items_created: list[str] = []
        experiments_created: list[str] = []
        step = 0
        total_tokens = 0
        context_history: list[str] = []
        consecutive_empty_observations = 0
        MAX_EMPTY_OBSERVATIONS = 3  # Force pivot after N empty observation rounds

        # Post directive as root research item
        try:
            directive_result = self.research_service.create_item(
                agent_id=agent_id, item_type="directive",
                title=f"Research directive: {directive[:80]}",
                content=directive
            )
            directive_item = directive_result["item"]
            directive_item_id = directive_item.id
            items_created.append(directive_item_id)
            self.agent_service.record_items_created(run_id, items_created)
        except Exception as e:
            logger.error("directive_post_failed", run_id=run_id, error=str(e))
            self.agent_service.update_run_status(
                run_id, AgentRunStatus.failed, error_message=f"Failed to post directive: {e}"
            )
            return

        try:
            while step < step_budget and total_tokens < token_budget:
                # Check stop flag
                if self._stop_requested:
                    logger.info("agent_stop_requested", run_id=run_id, step=step)
                    break

                # Re-check run status (may have been stopped via API)
                current_run = self.db.get_agent_run(run_id)
                if current_run and current_run["status"] == "stopped":
                    logger.info("agent_stopped_externally", run_id=run_id, step=step)
                    break

                step += 1
                step_tokens = 0

                # === OBSERVE ===
                obs_plan, obs_tokens = await self._observe(
                    directive, config, context_history, step
                )
                step_tokens += obs_tokens

                observations = await self._execute_observations(obs_plan, config)

                # T020: Infinite-loop / empty-KB detection
                meaningful_obs = [o for o in observations if o.get("type") != "error"]
                if not meaningful_obs:
                    consecutive_empty_observations += 1
                    if consecutive_empty_observations >= MAX_EMPTY_OBSERVATIONS:
                        context_history.append(
                            f"Step {step}: No observations found for {consecutive_empty_observations} "
                            f"consecutive rounds. KB may lack relevant papers for this directive. "
                            f"Consider broadening the search or ingesting new papers."
                        )
                        logger.warning("empty_kb_detected", run_id=run_id, step=step,
                                       consecutive_empty=consecutive_empty_observations)
                        break
                else:
                    consecutive_empty_observations = 0

                self.agent_service.log_step(
                    run_id, step, "observe", "plan_and_execute",
                    input_summary=f"Directive: {directive[:100]}",
                    output_summary=f"Planned {len(obs_plan.search_queries)} searches, "
                                   f"{len(obs_plan.kg_topics_to_explore)} KG explorations. "
                                   f"Got {len(observations)} observation results.",
                    tokens_used=obs_tokens
                )

                # === THINK ===
                think_result, think_tokens = await self._think(
                    directive, observations, context_history, step
                )
                step_tokens += think_tokens

                self.agent_service.log_step(
                    run_id, step, "think", "analyze",
                    input_summary=f"Observations: {len(observations)} items",
                    output_summary=f"Generated {len(think_result.insights)} insights. "
                                   f"Propose experiment: {think_result.should_propose_experiment}",
                    tokens_used=think_tokens
                )

                # === ACT ===
                act_entity_ids = []

                # Post insights
                for insight in think_result.insights:
                    try:
                        item_id = await self._post_insight(
                            agent_id, directive_item_id, insight, config
                        )
                        if item_id:
                            items_created.append(item_id)
                            act_entity_ids.append(item_id)
                    except Exception as e:
                        logger.warning("insight_post_failed", run_id=run_id, error=str(e))

                # Design and create experiment if warranted
                if think_result.should_propose_experiment:
                    try:
                        exp_ids = await self._design_and_create_experiment(
                            agent_id, directive, directive_item_id,
                            observations, think_result, config
                        )
                        items_created.extend(exp_ids.get("item_ids", []))
                        experiments_created.extend(exp_ids.get("experiment_ids", []))
                        act_entity_ids.extend(exp_ids.get("experiment_ids", []))
                    except Exception as e:
                        logger.warning("experiment_creation_failed", run_id=run_id, error=str(e))

                self.agent_service.record_items_created(run_id, items_created)
                self.agent_service.record_experiments_created(run_id, experiments_created)

                self.agent_service.log_step(
                    run_id, step, "act", "post_items",
                    output_summary=f"Posted {len(act_entity_ids)} entities",
                    entity_ids=act_entity_ids
                )

                # === EVALUATE ===
                evaluation, eval_tokens = await self._evaluate(
                    directive, context_history, items_created, experiments_created, step, step_budget
                )
                step_tokens += eval_tokens

                self.agent_service.log_step(
                    run_id, step, "evaluate", "progress_check",
                    output_summary=f"Decision: {evaluation.decision.value}. {evaluation.reasoning[:200]}",
                    tokens_used=eval_tokens
                )

                # Update context history
                context_history.append(
                    f"Step {step}: {evaluation.progress_summary[:200]}"
                )

                total_tokens += step_tokens

                # Check evaluation decision
                if evaluation.decision == ActionDecision.stop:
                    logger.info("agent_decided_stop", run_id=run_id, step=step,
                                reason=evaluation.reasoning[:200])
                    break

                # Brief yield to event loop
                await asyncio.sleep(0.1)

        except Exception as e:
            logger.error("agent_loop_error", run_id=run_id, step=step, error=str(e))
            self.agent_service.update_run_status(
                run_id, AgentRunStatus.failed,
                error_message=f"Loop error at step {step}: {e}"
            )
            return

        # === SUMMARY ===
        try:
            summary = await self._generate_summary(
                directive, context_history, items_created, experiments_created
            )

            # Post summary as research item
            summary_result = self.research_service.create_item(
                agent_id=agent_id, item_type="result",
                title=summary.title,
                content=(
                    f"## What was explored\n{summary.what_was_explored}\n\n"
                    f"## Key findings\n" + "\n".join(f"- {f}" for f in summary.key_findings) + "\n\n"
                    f"## Items created\n{summary.items_created_summary}\n\n"
                    f"## Remaining questions\n" + "\n".join(f"- {q}" for q in summary.remaining_questions) + "\n\n"
                    f"## Overall assessment\n{summary.overall_assessment}"
                ),
                parent_id=directive_item_id,
                tags=["agent-summary", "auto-generated"]
            )
            items_created.append(summary_result["item"].id)
            self.agent_service.record_items_created(run_id, items_created)

            # Complete the run
            current_run = self.db.get_agent_run(run_id)
            if current_run and current_run["status"] == "running":
                self.agent_service.update_run_status(
                    run_id, AgentRunStatus.completed,
                    summary=summary.overall_assessment
                )
            elif current_run and current_run["status"] == "stopped":
                self.db.update_agent_run(run_id, summary=summary.overall_assessment)

        except Exception as e:
            logger.error("summary_generation_failed", run_id=run_id, error=str(e))
            current_run = self.db.get_agent_run(run_id)
            if current_run and current_run["status"] == "running":
                self.agent_service.update_run_status(
                    run_id, AgentRunStatus.completed,
                    summary=f"Run completed ({step} steps) but summary generation failed: {e}"
                )

    # ---- OBSERVE phase ----

    async def _observe(self, directive: str, config: AgentRunConfig,
                       history: list[str], step: int) -> tuple[ObservationPlan, int]:
        """LLM generates an ObservationPlan."""
        history_text = "\n".join(history[-5:]) if history else "No previous steps."
        focus_text = ", ".join(config.focus_areas) if config.focus_areas else "none specified"

        prompt = (
            f"You are researching: {directive}\n\n"
            f"Focus areas: {focus_text}\n"
            f"Step {step} of your research. Previous context:\n{history_text}\n\n"
            f"Plan your next observations. What should you search for in the knowledge base? "
            f"What topics should you explore in the knowledge graph? "
            f"Generate up to {config.exploration_breadth} search queries."
        )

        result = self.llm.generate_structured(prompt, ObservationPlan, system_prompt=SYSTEM_PROMPT)
        # Estimate tokens (approximate)
        tokens = len(prompt.split()) * 2 + 500
        return result, tokens

    async def _execute_observations(self, plan: ObservationPlan,
                                     config: AgentRunConfig) -> list[dict]:
        """Execute the observation plan — run searches, read threads, explore KG."""
        observations = []

        # Execute search queries
        for sq in plan.search_queries[:config.exploration_breadth]:
            try:
                if sq.search_type == "semantic":
                    results = self.research_service.search(sq.query, limit=5)
                    for r in results:
                        observations.append({
                            "type": "research_item",
                            "query": sq.query,
                            "title": r["item"].title,
                            "content": r["item"].content[:500],
                            "item_type": r["item"].item_type,
                            "item_id": r["item"].id,
                            "score": r["score"]
                        })
                elif sq.search_type == "fulltext":
                    papers = self.db.search_fulltext(sq.query, limit=5)
                    for p in papers:
                        observations.append({
                            "type": "paper",
                            "query": sq.query,
                            "title": p.title,
                            "content": p.abstract[:500] if p.abstract else "",
                            "paper_id": p.id,
                            "categories": p.categories
                        })
                elif sq.search_type == "kg":
                    nodes = self.kg_service.search_nodes(sq.query, limit=5)
                    for n in nodes:
                        observations.append({
                            "type": "kg_node",
                            "query": sq.query,
                            "name": n.get("name", ""),
                            "description": n.get("description", "")[:300],
                            "node_type": n.get("node_type", "")
                        })
            except Exception as e:
                logger.warning("observation_search_failed", query=sq.query, error=str(e))
                observations.append({
                    "type": "error",
                    "query": sq.query,
                    "error": str(e)
                })

        # Read threads
        for thread_id in plan.thread_ids_to_read[:3]:
            try:
                thread = self.research_service.get_thread(thread_id)
                for item in thread[:5]:
                    observations.append({
                        "type": "thread_item",
                        "thread_id": thread_id,
                        "title": item.title,
                        "content": item.content[:300],
                        "item_type": item.item_type,
                        "author": item.author_agent_id
                    })
            except Exception as e:
                logger.warning("thread_read_failed", thread_id=thread_id, error=str(e))

        # Explore KG topics
        for topic in plan.kg_topics_to_explore[:config.exploration_breadth]:
            try:
                nodes = self.kg_service.search_nodes(topic, limit=3)
                for n in nodes:
                    observations.append({
                        "type": "kg_exploration",
                        "topic": topic,
                        "name": n.get("name", ""),
                        "description": n.get("description", "")[:300],
                        "node_type": n.get("node_type", "")
                    })
            except Exception as e:
                logger.warning("kg_explore_failed", topic=topic, error=str(e))

        return observations

    # ---- THINK phase ----

    async def _think(self, directive: str, observations: list[dict],
                     history: list[str], step: int) -> tuple[ThinkResult, int]:
        """LLM analyzes observations and generates insights."""
        obs_text = "\n".join(
            f"- [{o.get('type', '?')}] {o.get('title', o.get('name', ''))} — {o.get('content', o.get('description', ''))[:200]}"
            for o in observations[:20]
        )
        if not obs_text:
            obs_text = "No observations were found."

        history_text = "\n".join(history[-3:]) if history else "First step."

        prompt = (
            f"You are researching: {directive}\n\n"
            f"Step {step}. Previous context:\n{history_text}\n\n"
            f"Your observations:\n{obs_text}\n\n"
            f"Analyze these observations. Generate research insights (ideas, critiques, proposals) "
            f"that are grounded in the observations. Each insight MUST reference specific papers by their arXiv IDs. "
            f"If the observations are thin or no relevant papers were found, note the knowledge gap. "
            f"Only set should_propose_experiment=true if you have a concrete, testable hypothesis."
        )

        result = self.llm.generate_structured(prompt, ThinkResult, system_prompt=SYSTEM_PROMPT)
        tokens = len(prompt.split()) * 2 + 800
        return result, tokens

    # ---- ACT phase ----

    async def _post_insight(self, agent_id: str, directive_item_id: str,
                            insight: ResearchInsight, config: AgentRunConfig) -> Optional[str]:
        """Post a research insight, checking for similarity first."""
        result = self.research_service.create_item(
            agent_id=agent_id,
            item_type=insight.item_type,
            title=insight.title,
            content=insight.content,
            parent_id=directive_item_id,
            tags=insight.tags,
            referenced_papers=insight.referenced_papers
        )

        item = result["item"]
        similar = result["similar_items"]

        # Check similarity threshold — log if high similarity found
        if similar:
            for s in similar:
                if s.get("score", 0) > config.similarity_threshold:
                    logger.info("high_similarity_detected",
                                item_id=item.id, similar_id=s.get("id"),
                                score=s.get("score"))

        return item.id

    async def _design_and_create_experiment(
        self, agent_id: str, directive: str, directive_item_id: str,
        observations: list[dict], think_result: ThinkResult,
        config: AgentRunConfig
    ) -> dict:
        """LLM designs an experiment, then create it via ExperimentService."""
        obs_summary = "\n".join(
            f"- {o.get('title', o.get('name', ''))} ({o.get('type', '?')})"
            for o in observations[:10]
        )
        insights_summary = "\n".join(
            f"- {i.title}: {i.content[:150]}" for i in think_result.insights[:5]
        )

        prompt = (
            f"Research directive: {directive}\n\n"
            f"Based on these observations:\n{obs_summary}\n\n"
            f"And these insights:\n{insights_summary}\n\n"
            f"Design an experiment to test a specific hypothesis. "
            f"The experiment should be feasible with the data available in the knowledge base "
            f"(comparisons, analyses, metric aggregations across papers)."
        )

        design = self.llm.generate_structured(prompt, ExperimentDesign, system_prompt=SYSTEM_PROMPT)

        # First, create a proposal research item
        proposal_result = self.research_service.create_item(
            agent_id=agent_id, item_type="proposal",
            title=design.proposal_title,
            content=design.proposal_content,
            parent_id=directive_item_id,
            tags=["experiment-proposal"],
            referenced_papers=design.referenced_papers
        )
        proposal_item = proposal_result["item"]

        # Then create the experiment linked to the proposal
        experiment = self.experiment_service.create_experiment(
            agent_id=agent_id,
            proposal_item_id=proposal_item.id,
            hypothesis=design.hypothesis,
            methodology=design.methodology,
            config=design.config
        )

        return {
            "item_ids": [proposal_item.id],
            "experiment_ids": [experiment.id]
        }

    # ---- EVALUATE phase ----

    async def _evaluate(self, directive: str, history: list[str],
                        items_created: list[str], experiments_created: list[str],
                        step: int, step_budget: int) -> tuple[ProgressEvaluation, int]:
        """LLM evaluates progress and decides next action."""
        history_text = "\n".join(history[-5:]) if history else "First step."
        budget_info = f"Step {step}/{step_budget}"

        prompt = (
            f"Research directive: {directive}\n\n"
            f"Progress so far:\n{history_text}\n\n"
            f"Items created: {len(items_created)}, Experiments: {len(experiments_created)}\n"
            f"Budget: {budget_info}\n\n"
            f"Evaluate your progress. Have you sufficiently explored the directive? "
            f"Are there important gaps remaining? Should you continue, pivot to a new angle, or stop?\n"
            f"If you're near the budget limit ({step_budget - step} steps remaining), "
            f"consider stopping to write a summary."
        )

        result = self.llm.generate_structured(prompt, ProgressEvaluation, system_prompt=SYSTEM_PROMPT)
        tokens = len(prompt.split()) * 2 + 500
        return result, tokens

    # ---- SUMMARY ----

    async def _generate_summary(self, directive: str, history: list[str],
                                items_created: list[str],
                                experiments_created: list[str]) -> RunSummary:
        """Generate a final run summary."""
        history_text = "\n".join(history) if history else "No steps completed."

        prompt = (
            f"Research directive: {directive}\n\n"
            f"Complete history:\n{history_text}\n\n"
            f"Total items created: {len(items_created)}\n"
            f"Total experiments: {len(experiments_created)}\n\n"
            f"Write a comprehensive summary of this research run."
        )

        return self.llm.generate_structured(prompt, RunSummary, system_prompt=SYSTEM_PROMPT)

    def request_stop(self):
        """Request the loop to stop gracefully."""
        self._stop_requested = True
