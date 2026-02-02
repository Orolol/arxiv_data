"""CLI commands for orchestrator management."""

import asyncio
from typing import Optional
import typer
from rich.console import Console
from rich.table import Table
from rich.markdown import Markdown

from src.storage.database import Database
from src.services.agent_service import AgentService
from src.services.orchestrator_service import OrchestratorService
from src.services.orchestrator_loop import OrchestratorLoop
from src.services.research_service import ResearchService
from src.services.experiment_service import ExperimentService
from src.services.kg_service import KGService
from src.services.llm_provider import get_llm_provider
from src.embedders.embedder import Embedder
from src.storage.vector_store import VectorStore

app = typer.Typer(help="Research orchestrator — manage sessions, chat, fleet control")
chat_app = typer.Typer(help="Chat with the orchestrator")
sessions_app = typer.Typer(help="Manage orchestrator sessions")
app.add_typer(chat_app, name="chat")
app.add_typer(sessions_app, name="sessions")
console = Console()


def _get_services():
    db = Database()
    agent_svc = AgentService(db)
    orch_svc = OrchestratorService(db, agent_svc)
    vs = VectorStore()
    embedder = Embedder()
    rs = ResearchService(db, vs)
    es = ExperimentService(db, rs)
    kg = KGService(db, vs, embedder)
    llm = get_llm_provider()
    loop = OrchestratorLoop(db, orch_svc, agent_svc, rs, es, kg, llm)
    return orch_svc, loop


@chat_app.command("send")
def chat_send(
    message: str = typer.Argument(..., help="Message to send"),
    session_id: Optional[str] = typer.Option(None, "--session-id", help="Session ID (uses active if omitted)"),
):
    """Send a chat message to the orchestrator."""
    orch_svc, loop = _get_services()
    if not session_id:
        session = orch_svc.get_or_create_active_session()
        session_id = session["id"]
    result = asyncio.get_event_loop().run_until_complete(loop.process_message(session_id, message))
    resp = result.get("orchestrator_response", {})
    console.print(f"\n[bold blue]Session:[/bold blue] {session_id}\n")
    console.print(Markdown(resp.get("content", "No response")))
    if resp.get("metadata", {}).get("actions"):
        console.print(f"\n[dim]Actions: {', '.join(resp['metadata']['actions'])}[/dim]")


@chat_app.command("history")
def chat_history(
    session_id: Optional[str] = typer.Option(None, "--session-id", help="Session ID"),
    limit: int = typer.Option(20, "--limit", help="Number of messages"),
):
    """View conversation history."""
    orch_svc, _ = _get_services()
    if not session_id:
        session = orch_svc.get_or_create_active_session()
        session_id = session["id"]
    messages, total = orch_svc.get_messages(session_id, limit=limit)
    console.print(f"\n[bold]Chat History[/bold] ({total} total, showing {len(messages)})\n")
    for m in messages:
        role_color = {"user": "green", "orchestrator": "blue", "system": "yellow"}.get(m["role"], "white")
        console.print(f"[{role_color}]{m['role']}[/{role_color}] [{m['timestamp']}]")
        console.print(Markdown(m["content"]))
        console.print()


@app.command("status")
def status(
    session_id: Optional[str] = typer.Argument(None, help="Session ID (uses active if omitted)"),
):
    """Show orchestrator session status and agents."""
    orch_svc, _ = _get_services()
    if not session_id:
        session = orch_svc.get_or_create_active_session()
        session_id = session["id"]
    else:
        session = orch_svc.get_session(session_id)
    if not session:
        console.print("[red]Session not found[/red]")
        raise typer.Exit(1)

    console.print(f"\n[bold]Session:[/bold] {session['id']}")
    console.print(f"[bold]Status:[/bold] {session['status']}")
    console.print(f"[bold]Goal:[/bold] {session.get('research_goal', 'Not set')}")
    console.print(f"[bold]Budget:[/bold] {session['total_tokens_used']}/{session['global_token_budget']} tokens, "
                  f"{session['total_steps_used']}/{session['global_step_budget']} steps")

    agents = orch_svc.get_session_agents(session_id)
    if agents:
        table = Table(title="Agents")
        table.add_column("ID")
        table.add_column("Status")
        table.add_column("Steps")
        table.add_column("Tokens")
        table.add_column("Directive")
        for a in agents:
            table.add_row(
                a["id"], a["status"],
                f"{a['steps_taken']}/{a['step_budget']}",
                f"{a['tokens_used']}/{a['token_budget']}",
                a["directive"][:60],
            )
        console.print(table)


@app.command("pause-all")
def pause_all(
    session_id: Optional[str] = typer.Argument(None, help="Session ID"),
):
    """Pause all running agents."""
    orch_svc, _ = _get_services()
    if not session_id:
        session = orch_svc.get_or_create_active_session()
        session_id = session["id"]
    result = orch_svc.pause_all(session_id)
    console.print(f"Paused {result['paused_count']} agents")


@app.command("resume-all")
def resume_all(
    session_id: Optional[str] = typer.Argument(None, help="Session ID"),
):
    """Resume all paused agents."""
    orch_svc, _ = _get_services()
    if not session_id:
        session = orch_svc.get_or_create_active_session()
        session_id = session["id"]
    result = orch_svc.resume_all(session_id)
    console.print(f"Resumed {result['resumed_count']} agents. New IDs: {result['new_agent_run_ids']}")


@app.command("stop-all")
def stop_all(
    session_id: Optional[str] = typer.Argument(None, help="Session ID"),
):
    """Stop all agents permanently."""
    orch_svc, _ = _get_services()
    if not session_id:
        session = orch_svc.get_or_create_active_session()
        session_id = session["id"]
    result = orch_svc.stop_all(session_id)
    console.print(f"Stopped {result['stopped_count']} agents. "
                  f"Tokens: {result['total_tokens_consumed']}, Steps: {result['total_steps_taken']}")


@sessions_app.command("list")
def sessions_list(
    status: Optional[str] = typer.Option(None, "--status", help="Filter by status"),
):
    """List orchestrator sessions."""
    orch_svc, _ = _get_services()
    sessions, total = orch_svc.list_sessions(status=status)
    table = Table(title=f"Orchestrator Sessions ({total} total)")
    table.add_column("ID")
    table.add_column("Status")
    table.add_column("Goal")
    table.add_column("Agents")
    table.add_column("Created")
    for s in sessions:
        table.add_row(
            s["id"], s["status"],
            (s.get("research_goal") or "")[:50],
            str(len(s.get("agent_run_ids", []))),
            s["created_at"],
        )
    console.print(table)


if __name__ == "__main__":
    app()
