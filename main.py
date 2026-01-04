"""
Enhanced Python Task Management Application
============================================
This app demonstrates modern Python features including:
- Pydantic for data validation and settings management
- Typer for creating beautiful CLI interfaces
- Rich for terminal formatting and colors
- Dataclasses combined with Pydantic
- Advanced type hints with validation
- Professional CLI with help documentation
"""

import json
import logging
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Annotated, List, Optional

# Third-party imports
import typer
from pydantic import BaseModel, ConfigDict, Field, field_validator
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

# ============================================================================
# CONFIGURATION AND SETUP
# ============================================================================

# Configure logging with detailed format
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("task_manager.log"), logging.StreamHandler()],
)

logger = logging.getLogger(__name__)

# Rich console for beautiful terminal output
console = Console()

# Create Typer app instance - this is the main CLI application
# help parameter sets the app description shown with --help
app = typer.Typer(
    name="TaskManager",
    help="🚀 A modern task management CLI with validation and beautiful output",
    add_completion=False,  # Disable shell completion for simplicity
)

# ============================================================================
# ENUMS - Type-safe constants
# ============================================================================


class Priority(str, Enum):
    """
    Enum for task priorities.

    Inheriting from str makes it JSON serializable automatically
    and allows string comparisons while maintaining type safety.
    """

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class TaskStatus(str, Enum):
    """Enum for task status states"""

    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ARCHIVED = "archived"


# ============================================================================
# PYDANTIC MODELS - Data validation and serialization
# ============================================================================


class Task(BaseModel):
    """
    Pydantic model for Task with automatic validation.

    Pydantic provides:
    - Automatic validation of types and constraints
    - Data parsing from various formats (dict, JSON, etc.)
    - Serialization to dict/JSON
    - Better error messages than plain dataclasses
    - Runtime type checking

    BaseModel is the base class for all Pydantic models.
    """

    # Field() allows adding contraints and metadata to fields
    # gt=0 means "greater than 0" - ensures positive length
    title: str = Field(
        ...,  # ... means required field (no default)
        min_length=1,
        max_length=100,
        description="Task title (1-100 characters)",
    )

    description: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Task description (1-500 characters)",
    )

    priority: Priority = Field(
        default=Priority.MEDIUM, description="Task priority level"
    )

    status: TaskStatus = Field(
        default=TaskStatus.TODO, description="Current task status"
    )

    # List with default_factory to avoid mutable default issues
    tags: List[str] = Field(
        default_factory=list,
        description="List of task tags",
        max_length=10,  # Maxmum 10 tags
    )

    # Optional fields that can be None
    created_at: datetime = Field(
        default_factory=datetime.now, description="Task creation timestamp"
    )

    completed_at: Optional[datetime] = Field(
        default=None, description="Task completion timestamp"
    )

    id: str = Field(
        default_factory=lambda: str(datetime.now().timestamp()),
        description="Unique task identifier",
    )

    # Pydantic v2 configuration
    # ConfigDict replaces the old Config class
    model_config = ConfigDict(
        # Allow arbitrary tyés (like datetime)
        json_schema_extra={
            "example": {
                "title": "Complete project documentation",
                "description": "Write comprehensive docs for the API",
                "priority": "high",
                "tags": ["documentation", "api"],
            }
        }
    )

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, v: List[str]) -> List[str]:
        """
        Custom validator for tags field.

        Pydantic validators allow custom validation logic:
        - Run after basic type validation
        - Can transform values
        - Raise ValueError for validatio errors

        @classmethod decorator makes it a class method
        cls: the class itself
        v: the value being validated

        Returns: The validated (possibly transformed) value
        """
        # Remove empty tags and duplicates
        cleaned = [tag.strip().lower() for tag in v if tag.strip()]
        unique_tags = list(
            dict.fromkeys(cleaned)
        )  # Preserver order while removing dupes

        # Validate each tag format
        for tag in unique_tags:
            if not tag.replace("-", "").replace("-", "").isalnum():
                raise ValueError(
                    f"Tag '{tag}' contains invalid characters. "
                    "Use only letters, numbers, hyphens, and undercores."
                )

        return unique_tags

    @field_validator("completed_at")
    @classmethod
    def validate_completed_at(cls, v: Optional[datetime], info) -> Optional[datetime]:
        """
        Validate that completion date is not in the future.

        info.data contains other values for cross-field validation
        """
        if v and v > datetime.now():
            raise ValueError("Completion date cannot be in the future")
        return v

    def mark_complete(self) -> None:
        """Mark task as completed with validation"""
        logger.info(f"Marking task '{self.title}' as complete")
        self.status = TaskStatus.COMPLETED
        self.completed_at = datetime.now()

    def mark_in_progress(self) -> None:
        """Mark task as in progress"""
        logger.info(f"Marking task '{self.title}' as in progress")
        self.status = TaskStatus.IN_PROGRESS

    def to_dict(self) -> dict:
        """
        Convert to dictionary using Pydantic's model_dump.

        model_dump() is Pydantic v2's replacement for dict()
        mode='json' ensures datetime objects are serialized properly
        """
        return self.model_dump(mode="json")

    @classmethod
    def from_dict(cls, data: dict) -> "Task":
        """
        Create Task from dictionary with Pydantic validation.

        Pydantic automatically:
        - Validates all fields
        - Converts types (e.g., string to datetime)
        - Raises ValidationError with datails if invalid
        """
        return cls(**data)


