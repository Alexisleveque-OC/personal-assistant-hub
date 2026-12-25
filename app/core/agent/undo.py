"""Annulation fiable des actions de l'agent : journal SQLite par session et restauration « tout ou rien »."""
from typing import Annotated, List, Literal, Optional, Union

from pydantic import BaseModel, Field, TypeAdapter

from app.connectors.sheets.budget_models import BudgetEntry
from app.core.agent.tools.budget_models import (
    BudgetAliasLearnedUndo,
    BudgetCategoryChangedUndo,
    BudgetEntryAddedUndo,
    InstallmentAddedUndo,
    SplitDeclaredUndo,
    SwileImportUndo,
)
from app.core.agent.tools.budget_tools import BudgetTools
from app.core.agent.tools.meals_models import (
    MealUndo,
    RayonLearnedUndo,
    RecipeCreatedUndo,
    RecipeIngredientsAddedUndo,
    RecipeQuantitiesUndo,
    ShoppingAddedUndo,
    ShoppingCheckedUndo,
    ShoppingRemovedUndo,
)
from app.core.agent.tools.meals_tools import MealsTools
from app.core.agent.tools.sport_models import UndoSnapshot
from app.core.agent.tools.sport_tools import SportToolError, SportTools
from app.core.agent.tools.tasks_models import TaskAddedUndo, TaskCompletedUndo
from app.core.agent.tools.tasks_tools import TasksTools
from app.core.agent.tools.tool_error import ToolError
from app.core.database import DatabaseManager


class NoteUndo(BaseModel):
    kind: Literal["note"] = "note"
    note_id: int


AgentUndo = Annotated[
    Union[
        UndoSnapshot, NoteUndo, ShoppingAddedUndo, ShoppingCheckedUndo, ShoppingRemovedUndo, MealUndo, RayonLearnedUndo,
        RecipeIngredientsAddedUndo, RecipeCreatedUndo, RecipeQuantitiesUndo, TaskAddedUndo, TaskCompletedUndo, BudgetEntryAddedUndo, BudgetCategoryChangedUndo, InstallmentAddedUndo,
        SplitDeclaredUndo, SwileImportUndo, BudgetAliasLearnedUndo,
    ],
    Field(discriminator="kind"),
]
_MEALS_UNDOS = (
    ShoppingAddedUndo, ShoppingCheckedUndo, ShoppingRemovedUndo, MealUndo, RayonLearnedUndo, RecipeIngredientsAddedUndo,
    RecipeCreatedUndo, RecipeQuantitiesUndo,
)
_TASKS_UNDOS = (TaskAddedUndo, TaskCompletedUndo)
_BUDGET_ENTRY_UNDOS = (BudgetEntryAddedUndo, BudgetCategoryChangedUndo)
_BUDGET_UNDOS = _BUDGET_ENTRY_UNDOS + (InstallmentAddedUndo, SplitDeclaredUndo, SwileImportUndo)
CORRECTION_MAX_AGE_MINUTES = 10
_UNDOS_ADAPTER = TypeAdapter(List[AgentUndo])


class UndoError(SportToolError):
    """Annulation impossible (rien à annuler, données modifiées depuis…) : message renvoyé tel quel."""


class UndoBatch(BaseModel):
    id: int
    undos: List[AgentUndo]
    session_id: str = ""
    undone: bool = False


def last_budget_entry(batch: Optional[UndoBatch]) -> Optional[BudgetEntry]:
    """Dernière dépense ou dernier revenu laissé par le lot (ajout ou correction) : cible de « non, c'était dans X »
    (échéanciers et dépenses multiples exclus)."""
    if batch is None:
        return None
    for undo in reversed(batch.undos):
        if isinstance(undo, _BUDGET_ENTRY_UNDOS):
            return undo.entry
    return None


class UndoOutcome(BaseModel):
    batch_id: int
    restored: List[str]
    sport_session_ids: List[int]


class UndoJournal:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def record(self, session_id: str, undos: List[AgentUndo]) -> Optional[int]:
        if not undos:
            return None
        return self.db.add_agent_undo_batch(session_id, _UNDOS_ADAPTER.dump_json(undos).decode("utf-8"))

    def last(self, session_id: str) -> Optional[UndoBatch]:
        row = self.db.get_last_agent_undo_batch(session_id)
        if row is None:
            return None
        return self._batch(row)

    def just_added_task(self, session_id: str) -> Optional[TaskAddedUndo]:
        """Tâche ajoutée par la toute dernière action, cible de « non, je voulais… ».

        Rien si cette action est déjà annulée ou date de plus de 10 minutes : une tâche plus ancienne, juste, serait
        remplacée à tort."""
        row = self.db.get_newest_agent_undo_batch(session_id, CORRECTION_MAX_AGE_MINUTES)
        batch = self._batch(row) if row else None
        if batch is None or batch.undone or len(batch.undos) != 1 or not isinstance(batch.undos[0], TaskAddedUndo):
            return None
        return batch.undos[0]

    def get(self, batch_id: int) -> Optional[UndoBatch]:
        row = self.db.get_agent_undo_batches([batch_id]).get(batch_id)
        return self._batch(row) if row else None

    @staticmethod
    def _batch(row: dict) -> UndoBatch:
        return UndoBatch(
            id=row["id"], undos=_UNDOS_ADAPTER.validate_json(row["undos_json"]), session_id=row["session_id"],
            undone=row.get("undone_at") is not None,
        )

    def mark_undone(self, batch_id: int) -> None:
        if not self.db.mark_agent_undo_batch_undone(batch_id):
            raise UndoError(f"Le lot d'annulation {batch_id} est introuvable ou déjà annulé.")


