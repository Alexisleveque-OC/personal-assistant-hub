"""Déclaration des outils Tâches exposés à l'agent."""
from typing import Callable, List, Optional

from app.core.agent.tool_registry import AgentTool
from app.core.agent.tools.tasks_models import (
    AddTaskArgs, CompleteTaskArgs, CorrectTaskArgs, GetTasksArgs, TaskAddedUndo, TaskMutation,
)
from app.core.agent.tools.tasks_tools import TasksTools


def tasks_tool_definitions(
    tools: TasksTools, last_added: Callable[[], Optional[TaskAddedUndo]] = lambda: None,
    undo_last: Callable[[], object] = lambda: None,
) -> List[AgentTool]:
    """`last_added` : tâche qu'Otis vient d'ajouter dans la conversation ; `undo_last` : annule ce dernier ajout."""
    def correct_last_task(args: CorrectTaskArgs) -> TaskMutation:
        return tools.correct_task(args, last_added(), undo_last)

    return [
        AgentTool(
            name="get_tasks",
            description=(
                "Lit les tâches non terminées de la liste Google Tasks « Mes tâches » de l'utilisateur : titre, "
                "échéance éventuelle (jour de la semaine, en retard ou non) et notes. Les tâches avec échéance "
                "viennent d'abord, par date. Sans rapport avec la liste de courses."
            ),
            args_model=GetTasksArgs,
            handler=tools.get_tasks,
        ),
        AgentTool(
            name="add_task",
            description=(
                "Ajoute une tâche à la liste Google Tasks « Mes tâches » (« rappelle-moi de… », « ajoute une tâche… », "
                "« penser à… », « il faut que je… »), avec son jour d'échéance s'il est dit."
            ),
            args_model=AddTaskArgs,
            handler=tools.add_dictated_task,
        ),
        AgentTool(
            name="correct_last_task",
            description=(
                "Corrige la tâche qu'Otis vient d'ajouter, mal comprise (« non, je voulais dire garage », « non, vendredi », "
                "« plutôt à 15 h ») : remplace l'ancienne et garde ce qui n'est pas corrigé. Ne passe que les champs qui changent."
            ),
            args_model=CorrectTaskArgs,
            handler=correct_last_task,
        ),
        AgentTool(
            name="complete_task",
            description="Coche (termine) une tâche de « Mes tâches » par son identifiant, lu au préalable avec get_tasks.",
            args_model=CompleteTaskArgs,
            handler=tools.complete_task,
        ),
    ]
