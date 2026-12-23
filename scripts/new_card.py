#!/usr/bin/env python3
"""Scaffold a new Pokemon TCG card implementation and corresponding test template."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
CARD_TYPES = ("pokemon", "item", "supporter", "tool", "stadium", "energy")


def _q(value: str) -> str:
    """Serialize a string as a double-quoted Python string literal."""
    return json.dumps(value, ensure_ascii=False)


def slugify(name: str) -> str:
    """Convert a card name into a lowercase snake_case Python module name."""
    cleaned = name.replace("'", "").replace("\u2019", "")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", cleaned).strip("_").lower()
    if not slug:
        raise ValueError(f"Cannot derive valid module slug from name: {name!r}")
    if slug[0].isdigit():
        slug = f"card_{slug}"
    return slug


def make_class_name(set_code: str, number_padded: str, name: str) -> str:
    """Build a PascalCase class name following repo convention (e.g. PAF007Charmander)."""
    cleaned = name.replace("'", "").replace("\u2019", "")
    parts = [part for part in re.split(r"[^a-zA-Z0-9]+", cleaned) if part]
    pascal = "".join("EX" if part.lower() == "ex" else part[0].upper() + part[1:] for part in parts)
    return f"{set_code}{number_padded}{pascal}"


def render_card_source(
    card_type: str,
    set_code: str,
    number_padded: str,
    name: str,
    class_name: str,
) -> str:
    """Render the Python source for the scaffolded card class."""
    if card_type == "pokemon":
        return f"""from ptcg.core.action import AttackAction, PlayPokemonAction
from ptcg.core.attack import Attack
from ptcg.core.card import PokemonCard
from ptcg.core.enums import (
    CardType,
    PokemonPosition,
    PokemonRule,
    PokemonType,
    Stage,
)
from ptcg.core.reducer import reduce_attack_action, reduce_play_pokemon_action
from ptcg.utils.utils import check_energy, opponent_active


