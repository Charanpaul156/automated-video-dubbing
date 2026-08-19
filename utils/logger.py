import time
import sys
from rich.console import Console
from rich.panel import Panel

console = Console()

def _safe_str(text: str) -> str:
    """Sanitizes text for safe terminal output across Windows CP1252 / legacy consoles."""
    if not isinstance(text, str):
        text = str(text)
    try:
        encoding = getattr(sys.stdout, 'encoding', 'utf-8') or 'utf-8'
        return text.encode(encoding, errors='replace').decode(encoding)
    except Exception:
        return text.encode('ascii', errors='replace').decode('ascii')

class StageTimer:
    def __init__(self, stage_name: str):
        self.stage_name = stage_name
        self.start_time = 0
        self.elapsed = 0

    def __enter__(self):
        self.start_time = time.time()
        console.print(f"[bold cyan]>> Starting Stage:[/bold cyan] {_safe_str(self.stage_name)}")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.elapsed = time.time() - self.start_time
        if exc_type is None:
            console.print(f"[bold green]OK Completed Stage:[/bold green] {_safe_str(self.stage_name)} [dim]({self.elapsed:.2f}s)[/dim]\n")
        else:
            console.print(f"[bold red]FAIL Failed Stage:[/bold red] {_safe_str(self.stage_name)} [dim]({self.elapsed:.2f}s)[/dim]\n")

def print_header(title: str):
    console.print(Panel.fit(f"[bold yellow]{_safe_str(title)}[/bold yellow]", border_style="yellow"))

def print_success(message: str):
    console.print(f"[bold green]OK[/bold green] {_safe_str(message)}")

def print_info(message: str):
    console.print(f"[cyan]INFO[/cyan] {_safe_str(message)}")

def print_warning(message: str):
    console.print(f"[bold yellow]WARN Warning:[/bold yellow] {_safe_str(message)}")

def print_error(message: str):
    console.print(f"[bold red]ERR Error:[/bold red] {_safe_str(message)}")