class UndoService:
    def __init__(
        self, sport_tools: SportTools, db: DatabaseManager, journal: UndoJournal, meals_tools: Optional[MealsTools] = None,
        tasks_tools: Optional[TasksTools] = None, budget_tools: Optional[BudgetTools] = None,
    ) -> None:
        self.sport_tools = sport_tools
        self.tasks_tools = tasks_tools
        self.budget_tools = budget_tools
        self.db = db
        self.journal = journal
        self.meals_tools = meals_tools

    def undo_last(self, session_id: str) -> UndoOutcome:
        batch = self.journal.last(session_id)
        if batch is None:
            raise UndoError("Aucune action récente de l'assistant à annuler dans cette conversation.")
        return self._undo(batch)

    def undo_batch(self, session_id: str, batch_id: int) -> UndoOutcome:
        """Annule une action précise de « Dernières actions », seulement depuis l'appareil qui l'a faite."""
        batch = self.journal.get(batch_id)
        if batch is None:
            raise UndoError(f"Action à annuler introuvable (lot {batch_id}).")
        if batch.session_id != session_id:
            raise UndoError("Cette action a été faite depuis un autre appareil : elle ne peut être annulée que depuis celui-ci.")
        if batch.undone:
            raise UndoError("Cette action est déjà annulée.")
        return self._undo(batch)

    def _undo(self, batch: UndoBatch) -> UndoOutcome:
        steps = list(reversed(batch.undos))
        # Tout ou rien : chaque cible est vérifiée avant la moindre restauration. Seule sa dernière mutation
        # doit correspondre à l'état actuel ; les précédentes s'enchaînent et sont revérifiées pas à pas.
        latest_per_target = {target: index for index, undo in enumerate(batch.undos) for target in self._targets(undo)}
        for index, undo in enumerate(batch.undos):
            owned = {target for target in self._targets(undo) if latest_per_target[target] == index}
            if owned:
                self._check(undo, owned)
        restored = [self._apply(undo) for undo in steps]
        self.journal.mark_undone(batch.id)
        sport_ids = list(dict.fromkeys(u.session_id for u in steps if isinstance(u, UndoSnapshot)))
        return UndoOutcome(batch_id=batch.id, restored=restored, sport_session_ids=sport_ids)

    @staticmethod
    def _targets(undo: AgentUndo) -> List[tuple]:
        if isinstance(undo, NoteUndo):
            return [("note", undo.note_id)]
        if isinstance(undo, BudgetAliasLearnedUndo):
            return [("budget_alias", undo.alias)]
        if isinstance(undo, UndoSnapshot):
            return [("sport_session", undo.session_id)]
        if isinstance(undo, _TASKS_UNDOS):
            return TasksTools.undo_targets(undo)
        if isinstance(undo, _BUDGET_UNDOS):
            return BudgetTools.undo_targets(undo)
        return MealsTools.undo_targets(undo)

    def _meals(self) -> MealsTools:
        if self.meals_tools is None:
            raise UndoError("Annulation impossible : le classeur Repas & Courses est indisponible.")
        return self.meals_tools

    def _tasks(self) -> TasksTools:
        if self.tasks_tools is None:
            raise UndoError("Annulation impossible : Google Tasks est indisponible.")
        return self.tasks_tools

    def _budget(self) -> BudgetTools:
        if self.budget_tools is None:
            raise UndoError("Annulation impossible : le classeur Budget est indisponible.")
        return self.budget_tools

    def _check(self, undo: AgentUndo, targets: set) -> None:
        if isinstance(undo, BudgetAliasLearnedUndo):
            return  # déjà oublié ou réappris autrement : rien à vérifier, l'oubli ne touche que ce couple
        if isinstance(undo, _BUDGET_UNDOS):
            try:
                self._budget().check_undo(undo)
            except ToolError as exc:
                raise UndoError(str(exc)) from exc
            return
        if isinstance(undo, _TASKS_UNDOS):
            try:
                self._tasks().check_undo(undo)
            except ToolError as exc:
                raise UndoError(str(exc)) from exc
            return
        if isinstance(undo, _MEALS_UNDOS):
            try:
                self._meals().check_undo(undo, only=targets)
            except ToolError as exc:
                raise UndoError(str(exc)) from exc
            return
        if isinstance(undo, NoteUndo):
            if self.db.get_note(undo.note_id) is None:
                raise UndoError(f"Annulation impossible : la note {undo.note_id} n'existe plus.")
            return
        try:
            self.sport_tools.check_sport_undo(undo)
        except SportToolError as exc:
            raise UndoError(str(exc)) from exc

    def _apply(self, undo: AgentUndo) -> str:
        if isinstance(undo, BudgetAliasLearnedUndo):
            if self.db.get_budget_alias(undo.alias) == undo.category:
                if undo.previous is not None:
                    self.db.learn_budget_alias(undo.alias, undo.previous)
                    return f"nom appris « {undo.alias} » remis en {undo.previous.strip()}"
                self.db.forget_budget_alias(undo.alias)
            return f"nom appris « {undo.alias} » oublié"
        if isinstance(undo, _BUDGET_UNDOS):
            return self._budget().apply_undo(undo)
        if isinstance(undo, _TASKS_UNDOS):
            return self._tasks().apply_undo(undo)
        if isinstance(undo, _MEALS_UNDOS):
            return self._meals().apply_undo(undo)
        if isinstance(undo, NoteUndo):
            content = self.db.get_note(undo.note_id)["content"]
            self.db.delete_note(undo.note_id)
            return f"note « {content} » supprimée"
        label = f"séance {undo.after.type_seance} du {undo.after.date[8:10]}/{undo.after.date[5:7]}"
        self.sport_tools.undo_sport_mutation(undo)
        return f"{label} supprimée" if undo.action == "created" else f"{label} restaurée"