class AppSettings(BaseModel):
    """
    Application settings using Pydantic.

    Pydantic is excellent for settings management:
    - Type validation
    - Default values
    - Environment variable loading (with pydantic-settings)
    - Documentation through Field description
    """

    storage_path: Path = Field(
        default=Path("tasks.json"), description="Path to tasks storage file"
    )

    log_level: str = Field(
        default="INFO", description="Logging level (DEBUG, INFO, WARNING, ERROR)"
    )

    max_tasks: int = Field(
        default=1000,
        gt=0,  # Greater than 0
        description="Maximum number of tasks allowed",
    )

    model_config = ConfigDict(
        arbitrary_types_allowed=True  # Allow Path type
    )


# ============================================================================
# STORAGE MANAGER - Handles data persistence
# ============================================================================


class TaskStorage:
    """
    Manager reading and writing tasks with Pydantic validation.
    """

    def __init__(self, settings: AppSettings) -> None:
        """
        Initialize storage with settings.

        Args:
          settings: Pydantic AppSettings model with validated configuration
        """
        self.settings = settings
        self.storage_path = settings.storage_path
        logger.info(f"Initialized TaskStorage with path: {self.storage_path}")

    def save_tasks(self, tasks: List[Task]) -> None:
        """
        Save tasks to JSON with Pydantic serialization.

        Args:
          tasks: List of validated Task models
        """
        try:
            # Use Pydantic's model_dump for proper serialization
            # This handles datetime, enums, etc. automatically
            tasks_data = [task.to_dict() for task in tasks]

            with self.storage_path.open("w") as f:
                json.dump(tasks_data, f, indent=2)

            logger.info(f"Successfully saved {len(tasks)} tasks")

        except Exception as e:
            logger.error(f"Failed to save tasks: {e}")
            raise typer.Exit(code=1)

    def load_tasks(self) -> List[Task]:
        """
        Load and validate tasks from JSON.

        Pydantic validates each task as it's loaded,
        ensuring data integrity.

        Returns:
          List[Task]: List of validated Task models
        """
        if not self.storage_path.exists():
            logger.info("No storage file found, returning empty task list")
            return []

        try:
            with self.storage_path.open("r") as f:
                tasks_data = json.load(f)

            # Pydantic validates each task during creation
            tasks = [Task.from_dict(data) for data in tasks_data]

            logger.info(f"Successfully loaded {len(tasks)} tasks")
            return tasks

        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in storage file: {e}")
            console.print("[red]Error: Storage file contains invalid JSON[/red]")
            return []
        except Exception as e:
            logger.error(f"Failed to load tasks: {e}")
            console.print(f"[red]Error loading taks: {e}[/red]")
            return []


