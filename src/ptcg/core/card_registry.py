from __future__ import annotations

import importlib
import inspect
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ptcg.core.card import Card
from ptcg.core.enums import CardType, EnergyType, SuperType, TrainerType

CARDS_DIR = Path(__file__).parent.parent / "cards"

_BASIC_ENERGY_SYMBOL_TO_TYPE: dict[str, CardType] = {
    "g": CardType.GRASS,
    "r": CardType.FIRE,
    "w": CardType.WATER,
    "l": CardType.LIGHTNING,
    "p": CardType.PSYCHIC,
    "f": CardType.FIGHTING,
    "d": CardType.DARK,
    "m": CardType.METAL,
}

_BASIC_ENERGY_NAME_TO_TYPE: dict[str, CardType] = {
    "grass": CardType.GRASS,
    "fire": CardType.FIRE,
    "water": CardType.WATER,
    "lightning": CardType.LIGHTNING,
    "psychic": CardType.PSYCHIC,
    "fighting": CardType.FIGHTING,
    "darkness": CardType.DARK,
    "dark": CardType.DARK,
    "metal": CardType.METAL,
}

_BASIC_ENERGY_SYMBOL_RE = re.compile(r"^(?:basic\s+)?\{([grwlpfmd])\}\s+energy$", re.IGNORECASE)
_BASIC_ENERGY_WORD_RE = re.compile(
    r"^(?:basic\s+)?(grass|fire|water|lightning|psychic|fighting|darkness|dark|metal)\s+energy$",
    re.IGNORECASE,
)


def _normalize_name(name: str) -> str:
    return name.strip().replace("\u2019", "'").replace("\u2018", "'").lower()


def _normalize_number(number: str) -> str:
    stripped = number.strip()
    return stripped.zfill(3) if stripped.isdigit() else stripped


def _extract_basic_energy_type(card_name: str | None) -> CardType | None:
    if not card_name:
        return None
    normalized = _normalize_name(card_name)
    match = _BASIC_ENERGY_SYMBOL_RE.match(normalized)
    if match:
        return _BASIC_ENERGY_SYMBOL_TO_TYPE.get(match.group(1).lower())
    match = _BASIC_ENERGY_WORD_RE.match(normalized)
    if match:
        return _BASIC_ENERGY_NAME_TO_TYPE.get(match.group(1).lower())
    return None


def _coerce_enum(value: str | object | None, enum_cls):
    if value is None:
        return None
    if isinstance(value, enum_cls):
        return value
    if isinstance(value, str):
        key = value.strip().upper()
        try:
            return enum_cls[key]
        except KeyError:
            return None
    return None


@dataclass(frozen=True)
class _CardMeta:
    card_id: str
    name: str
    normalized_name: str
    set_name: str
    number: str
    supertype: SuperType
    card_type: CardType
    trainer_type: TrainerType | None
    energy_type: EnergyType | None


