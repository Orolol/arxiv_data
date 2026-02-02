"""CLI commands for agent run management."""

import asyncio
from typing import Optional
import typer
from rich.console import Console
from rich.table import Table

from src.storage.database import Database
from src.services.agent_service import AgentService

app = typer.Typer(help="Manage autonomous research agents")
console = Console()


def _get_service() -> AgentService:
    db = Database()
    return AgentService(db)


@app.command()
def run(
    agent_id: str = typer.Option(..., "--agent-id", help="Agent identifier"),
    directive: str = typer.Option(..., "--directive", help="Research directive"),
    step_budget: int = typer.Option(20, "--step-budget", help="Maximum loop iterations"),
    token_budget: int = typer.Option(100000, "--token-budget", help="Maximum tokens"),
    model: Optional[str] = typer.Option(None, "--model", help="LLM model override"),
    wait: bool = typer.Option(False, "--wait", help="Block until run completes"),
):
    """Start an autonomous research agent run."""
    service = _get_service()

    config = {}
    if model:
        config["model"] = model

    agent_run = service.create_run(
        agent_id=agent_id, directive=directive,
        step_budget=step_budget, token_budget=token_budget,
        config=config if config else None
    )

    run_id = agent_run["id"]
    console.print(f"[green]Created agent run:[/green] {run_id}")
    console.print(f"  Agent: {agent_id}")
    console.print(f"  Directive: {directive}")
    console.print(f"  Budget: {step_budget} steps / {token_budget} tokens")

    if wait:
        # Start the loop and wait
        from src.services.agent_loop import AgentLoop
        from src.services.research_service import ResearchService
        from src.services.experiment_service import ExperimentService
        from src.services.kg_service import KGService
        from src.services.llm_provider import get_llm_provider
        from src.storage.vector_store import VectorStore
        from src.embedders.embedder import Embedder

        db = Database()
        vs = VectorStore()
        embedder = Embedder(db=db, vector_store=vs)
        rs = ResearchService(db, vs, embedder)
        es = ExperimentService(db, rs)
        ks = KGService(db, vs, embedder)
        llm_kwargs = {}
        if model:
            llm_kwargs["model"] = model
        llm = get_llm_provider(**llm_kwargs)
        agent_svc = AgentService(db)

        loop = AgentLoop(db, rs, es, ks, llm, agent_svc)

        console.print("[yellow]Running agent loop (--wait mode)...[/yellow]")
        asyncio.run(loop.run(run_id))

        result = agent_svc.get_run(run_id)
        if result:
            console.print(f"\n[green]Run completed:[/green] {result['status']}")
            console.print(f"  Steps: {result['steps_taken']}/{step_budget}")
            console.print(f"  Tokens: {result['tokens_used']}/{token_budget}")
            console.print(f"  Items created: {len(result.get('items_created', []))}")
            if result.get("summary"):
                console.print(f"  Summary: {result['summary'][:200]}")
    else:
        console.print(f"\nRun created in pending state. Use the API to start it or re-run with --wait.")


@app.command("list")
def list_runs(
    status: Optional[str] = typer.Option(None, "--status", help="Filter by status"),
    agent_id: Optional[str] = typer.Option(None, "--agent-id", help="Filter by agent"),
):
    """List agent runs."""
    service = _get_service()
    runs, total = service.list_runs(agent_id=agent_id, status=status)

    table = Table(title=f"Agent Runs ({total} total)")
    table.add_column("ID", style="cyan")
    table.add_column("Agent", style="green")
    table.add_column("Status")
    table.add_column("Steps")
    table.add_column("Tokens")
    table.add_column("Directive")
    table.add_column("Created")

    for r in runs:
        status_style = {
            "running": "yellow", "completed": "green",
            "failed": "red", "stopped": "dim", "pending": "blue"
        }.get(r["status"], "")

        table.add_row(
            r["id"], r["agent_id"],
            f"[{status_style}]{r['status']}[/{status_style}]",
            f"{r['steps_taken']}/{r['step_budget']}",
            f"{r['tokens_used']}/{r['token_budget']}",
            r["directive"][:50] + "..." if len(r["directive"]) > 50 else r["directive"],
            r["created_at"][:19] if r["created_at"] else ""
        )

    console.print(table)


@app.command()
def status(run_id: str = typer.Argument(..., help="Run ID")):
    """Show detailed run status."""
    service = _get_service()
    run = service.get_run(run_id)

    if not run:
        console.print(f"[red]Run not found:[/red] {run_id}")
        raise typer.Exit(1)

    console.print(f"\n[bold]Agent Run: {run['id']}[/bold]")
    console.print(f"  Agent: {run['agent_id']}")
    console.print(f"  Status: {run['status']}")
    console.print(f"  Directive: {run['directive']}")
    console.print(f"  Steps: {run['steps_taken']}/{run['step_budget']}")
    console.print(f"  Tokens: {run['tokens_used']}/{run['token_budget']}")
    console.print(f"  Items: {len(run.get('items_created', []))}")
    console.print(f"  Experiments: {len(run.get('experiments_created', []))}")
    if run.get("error_message"):
        console.print(f"  [red]Error:[/red] {run['error_message']}")
    if run.get("summary"):
        console.print(f"  Summary: {run['summary'][:300]}")

    # Show step log
    log = run.get("log", [])
    if log:
        console.print(f"\n[bold]Step Log ({len(log)} entries):[/bold]")
        for entry in log:
            console.print(
                f"  Step {entry['step_number']} [{entry['phase']}] "
                f"{entry['action_type']}: {entry.get('output_summary', '')[:100]}"
            )


@app.command()
def stop(run_id: str = typer.Argument(..., help="Run ID")):
    """Stop a running agent."""
    service = _get_service()
    try:
        result = service.stop_run(run_id)
        console.print(f"[green]Run stopped:[/green] {run_id}")
        if result:
            console.print(f"  Status: {result['status']}")
            console.print(f"  Steps completed: {result['steps_taken']}")
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