# ============================================================================
# TASK MANAGER - Main application logic
# ============================================================================


class TaskManager:
    """
    Main application class with Pydantic-validated tasks.
    """

    def __init__(self, settings: Optional[AppSettings] = None) -> None:
        """
        Initiazile task manager with settings.

        Args:
          settings: Optional validated settings (creates default if not provided)
        """
        self.settings = settings or AppSettings()
        self.storage = TaskStorage(self.settings)
        self.tasks: List[Task] = self.storage.load_tasks()

        logger.info(f"TaskManager initialized with {len(self.tasks)} tasks")

    def add_task(
        self,
        title: str,
        description: str,
        priority: Priority = Priority.MEDIUM,
        tags: Optional[List[str]] = None,
    ) -> Task:
        """
        Create and add a validated task.

        Pydantic automatically validates all fields when creating Task.
        If validation fails, it raises ValidationError with clear messages

        Args:
          title: Task title (1-100 chars)
          description: Task description (1-500 chars)
          priority: task priority
          tags: Optional list of tags

        Returns:
          Task: The validates, newly created task

        Raises:
          ValidationError: If any field fails validation
        """

        # Check max tasks limit
        if len(self.tasks) >= self.settings.max_tasks:
            raise ValueError(f"Maximum task limit ({self.settings.max_tasks}) reached")

        # Pydantic validates during creation
        task = Task(
            title=title, description=description, priority=priority, tags=tags or []
        )

        self.tasks.append(task)
        self.storage.save_tasks(self.tasks)

        logger.info(f"Added new task: {task.title} (ID: {task.id})")
        return task

    def get_task_by_id(self, task_id: str) -> Optional[Task]:
        """Find a task by ID"""
        return next((task for task in self.tasks if task.id == task_id), None)

    def get_tasks_by_status(self, status: TaskStatus) -> List[Task]:
        """Filter tasks by status"""
        return [task for task in self.tasks if task.status == status]

    def get_tasks_by_priority(self, priority: Priority) -> List[Task]:
        """Filter tasks by priority"""
        return [task for task in self.tasks if task.priority == priority]

    def search_tasks(self, query: str) -> List[Task]:
        """
        Search tasks by title or description.

        Args:
          query: Search query string

        Returns:
          List[Task]: Tasks matching the query
        """

        query_lower = query.lower()
        return [
            task
            for task in self.tasks
            if query_lower in task.title.lower()
            or query_lower in task.description.lower()
            or any(query_lower in tag for tag in task.tags)
        ]

    def update_task(
        self,
        task_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        priority: Optional[Priority] = None,
        status: Optional[TaskStatus] = None,
    ) -> Optional[Task]:
        """
        Update task fields with validation.

        Args:
            task_id: ID of task to update
            title: New title (optional)
            description: New description (optional)
            priority: New priority (optional)
            status: New status (optional)

        Returns:
            Optional[Task]: Updated task if found, None otherwise
        """

        task = self.get_task_by_id(task_id=task_id)

        if not task:
            return None

        # Update fields if provided
        update_data = task.model_dump()

        if title is not None:
            update_data["title"] = title
        if description is not None:
            update_data["description"] = description
        if priority is not None:
            update_data["priority"] = priority
        if status is not None:
            update_data["status"] = status

        # Create new validated task with updated data
        update_task = Task(**update_data)

        # Replace in list
        index = self.tasks.index(task)
        self.tasks[index] = update_task
        self.storage.save_tasks(self.tasks)

        logger.info(f"Updated task: {update_task.title}")
        return update_task

    def delete_task(self, task_id: str) -> bool:
        """Delete a task by ID"""
        task = self.get_task_by_id(task_id)

        if task:
            self.tasks.remove(task)
            self.storage.save_tasks(self.tasks)
            logger.info(f"Deleted task: {task.title}")
            return True
        return False

    def get_statistics(self) -> dict:
        """Calculate task statistics"""
        return {
            "total": len(self.tasks),
            "todo": len(self.get_tasks_by_status(TaskStatus.TODO)),
            "in_progress": len(self.get_tasks_by_status(TaskStatus.IN_PROGRESS)),
            "completed": len(self.get_tasks_by_status(TaskStatus.COMPLETED)),
            "by_priority": {
                priority.value: len(self.get_tasks_by_priority(priority))
                for priority in Priority
            },
        }


