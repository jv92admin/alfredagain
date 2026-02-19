"""
Alfred FPL - CLI Entry Point.

Usage:
    alfred-fpl chat              Start interactive chat
    alfred-fpl chat --mode quick Start in quick mode
    alfred-fpl health            Check system health
    alfred-fpl --help            Show help
"""

import asyncio

import typer
from rich.console import Console
from rich.panel import Panel
from rich.spinner import Spinner
from rich.live import Live

from alfred.core.modes import Mode, ModeContext

app = typer.Typer(
    name="alfred-fpl",
    help="Alfred FPL - Your Fantasy Premier League data companion.",
    add_completion=False,
)
console = Console()


def _ensure_fpl_domain():
    """Import alfred_fpl to trigger domain registration."""
    import alfred_fpl  # noqa: F401


@app.command()
def chat(
    log_prompts: bool = typer.Option(False, "--log-prompts", "-l", help="Log all LLM prompts to prompt_logs/"),
    log_session: bool = typer.Option(False, "--log", help="Enable session logging to session_logs/"),
    mode: str = typer.Option("plan", "--mode", "-m", help="Mode: quick, plan"),
) -> None:
    """Start an interactive chat session with Alfred FPL."""
    _ensure_fpl_domain()

    from alfred_fpl.config import fpl_settings
    from alfred.graph import run_alfred
    from alfred.memory.conversation import initialize_conversation
    from alfred.llm.prompt_logger import enable_prompt_logging
    from alfred.observability.session_logger import init_session_logger, close_session_logger
    from alfred.observability.langsmith import get_session_tracker

    if log_prompts:
        enable_prompt_logging(True)
        console.print("[dim]Prompt logging enabled. Check prompt_logs/ after the session.[/dim]")

    session_logger = None
    if log_session:
        session_logger = init_session_logger()
        console.print(f"[dim]Session logging enabled: {session_logger.log_path}[/dim]")

    try:
        selected_mode = Mode(mode.lower())
    except ValueError:
        console.print(f"[red]Invalid mode: {mode}. Using 'plan' mode.[/red]")
        selected_mode = Mode.PLAN

    mode_context = ModeContext(selected_mode=selected_mode)

    console.print(
        Panel.fit(
            f"[bold green]Alfred FPL[/bold green]\n"
            f"Your Fantasy Premier League data companion.\n\n"
            f"[dim]Mode: [bold]{selected_mode.value}[/bold] (--mode to change)[/dim]\n"
            "[dim]Type 'exit' or 'quit' to end the session.[/dim]\n"
            "[dim]Type 'context' to see current conversation state.[/dim]\n"
            "[dim]Type 'mode <quick|plan>' to switch modes.[/dim]",
            title="Welcome",
            border_style="green",
        )
    )

    user_id = fpl_settings.fpl_dev_user_id
    conversation = initialize_conversation()
    turn_count = 0

    while True:
        try:
            mode_badge = f"[dim][{selected_mode.value}][/dim] "
            user_input = console.input(f"\n{mode_badge}[bold blue]You:[/bold blue] ").strip()

            if user_input.lower() in ("exit", "quit", "q"):
                console.print("\n[dim]Goodbye![/dim]")
                break

            if not user_input:
                continue

            if user_input.lower() == "context":
                _show_conversation_context(conversation, turn_count)
                continue

            if user_input.lower().startswith("mode "):
                new_mode_str = user_input.split(" ", 1)[1].strip().lower()
                try:
                    selected_mode = Mode(new_mode_str)
                    mode_context = ModeContext(selected_mode=selected_mode)
                    console.print(f"[green]Mode switched to: {selected_mode.value}[/green]")
                except ValueError:
                    valid = ", ".join(m.value for m in Mode)
                    console.print(f"[red]Invalid mode: {new_mode_str}. Options: {valid}[/red]")
                continue

            conversation["mode_context"] = mode_context.to_dict()

            if session_logger:
                session_logger.turn_start(user_input, selected_mode.value)

            with Live(Spinner("dots", text="Thinking..."), console=console, transient=True):
                response, conversation = asyncio.run(run_alfred(
                    user_message=user_input,
                    user_id=user_id,
                    conversation=conversation,
                ))

            turn_count += 1

            if session_logger:
                active_entities = conversation.get("active_entities", {})
                entities_created = []
                for entity_type, entities in active_entities.items():
                    if isinstance(entities, list):
                        for e in entities:
                            if isinstance(e, dict):
                                entities_created.append({"type": entity_type, **e})
                    elif isinstance(entities, dict):
                        entities_created.append({"type": entity_type, **entities})

                session_logger.turn_end(
                    response,
                    entities_created=entities_created if entities_created else None,
                )

            console.print(f"\n[bold green]Alfred:[/bold green] {response}")

        except KeyboardInterrupt:
            console.print("\n\n[dim]Session interrupted. Goodbye![/dim]")
            break
        except Exception as e:
            console.print(f"\n[red]Error: {e}[/red]")
            import traceback
            console.print(f"[dim]{traceback.format_exc()}[/dim]")
            if session_logger:
                session_logger.log("error", error=str(e))

    if session_logger:
        log_path = close_session_logger()
        console.print(f"[dim]Session log saved: {log_path}[/dim]")

    tracker = get_session_tracker()
    if tracker.calls:
        summary = tracker.summary()
        console.print(f"\n[dim]Session Cost: ${summary['total_cost_usd']:.4f} ({summary['total_input_tokens']:,} in / {summary['total_output_tokens']:,} out tokens)[/dim]")