class {class_name}(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = {_q(set_code)}
        self.number = {_q(number_padded)}
        self.id = f"{{self.set_name}}-{{self.number}}"
        self.name = {_q(name)}
        self.hp = 60
        self.pokemonType = PokemonType.NORMAL
        self.pokemonRule = PokemonRule.NONE
        self.stage = Stage.BASIC
        self.cardType = CardType.COLORLESS
        self.retreat = [CardType.COLORLESS]
        self.weakness = []
        self.resistance = []
        self.prize = 1

        self.energy = []
        self.attachment = []

        self.attacks = [
            Attack(
                {{
                    "name": "Tackle",
                    "damage": 20,
                    "cost": [CardType.COLORLESS],
                    "text": "",
                }}
            )
        ]
        self.ability = []

    def get_actions(self, state):
        actions = []
        targets = opponent_active(state)

        if self.position == PokemonPosition.ACTIVE:
            for attack in self.attacks:
                if check_energy(attack.cost, self.energy):
                    actions.extend(
                        [AttackAction(state.turn, self, attack, target) for target in targets]
                    )

        return actions

    def reduce_action(self, action, state):
        if isinstance(action, PlayPokemonAction):
            reduce_play_pokemon_action(action, state)
        elif isinstance(action, AttackAction):
            yield from reduce_attack_action(action, state)
"""

    if card_type == "item":
        return f"""from ptcg.core.action import UseItemAction
from ptcg.core.card import ItemCard
from ptcg.core.enums import CardPosition, CardType
from ptcg.utils.utils import current_player, move_cards


class {class_name}(ItemCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = {_q(set_code)}
        self.number = {_q(number_padded)}
        self.id = f"{{self.set_name}}-{{self.number}}"
        self.name = {_q(name)}
        self.cardType = CardType.NONE
        self.text = "TODO: Add card text."

    def get_actions(self, state):
        player = current_player(state)
        return [UseItemAction(player.id, self)]

    def reduce_action(self, action, state):
        if isinstance(action, UseItemAction):
            player = current_player(state)
            move_cards(
                self, (player.id, CardPosition.HAND), (player.id, CardPosition.DISCARD), state
            )
            # TODO: Implement item effect.
"""

    if card_type == "supporter":
        return f"""from ptcg.core.action import UseSupporterAction
from ptcg.core.card import SupporterCard
from ptcg.core.enums import CardPosition, CardType
from ptcg.utils.utils import current_player, move_cards


class {class_name}(SupporterCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = {_q(set_code)}
        self.number = {_q(number_padded)}
        self.id = f"{{self.set_name}}-{{self.number}}"
        self.name = {_q(name)}
        self.cardType = CardType.NONE
        self.text = "TODO: Add card text."

    def get_actions(self, state):
        player = current_player(state)
        if player.supporterPlayedTurn:
            return []
        return [UseSupporterAction(state.turn, self)]

    def reduce_action(self, action, state):
        if isinstance(action, UseSupporterAction):
            player = current_player(state)
            move_cards(
                self, (player.id, CardPosition.HAND), (player.id, CardPosition.DISCARD), state
            )
            # TODO: Implement supporter effect.
            player.supporterPlayedTurn = True
"""

    if card_type == "tool":
        return f"""from ptcg.core.action import UseToolAction
from ptcg.core.card import ToolCard
from ptcg.core.enums import CardPosition, CardType
from ptcg.utils.utils import can_attach_tool, current_all_pokemon, current_player, move_cards


class {class_name}(ToolCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = {_q(set_code)}
        self.number = {_q(number_padded)}
        self.id = f"{{self.set_name}}-{{self.number}}"
        self.name = {_q(name)}
        self.cardType = CardType.NONE
        self.text = "TODO: Add card text."
        self.hasAttached = False
        self.attachedTo = None

    def get_actions(self, state):
        if self.hasAttached:
            return []
        return [
            UseToolAction(state.turn, self, pokemon)
            for pokemon in current_all_pokemon(state)
            if can_attach_tool(pokemon)
        ]

    def reduce_action(self, action, state):
        if isinstance(action, UseToolAction):
            player = current_player(state)
            target = action.target
            target_position = (
                CardPosition.ACTIVE_ATTACHMENT
                if target.cardPosition == CardPosition.ACTIVE
                else CardPosition.BENCH_ATTACHMENT
            )
            move_cards(
                self,
                (player.id, CardPosition.HAND),
                (player.id, target_position, target.index),
                state,
            )
            self.hasAttached = True
            self.attachedTo = [target]
            # TODO: Apply tool effect.
"""

    if card_type == "stadium":
        return f"""from ptcg.core.action import DiscardStadiumAction, PutStadiumAction
from ptcg.core.card import StadiumCard
from ptcg.core.enums import CardPosition, CardType
from ptcg.utils.utils import current_player, discard_card, move_cards, opponent_player


class {class_name}(StadiumCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = {_q(set_code)}
        self.number = {_q(number_padded)}
        self.id = f"{{self.set_name}}-{{self.number}}"
        self.name = {_q(name)}
        self.cardType = CardType.NONE
        self.text = "TODO: Add card text."
        self.playedFrom = None

    def get_actions(self, state):
        actions = []
        player = current_player(state)
        if not player.stadiumPlayedTurn and self in player.hand:
            actions.append(PutStadiumAction(player.id, self))
        # TODO: Add UseStadiumAction if the stadium has an activated effect.
        return actions

    def reduce_action(self, action, state):
        player = current_player(state)
        if isinstance(action, PutStadiumAction):
            if state.stadium:
                old_stadium = state.stadium[0]
                result = old_stadium.reduce_action(
                    DiscardStadiumAction(old_stadium.playedFrom, old_stadium), state
                )
                if result is not None:
                    yield from result
            self.playedFrom = player.id
            player.stadiumPlayedTurn = True
            move_cards(
                action.source, (player.id, CardPosition.HAND), (None, CardPosition.STADIUM), state
            )
        elif isinstance(action, DiscardStadiumAction):
            if self in state.stadium:
                state.stadium.remove(self)
            owner = player if self.playedFrom == player.id else opponent_player(state)
            discard_card(owner, self)
"""

    if card_type == "energy":
        return f"""from ptcg.core.action import AttachEnergyAction
from ptcg.core.card import EnergyCard
from ptcg.core.enums import CardType, EnergyType
from ptcg.core.reducer import reduce_attach_energy_action
from ptcg.utils.utils import can_attach_energy, current_all_pokemon


class {class_name}(EnergyCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = {_q(set_code)}
        self.number = {_q(number_padded)}
        self.id = f"{{self.set_name}}-{{self.number}}"
        self.name = {_q(name)}
        self.cardType = CardType.COLORLESS
        self.energyType = EnergyType.SPECIAL
        self.provides = [CardType.COLORLESS]
        self.text = "TODO: Add card text."

    def get_actions(self, state):
        if not can_attach_energy(state):
            return []
        return [
            AttachEnergyAction(state.turn, self, pokemon) for pokemon in current_all_pokemon(state)
        ]

    def reduce_action(self, action, state):
        if isinstance(action, AttachEnergyAction):
            reduce_attach_energy_action(action, state)
            # TODO: Implement any special energy attach trigger.
"""

    raise ValueError(f"Unsupported card type: {card_type!r}")


def render_test_source(
    card_type: str,
    set_code: str,
    number_padded: str,
    name: str,
    slug: str,
    class_name: str,
) -> str:
    """Render the pytest test template for the scaffolded card."""
    card_id = f"{set_code}-{number_padded}"
    module_path = f"ptcg.cards.{set_code}.{slug}"

    if card_type == "pokemon":
        action_test = f"""@pytest.mark.card({_q(card_id)})
@pytest.mark.card_coverage({_q(card_id)}, "metadata", "get_actions", "reduce_action")
def test_{slug}_metadata_and_attack():
    card = {class_name}()
    assert card.id == {_q(card_id)}
    assert card.name == {_q(name)}
    assert card.set_name == {_q(set_code)}
    assert card.number == {_q(number_padded)}

    defender = make_card("PAF-007")
    card.energy = list(card.attacks[0].cost)
    state = make_state(PlayerZones(active=[card]), PlayerZones(active=[defender]))

    actions = card.get_actions(state)
    assert len(actions) >= 1
    assert isinstance(actions[0], AttackAction)
"""
        extra_imports = (
            "from ptcg.core.action import AttackAction\nfrom tests.helpers.cards import make_card\n"
        )
    elif card_type == "item":
        action_test = f"""@pytest.mark.card({_q(card_id)})
@pytest.mark.card_coverage({_q(card_id)}, "metadata", "get_actions", "reduce_action", "zone_change")
def test_{slug}_metadata_and_use():
    card = {class_name}()
    assert card.id == {_q(card_id)}
    assert card.name == {_q(name)}

    state = make_state(PlayerZones(hand=[card]))
    actions = card.get_actions(state)
    assert len(actions) == 1
    assert isinstance(actions[0], UseItemAction)

    card.reduce_action(actions[0], state)
    assert card in state.player1.discard
"""
        extra_imports = "from ptcg.core.action import UseItemAction\n"
    elif card_type == "supporter":
        action_test = f"""@pytest.mark.card({_q(card_id)})
@pytest.mark.card_coverage({_q(card_id)}, "metadata", "get_actions", "reduce_action", "negative_case")
def test_{slug}_metadata_and_use():
    card = {class_name}()
    assert card.id == {_q(card_id)}
    assert card.name == {_q(name)}

    state = make_state(PlayerZones(hand=[card]))
    actions = card.get_actions(state)
    assert len(actions) == 1
    assert isinstance(actions[0], UseSupporterAction)

    card.reduce_action(actions[0], state)
    assert card in state.player1.discard
    assert state.player1.supporterPlayedTurn is True
    assert card.get_actions(state) == []
"""
        extra_imports = "from ptcg.core.action import UseSupporterAction\n"
    elif card_type == "tool":
        action_test = f"""@pytest.mark.card({_q(card_id)})
@pytest.mark.card_coverage({_q(card_id)}, "metadata", "get_actions", "reduce_action", "zone_change")
def test_{slug}_metadata_and_attach():
    card = {class_name}()
    assert card.id == {_q(card_id)}
    assert card.name == {_q(name)}

    target = make_card("PAF-007")
    state = make_state(PlayerZones(hand=[card], active=[target]))
    actions = card.get_actions(state)
    assert len(actions) == 1
    assert isinstance(actions[0], UseToolAction)

    card.reduce_action(actions[0], state)
    assert card.hasAttached is True
    assert card not in state.player1.hand
"""
        extra_imports = (
            "from ptcg.core.action import UseToolAction\n"
            "from tests.helpers.cards import make_card\n"
        )
    elif card_type == "stadium":
        action_test = f"""@pytest.mark.card({_q(card_id)})
@pytest.mark.card_coverage({_q(card_id)}, "metadata", "get_actions", "reduce_action", "zone_change")
def test_{slug}_metadata_and_put():
    card = {class_name}()
    assert card.id == {_q(card_id)}
    assert card.name == {_q(name)}

    state = make_state(PlayerZones(hand=[card]))
    actions = card.get_actions(state)
    assert len(actions) == 1
    assert isinstance(actions[0], PutStadiumAction)

    list(card.reduce_action(actions[0], state))
    assert card in state.stadium
    assert state.player1.stadiumPlayedTurn is True
"""
        extra_imports = "from ptcg.core.action import PutStadiumAction\n"
    else:  # energy
        action_test = f"""@pytest.mark.card({_q(card_id)})
@pytest.mark.card_coverage({_q(card_id)}, "metadata", "get_actions", "reduce_action", "zone_change")
def test_{slug}_metadata_and_attach():
    card = {class_name}()
    assert card.id == {_q(card_id)}
    assert card.name == {_q(name)}

    target = make_card("PAF-007")
    state = make_state(PlayerZones(hand=[card], active=[target]))
    actions = card.get_actions(state)
    assert len(actions) == 1
    assert isinstance(actions[0], AttachEnergyAction)

    card.reduce_action(actions[0], state)
    assert card in target.attachment
    assert state.player1.energyPlayedTurn is True
"""
        extra_imports = (
            "from ptcg.core.action import AttachEnergyAction\n"
            "from tests.helpers.cards import make_card\n"
        )

    return f"""import pytest

from {module_path} import {class_name}
{extra_imports}from tests.helpers.state_builder import PlayerZones, make_state


{action_test}"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="new_card.py",
        description="Scaffold a new Pokemon TCG card file and pytest test template.",
    )
    parser.add_argument(
        "--type",
        dest="card_type",
        required=True,
        choices=CARD_TYPES,
        help="Card type to scaffold.",
    )
    parser.add_argument(
        "--set",
        dest="set_code",
        required=True,
        help="Set code (e.g. PAF, SVI, TWM).",
    )
    parser.add_argument(
        "--number",
        required=True,
        help="Card number within the set (zero-padded to 3 digits if numeric).",
    )
    parser.add_argument(
        "--name",
        required=True,
        help="Card display name (e.g. 'Rare Candy').",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print generated paths and contents without writing files.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT,
        help="Base output directory (defaults to repository root).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing files if they already exist.",
    )
    return parser


def scaffold_card(
    *,
    card_type: str,
    set_code: str,
    number: str,
    name: str,
    output_dir: Path = ROOT,
    dry_run: bool = False,
    force: bool = False,
) -> tuple[Path, Path, str, str]:
    set_upper = set_code.strip().upper()
    if not set_upper or not re.fullmatch(r"[A-Z0-9]+", set_upper):
        raise ValueError(f"Invalid set code: {set_code!r}")

    num_clean = number.strip()
    if not num_clean:
        raise ValueError("Card number cannot be empty")
    number_padded = num_clean.zfill(3) if num_clean.isdigit() else num_clean.upper()

    slug = slugify(name)
    class_name = make_class_name(set_upper, number_padded, name)

    card_path = output_dir / "src" / "ptcg" / "cards" / set_upper / f"{slug}.py"
    test_path = output_dir / "tests" / "cards" / f"test_{set_upper.lower()}_{slug}.py"

    card_source = render_card_source(card_type, set_upper, number_padded, name, class_name)
    test_source = render_test_source(card_type, set_upper, number_padded, name, slug, class_name)

    if not dry_run:
        if not force:
            existing = [p for p in (card_path, test_path) if p.exists()]
            if existing:
                paths_str = ", ".join(str(p) for p in existing)
                raise FileExistsError(f"Target file(s) already exist: {paths_str}")

        card_path.parent.mkdir(parents=True, exist_ok=True)
        test_path.parent.mkdir(parents=True, exist_ok=True)
        card_path.write_text(card_source, encoding="utf-8")
        test_path.write_text(test_source, encoding="utf-8")

    return card_path, test_path, card_source, test_source


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        card_path, test_path, card_source, test_source = scaffold_card(
            card_type=args.card_type,
            set_code=args.set_code,
            number=args.number,
            name=args.name,
            output_dir=args.output_dir,
            dry_run=args.dry_run,
            force=args.force,
        )
    except (ValueError, FileExistsError) as exc:
        print(f"Error: {exc}")
        return 1

    if args.dry_run:
        print(f"[dry-run] Would write card file: {card_path}")
        print(card_source)
        print(f"[dry-run] Would write test file: {test_path}")
        print(test_source)
    else:
        print(f"Created card file: {card_path}")
        print(f"Created test file: {test_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