# ============================================================================
# CLI COMMANDS - Typer command definitions
# ============================================================================

# Global task manager instance
# This is initialized when commands are run
task_manager = TaskManager()


@app.command("add")
def add_task(
    title: Annotated[str, typer.Argument(help="Task title")],
    description: Annotated[str, typer.Argument(help="Task description")],
    priority: Annotated[Priority, typer.Option(help="Task priority")] = Priority.MEDIUM,
    tags: Annotated[
        Optional[List[str]], typer.Option(help="Task tags (can specify multiple)")
    ] = None,
) -> None:
    """
    Add a new task to the task manager.

    Typer features demonstrated:
    - Annotated type hints for parameter documentation
    - Automatic type conversion (string to Enum)
    - Help text generation
    - Validation of arguments

    Example:
      task-manager add "Write documentation" "Create user guide" --priority high --tags docs --tags urgent
    """
    try:
        task = task_manager.add_task(
            title=title, description=description, priority=priority, tags=tags
        )

        # Rich formatting for beautiful output
        console.print(
            Panel.fit(
                f"[green]✓[/green] Task created successfully!\n\n"
                f"[bold]Title:[/bold] {task.title}\n"
                f"[bold]Priority[/bold] {task.priority.value}\n"
                f"[bold]ID:[/bold] {task.id}",
                title="[green]Success[/green]",
                border_style="green",
            )
        )

    except ValueError as e:
        # Pydantic validation errors
        console.print(f"[red]Validation Error:[/red] {e}")
        raise typer.Exit(code=1)
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)


@app.command("list")
def list_tasks(
    status: Annotated[
        Optional[TaskStatus], typer.Option(help="Filter by status")
    ] = None,
    priority: Annotated[
        Optional[Priority], typer.Option(help="Filter by priority")
    ] = None,
) -> None:
    """
    List all tasks with optional filtering

    Example:
      task-manager list
      task-manager list --status todo
      task-manager list --priority high
    """

    # Get tasks with filters
    tasks = task_manager.tasks

    if status:
        tasks = [t for t in tasks if t.status == status]
    if priority:
        tasks = [t for t in tasks if t.priority == priority]

    if not tasks:
        console.print("[yellow]No tasks found[/yellow]")
        return

    # Create beautiful table with Rich
    table = Table(
        title=f"📋 Tasks ({len(tasks)} total)",
        show_header=True,
        header_style="bold magenta",
    )

    table.add_column("ID", style="dim")
    table.add_column("Title", style="cyan")
    table.add_column("Status", style="green")
    table.add_column("Priority", style="yellow")
    table.add_column("Tags", style="blue")

    for task in tasks:
        # Color code status
        status_emoji = {
            TaskStatus.TODO: "⭕",
            TaskStatus.IN_PROGRESS: "🔄",
            TaskStatus.COMPLETED: "✅",
            TaskStatus.ARCHIVED: "📦",
        }

        table.add_row(
            task.id[:8] + "...",  # Shortened ID
            task.title,
            f"{status_emoji.get(TaskStatus, '')} {task.status.value}",
            task.priority.value,
            ", ".join(task.tags) if task.tags else "-",
        )

    console.print(table)