class CardRegistry:
    _instance: CardRegistry | None = None
    _cards: dict[str, type[Card]]
    _meta: dict[str, _CardMeta]
    _loaded: bool

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._cards = {}
            cls._instance._meta = {}
            cls._instance._loaded = False
        return cls._instance

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self._scan_card_implementations()
            self._loaded = True

    def _scan_card_implementations(self) -> None:
        for py_file in sorted(CARDS_DIR.rglob("*.py")):
            if py_file.name == "__init__.py":
                continue
            rel = py_file.relative_to(CARDS_DIR)
            module_name = "ptcg.cards." + str(rel.with_suffix("")).replace("/", ".")

            try:
                module = importlib.import_module(module_name)
            except Exception as e:  # noqa: BLE001 - isolate one broken card module
                print(f"Warning: Could not import {module_name}: {e}")
                continue

            for _attr_name, obj in inspect.getmembers(module, inspect.isclass):
                if not issubclass(obj, Card) or obj is Card:
                    continue
                # Only register classes defined in this module (not re-exported)
                if obj.__module__ != module_name:
                    continue
                try:
                    instance = obj()
                    card_id = instance.id
                    if card_id:
                        self._cards[card_id] = obj
                        self._meta[card_id] = _CardMeta(
                            card_id=card_id,
                            name=instance.name,
                            normalized_name=_normalize_name(instance.name),
                            set_name=instance.set_name,
                            number=instance.number,
                            supertype=instance.superType,
                            card_type=instance.cardType,
                            trainer_type=getattr(instance, "trainerType", None),
                            energy_type=getattr(instance, "energyType", None),
                        )
                except Exception as e:  # noqa: BLE001 - isolate one broken card class
                    print(f"Warning: Could not instantiate {obj.__name__}: {e}")

    def get(self, card_id: str) -> type[Card] | None:
        self._ensure_loaded()
        return self._cards.get(card_id)

    def get_by_set_and_number(self, set_name: str, number: str) -> type[Card] | None:
        self._ensure_loaded()
        norm_num = _normalize_number(number)
        return (
            self._cards.get(f"{set_name}-{norm_num}")
            or self._cards.get(f"{set_name.upper()}-{norm_num}")
            or self._cards.get(f"{set_name}-{number}")
        )

    def get_by_name(self, name: str) -> list[type[Card]]:
        """Return all registered card classes matching ``name`` (case-insensitive)."""
        self._ensure_loaded()
        target = _normalize_name(name)
        matches = [
            card_id for card_id, meta in self._meta.items() if meta.normalized_name == target
        ]
        matches.sort()
        return [self._cards[cid] for cid in matches]

    def resolve(
        self,
        set_name: str,
        number: str,
        card_name: str | None = None,
    ) -> tuple[type[Card] | None, str | None]:
        """Resolve a card by ``set_name`` and ``number``, with alias/reprint fallbacks.

        Resolution order:
        1. Exact ``SET-NUM`` match -> returns ``(card_class, None)``.
        2. Basic Energy alias by energy symbol/type/name (e.g. ``Basic {R} Energy Energy 10``,
           ``Psychic Energy SVE 13``) -> returns ``(card_class, alias_note)``.
        3. Same-name Trainer card reprint fallback (e.g. ``Ultra Ball SVI 196`` -> ``PAF-091``)
           -> returns ``(card_class, alias_note)``.

        Returns:
            ``(card_class, alias_note)`` where ``alias_note`` is ``None`` for exact matches
            or unresolved cards.
        """
        self._ensure_loaded()
        norm_num = _normalize_number(number)

        exact = self.get_by_set_and_number(set_name, norm_num)
        if exact is not None:
            return exact, None

        # Basic Energy resolution by type/name
        energy_card_type = _extract_basic_energy_type(card_name)
        if energy_card_type is not None:
            for card_id in sorted(self._meta):
                meta = self._meta[card_id]
                if (
                    meta.supertype == SuperType.ENERGY
                    and meta.energy_type == EnergyType.BASIC
                    and meta.card_type == energy_card_type
                ):
                    note = (
                        f"Resolved Basic Energy '{card_name}' ({set_name}-{norm_num}) -> {card_id}"
                    )
                    return self._cards[card_id], note

        # Same-name Trainer reprint fallback
        if card_name:
            target_name = _normalize_name(card_name)
            trainer_matches = sorted(
                card_id
                for card_id, meta in self._meta.items()
                if meta.supertype == SuperType.TRAINER and meta.normalized_name == target_name
            )
            if trainer_matches:
                resolved_id = trainer_matches[0]
                note = (
                    f"Reprint fallback for Trainer '{card_name}' ({set_name}-{norm_num}) "
                    f"-> {resolved_id}"
                )
                return self._cards[resolved_id], note

        return None, None

    def search(
        self,
        query: str | None = None,
        set_name: str | None = None,
        supertype: SuperType | str | None = None,
        trainer_type: TrainerType | str | None = None,
        energy_type: EnergyType | str | None = None,
    ) -> list[type[Card]]:
        """Query implemented cards with optional filters.

        Args:
            query: Case-insensitive substring matched against card name or card ID.
            set_name: Exact set code filter (case-insensitive, e.g. ``"PAF"``).
            supertype: ``SuperType`` enum or name string (e.g. ``"POKEMON"``).
            trainer_type: ``TrainerType`` enum or name string (e.g. ``"ITEM"``).
            energy_type: ``EnergyType`` enum or name string (e.g. ``"BASIC"``).

        Returns:
            Sorted list of matching card classes.
        """
        self._ensure_loaded()

        q = query.strip().lower() if query else None
        target_set = set_name.strip().upper() if set_name else None

        target_super = _coerce_enum(supertype, SuperType) if supertype is not None else None
        if supertype is not None and target_super is None:
            return []

        target_trainer = (
            _coerce_enum(trainer_type, TrainerType) if trainer_type is not None else None
        )
        if trainer_type is not None and target_trainer is None:
            return []

        target_energy = _coerce_enum(energy_type, EnergyType) if energy_type is not None else None
        if energy_type is not None and target_energy is None:
            return []

        results: list[type[Card]] = []
        for card_id in sorted(self._meta):
            meta = self._meta[card_id]
            if target_set and meta.set_name.upper() != target_set:
                continue
            if target_super is not None and meta.supertype != target_super:
                continue
            if target_trainer is not None and meta.trainer_type != target_trainer:
                continue
            if target_energy is not None and meta.energy_type != target_energy:
                continue
            if q and q not in meta.normalized_name and q not in meta.card_id.lower():
                continue
            results.append(self._cards[card_id])

        return results

    def describe(self, set_name: str, number: str) -> dict[str, Any] | None:
        """Return detached public metadata for a registered card."""
        card_class = self.get_by_set_and_number(set_name, number)
        if card_class is None:
            return None

        card = card_class()
        description = card.get_info()
        description.update(
            {
                "id": card.id,
                "set_name": card.set_name,
                "number": card.number,
            }
        )
        return description

    def list_all(self) -> list[str]:
        self._ensure_loaded()
        return list(self._cards.keys())


registry = CardRegistry()


def _build_card_list() -> dict[str, type[Card] | None]:
    card_list: dict[str, type[Card] | None] = {"NONE": None}
    for card_id, card_class in registry._cards.items():
        card_list[card_id] = card_class
    return card_list


class _CardListProxy:
    def __init__(self):
        self._cached: dict[str, type[Card] | None] | None = None

    def __getitem__(self, key: str) -> type[Card] | None:
        if self._cached is None:
            registry._ensure_loaded()
            self._cached = _build_card_list()
        return self._cached[key]

    def get(self, key: str, default: type[Card] | None = None) -> type[Card] | None:
        if self._cached is None:
            registry._ensure_loaded()
            self._cached = _build_card_list()
        return self._cached.get(key, default)


CardList: dict[str, type[Card] | None] = _CardListProxy()  # type: ignore