def _show_conversation_context(conversation: dict, turn_count: int) -> None:
    """Show current conversation context for debugging."""
    console.print("\n[bold yellow]Conversation Context[/bold yellow]")
    console.print(f"[dim]Turns: {turn_count}[/dim]")

    engagement = conversation.get("engagement_summary", "")
    if engagement:
        console.print(f"\n[bold]Session:[/bold] {engagement}")

    active = conversation.get("active_entities", {})
    if active:
        console.print("\n[bold]Active Entities:[/bold]")
        for entity_type, entity_data in active.items():
            if isinstance(entity_data, dict):
                label = entity_data.get("label", "?")
                console.print(f"  • {entity_type}: {label}")
            elif isinstance(entity_data, list):
                console.print(f"  • {entity_type}: {len(entity_data)} items")

    recent = conversation.get("recent_turns", [])
    if recent:
        console.print(f"\n[bold]Recent Turns ({len(recent)}):[/bold]")
        for turn in recent[-3:]:
            user = turn.get("user", "")[:50]
            asst = turn.get("assistant", "")[:50]
            console.print(f"  [blue]You:[/blue] {user}...")
            console.print(f"  [green]Alfred:[/green] {asst}...")

    history = conversation.get("history_summary", "")
    if history:
        console.print(f"\n[bold]History Summary:[/bold] {history[:200]}...")

    console.print("")


@app.command()
def health() -> None:
    """Check FPL system health and configuration."""
    _ensure_fpl_domain()

    from alfred_fpl.config import get_fpl_settings

    console.print("\n[bold]Alfred FPL Health Check[/bold]\n")

    try:
        settings = get_fpl_settings()
        console.print("[green]OK[/green] Configuration loaded")
        console.print(f"   Environment: {settings.alfred_env}")
        console.print(f"   Log level: {settings.log_level}")

        # OpenAI
        if settings.openai_api_key.startswith("sk-"):
            console.print("[green]OK[/green] OpenAI API key configured")
        else:
            console.print("[yellow]WARN[/yellow] OpenAI API key may be invalid")

        # Supabase FPL
        if settings.supabase_fpl_url.startswith("https://"):
            console.print("[green]OK[/green] Supabase FPL URL configured")
        else:
            console.print("[red]FAIL[/red] Supabase FPL URL missing or invalid")

        # LangSmith
        if settings.langchain_tracing_v2 and settings.langchain_api_key:
            console.print("[green]OK[/green] LangSmith tracing enabled")
        else:
            console.print("[dim]INFO[/dim] LangSmith tracing disabled")

        # Dev user
        if settings.fpl_dev_user_id:
            console.print(f"[green]OK[/green] Dev user ID: {settings.fpl_dev_user_id[:8]}...")
        else:
            console.print("[yellow]WARN[/yellow] No fpl_dev_user_id set (needed for CLI chat)")

        # DB connectivity
        console.print("\n[bold]Database Connectivity:[/bold]")
        from alfred_fpl.db.client import get_service_client

        client = get_service_client()
        console.print("[green]OK[/green] Connected to FPL Supabase")

        tables = [
            "players", "teams", "positions", "gameweeks",
            "fixtures", "squads", "player_gameweeks",
            "player_snapshots", "transfers", "watchlist",
            "manager_links", "leagues", "league_standings",
        ]

        for table in tables:
            try:
                result = client.table(table).select("*", count="exact").limit(0).execute()
                count = result.count if hasattr(result, "count") else "?"
                console.print(f"  [green]OK[/green] {table}: {count} rows")
            except Exception as e:
                console.print(f"  [red]FAIL[/red] {table}: {e}")

        console.print("\n[green]All checks passed![/green]")

    except Exception as e:
        console.print(f"\n[red]FAIL Configuration error: {e}[/red]")
        console.print("[dim]Make sure you have fpl/.env with required variables.[/dim]")
        raise typer.Exit(1)


@app.command()
def version() -> None:
    """Show version information."""
    from alfred import __version__

    console.print(f"Alfred FPL (core: {__version__})")


if __name__ == "__main__":
    app()