@app.command("show")
def show_task(
    task_id: Annotated[str, typer.Argument(help="Task ID to display")],
) -> None:
    """
    Show detailed information about a specific task.

    Example:
      task-manager show 1234567890.123
    """
    task = task_manager.get_task_by_id(task_id)

    if not task:
        console.print(f"[red]Task not found:[/red] {task_id}")
        raise typer.Exit(code=1)

    # Pretty print task details
    console.print(
        Panel.fit(
            f"[bold cyan]{task.title}[/bold cyan]\n\n"
            f"[bold]Description:[/bold] {task.description}\n"
            f"[bold]Status:[/bold] {task.status.value}\n"
            f"[bold]Priority:[/bold] {task.priority.value}\n"
            f"[bold]Tags:[/bold] {', '.join(task.tags) if task.tags else 'None'}\n"
            f"[bold]Created:[/bold] {task.created_at.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"[bold]ID:[/bold] {task.id}",
            title="Task Details",
            border_style="cyan",
        )
    )


@app.command("complete")
def complete_task(
    task_id: Annotated[str, typer.Argument(help="Task ID to complete")],
) -> None:
    """
    Mark a task as completed.

    Example:
      task-manager complete 1234567890.123
    """
    task = task_manager.get_task_by_id(task_id)

    if not task:
        console.print(f"[red]Task not found:[/red] {task_id}")
        raise typer.Exit(code=1)

    task.mark_complete()
    task_manager.storage.save_tasks(task_manager.tasks)

    console.print(f"[green]✓[/green] Task '{task.title}' marked as complete!")


@app.command("delete")
def delete_task(
    task_id: Annotated[str, typer.Argument(help="Task ID to delete")],
    force: Annotated[
        bool, typer.Option("--force", "-f", help="Skip confirmation")
    ] = False,
) -> None:
    """
    Delete a task.

    Example:
      task-manager delete 1234567890.123
      task-manager delete 1234567890.123 --force
    """
    task = task_manager.get_task_by_id(task_id)

    if not task:
        console.print(f"[red]Task not found:[/red] {task_id}")
        raise typer.Exit(code=1)

    # Confirmation unless --force flag is used
    if not force:
        confirm = typer.confirm(f"Are you sure you want to delete '{task.title}'?")
        if not confirm:
            console.print("[yellow]Deletion cancelled[/yellow]")
            return

    if task_manager.delete_task(task_id):
        console.print("[green]✓[/green] Task deleted successfully")
    else:
        console.print("[red]Failed to delete task[/red]")


@app.command("search")
def search_tasks(query: Annotated[str, typer.Argument(help="Search query")]) -> None:
    """
    Search tasks by title, description, or tags.

    Example:
      task-manager search "documentation"
    """
    results = task_manager.search_tasks(query)

    if not results:
        console.print(f"[yellow]No tasks found matching '{query}'[/yellow]")
        return

    console.print(f"\n[bold]Found {len(results)} task(s) matching '{query}':[/bold]\n")

    for task in results:
        console.print(
            f"• [cyan]{task.title}[/cyan] ({task.status.value}) - ID: {task.id[:12]}..."
        )


@app.command("stats")
def show_statistics() -> None:
    """
    Display task statistics

    Example:
      task-manager stats
    """
    stats = task_manager.get_statistics()

    # Create stats table
    table = Table(
        title="📊 Task Statistics", show_header=True, header_style="bold magenta"
    )

    table.add_column("Metric", style="cyan")
    table.add_column("Count", justify="right", style="green")

    table.add_row("Total Tasks", str(stats["total"]))
    table.add_row("", "")  # Separator
    table.add_row("Todo", str(stats["todo"]))
    table.add_row("In Progress", str(stats["in_progress"]))
    table.add_row("Completed", str(stats["completed"]))
    table.add_row("", "")  # Separator

    for priority, count in stats["by_priority"].items():
        table.add_row(f"{priority.capitalize()} Priority", str(count))

    console.print(table)


# ============================================================================
# ENTRY POINT
# ============================================================================
if __name__ == "__main__":
    """
    Entry point using Typer's app runner.

    Typer automatically:
    - Parses command-line arguments
    - Generates help documentation (--help)
    - Handles errors and exceptions
    - Provides beautiful error messages
    """
    app()
