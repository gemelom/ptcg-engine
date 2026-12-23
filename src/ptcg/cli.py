"""Command-line entry point for simulations, utilities, and interactive matches."""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from ptcg.core.action import Action
from ptcg.core.card import (
    Card,
    EnergyCard,
    ItemCard,
    PokemonCard,
    StadiumCard,
    SupporterCard,
    ToolCard,
    TrainerCard,
)
from ptcg.core.card_registry import registry
from ptcg.core.enums import EnergyType, PlayerId, Stage, SuperType, TrainerType
from ptcg.core.envs import PokemonTCG
from ptcg.core.state import State
from ptcg.utils.deck_validation import get_available_decks
from ptcg.utils.load_deck import _resolve_deck_path

SUBCOMMANDS = ("run", "play", "cards", "decks", "bench")
CARD_TYPE_FILTERS = (
    "pokemon",
    "trainer",
    "energy",
    "item",
    "supporter",
    "tool",
    "stadium",
    "basic",
    "special",
)
STANDARD_DECK_SIZE = 60
MAX_CARD_COPIES = 4

_BASE_HP_CACHE: dict[type[Card], int] = {}


# =============================================================================
# Argument Parsers
# =============================================================================


def _add_run_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--deck1", help="Deck name or path for player 1.")
    parser.add_argument("--deck2", help="Deck name or path for player 2.")
    parser.add_argument("--seed", type=int, default=0, help="Random seed. Defaults to 0.")
    parser.add_argument(
        "--max-steps",
        type=int,
        default=1000,
        help="Maximum number of actions to run before stopping. Defaults to 1000.",
    )
    parser.add_argument(
        "--policy",
        choices=("first", "random", "human"),
        default="first",
        help="Action selection policy. Defaults to first.",
    )
    parser.add_argument(
        "--record",
        action="store_true",
        help="Record the game with the engine recorder.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose engine logging.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Only print the final result.",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the default simulation argument parser (backwards-compatible)."""
    parser = argparse.ArgumentParser(
        prog="ptcg",
        description="Run a Pokemon TCG engine simulation.",
        epilog=(
            "Subcommands: run, play, cards, decks, bench. "
            "Run 'ptcg <subcommand> --help' for subcommand options."
        ),
    )
    _add_run_arguments(parser)
    return parser


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return parsed


def build_play_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ptcg play",
        description="Play an interactive Pokemon TCG match against a built-in policy.",
    )
    parser.add_argument("--deck", help="Deck name or path for the human player.")
    parser.add_argument("--opponent-deck", help="Deck name or path for the opponent.")
    parser.add_argument("--seed", type=int, default=0, help="Random seed. Defaults to 0.")
    parser.add_argument(
        "--max-steps",
        type=_positive_int,
        default=1000,
        help="Maximum number of engine actions. Defaults to 1000.",
    )
    parser.add_argument(
        "--opponent-policy",
        choices=("first", "random"),
        default="random",
        help="Opponent action policy. Defaults to random.",
    )
    parser.add_argument(
        "--record",
        action="store_true",
        help="Record the game with the engine recorder.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose engine logging.",
    )
    return parser


def build_subcommand_parser() -> argparse.ArgumentParser:
    """Build the subcommand parser for run, cards, decks, and bench."""
    parser = argparse.ArgumentParser(
        prog="ptcg",
        description="Pokemon TCG engine CLI.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run a Pokemon TCG simulation.")
    _add_run_arguments(run_parser)

    cards_parser = subparsers.add_parser("cards", help="Search and list implemented cards.")
    cards_parser.add_argument("--set", dest="set_name", help="Filter by set code (e.g. PAF, SVI).")
    cards_parser.add_argument(
        "--type",
        dest="card_type",
        choices=CARD_TYPE_FILTERS,
        help="Filter by card type or subtype.",
    )
    cards_parser.add_argument(
        "--search",
        help="Case-insensitive substring match against card name or ID.",
    )
    cards_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output matching cards as JSON.",
    )

    decks_parser = subparsers.add_parser("decks", help="List bundled decks or audit a deck file.")
    decks_parser.add_argument(
        "--check",
        metavar="PATH_OR_NAME",
        help="Inspect and validate a deck file or bundled deck name.",
    )

    bench_parser = subparsers.add_parser("bench", help="Run a batch benchmark of simulations.")
    bench_parser.add_argument("--deck1", help="Deck name or path for player 1.")
    bench_parser.add_argument("--deck2", help="Deck name or path for player 2.")
    bench_parser.add_argument(
        "--games",
        type=int,
        default=10,
        help="Number of games to simulate. Defaults to 10.",
    )
    bench_parser.add_argument(
        "--policy",
        choices=("first", "random"),
        default="first",
        help="Action selection policy. Defaults to first.",
    )
    bench_parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="Starting random seed (uses seed..seed+N-1). Defaults to 0.",
    )
    bench_parser.add_argument(
        "--max-steps",
        type=int,
        default=1000,
        help="Maximum number of actions per game. Defaults to 1000.",
    )

    return parser


# =============================================================================
# Action Helpers & Interactive Rendering
# =============================================================================


def select_action(actions: Sequence[Action], policy: str, rng: random.Random) -> Action:
    if policy == "random":
        return rng.choice(actions)
    return actions[0]


def describe_action(action: Action) -> str:
    try:
        return action.to_nl()
    except Exception:  # noqa: BLE001 - action renderers are third-party card code
        return repr(action)


def _get_base_hp(pokemon: PokemonCard) -> int:
    cls = type(pokemon)
    if cls not in _BASE_HP_CACHE:
        try:
            _BASE_HP_CACHE[cls] = int(cls().hp)
        except Exception:  # noqa: BLE001 - isolate cards with custom constructors
            _BASE_HP_CACHE[cls] = int(getattr(pokemon, "hp", 0))
    return _BASE_HP_CACHE[cls]


def _format_pokemon(pokemon: PokemonCard) -> str:
    current_hp = int(getattr(pokemon, "hp", 0))
    base_hp = _get_base_hp(pokemon)
    max_hp = max(base_hp, current_hp)
    damage = max(0, max_hp - current_hp)

    extras: list[str] = []
    energies = getattr(pokemon, "energy", []) or []
    if energies:
        energy_counts = Counter(
            e.name.capitalize() if hasattr(e, "name") else str(e) for e in energies
        )
        energy_str = ", ".join(f"{name} x{cnt}" for name, cnt in energy_counts.items())
        extras.append(f"Energy: {energy_str}")

    attachments = getattr(pokemon, "attachment", []) or []
    tools = [card.name for card in attachments if isinstance(card, ToolCard)]
    if tools:
        extras.append(f"Tools: {', '.join(tools)}")

    suffix = f" [{' | '.join(extras)}]" if extras else ""
    return f"{pokemon.name} (HP {current_hp}/{max_hp}, dmg {damage}){suffix}"


def format_board_state(state: State, viewer: PlayerId | None = None) -> str:
    """Format a compact, readable terminal summary of the current game state."""
    viewer_id = viewer or state.turn or PlayerId.PLAYER1
    if viewer_id == PlayerId.PLAYER2:
        me, opp = state.player2, state.player1
        me_label, opp_label = "Player2", "Player1"
    else:
        me, opp = state.player1, state.player2
        me_label, opp_label = "Player1", "Player2"

    turn_label = (
        "Player1"
        if state.turn == PlayerId.PLAYER1
        else ("Player2" if state.turn == PlayerId.PLAYER2 else "Setup")
    )
    stadium_name = state.stadium[0].name if state.stadium else "None"

    lines = [
        f"=== Turn {state.turn_number} | {turn_label}'s Turn | Stadium: {stadium_name} ===",
        (
            f"[Opponent - {opp_label}] "
            f"Prizes: {len(opp.prize)} | Deck: {len(opp.left)} | "
            f"Hand: {len(opp.hand)} | Discard: {len(opp.discard)}"
        ),
        f"  Active: {_format_pokemon(opp.active[0]) if opp.active else '(empty)'}",
    ]
    if opp.bench:
        bench_parts = [f"[{i}] {_format_pokemon(p)}" for i, p in enumerate(opp.bench, start=1)]
        lines.append(f"  Bench:  {'; '.join(bench_parts)}")
    else:
        lines.append("  Bench:  (empty)")

    lines.extend(
        [
            (
                f"[Active View - {me_label}] "
                f"Prizes: {len(me.prize)} | Deck: {len(me.left)} | "
                f"Hand: {len(me.hand)} | Discard: {len(me.discard)}"
            ),
            f"  Active: {_format_pokemon(me.active[0]) if me.active else '(empty)'}",
        ]
    )
    if me.bench:
        bench_parts = [f"[{i}] {_format_pokemon(p)}" for i, p in enumerate(me.bench, start=1)]
        lines.append(f"  Bench:  {'; '.join(bench_parts)}")
    else:
        lines.append("  Bench:  (empty)")

    if me.hand:
        hand_str = ", ".join(card.name for card in me.hand)
        lines.append(f"  Hand ({len(me.hand)}): {hand_str}")
    else:
        lines.append("  Hand (0): (empty)")

    return "\n".join(lines)


def _print_actions(actions: Sequence[Action]) -> None:
    print("Legal actions:")
    for idx, action in enumerate(actions, start=1):
        print(f"  [{idx}] {describe_action(action)}")


def _print_interactive_help(num_actions: int) -> None:
    print("Commands:")
    print(f"  1-{num_actions:<4} Select the numbered action to execute")
    print("  s/state Re-print the full board state and legal actions")
    print("  h/help  Show this help message")
    print("  q/quit  Quit the interactive game")


def prompt_human_action(
    actions: Sequence[Action],
    state: State,
    info: dict[str, Any],
    viewer: PlayerId | None = None,
    input_fn: Callable[[str], str] | None = None,
) -> Action | None:
    """Render board state and legal actions, then read a valid human choice.

    Returns the chosen Action, or None if the user chooses to quit.
    """
    reader = input if input_fn is None else input_fn
    print()
    print(format_board_state(state, viewer=viewer))

    auto_events = info.get("auto_executed") or []
    for event in auto_events:
        print(f"  * {event}")

    prompt_obj = info.get("prompt")
    if prompt_obj is not None and getattr(prompt_obj, "tips", ""):
        print(f"Prompt: {prompt_obj.tips}")

    _print_actions(actions)

    while True:
        try:
            raw = reader(f"Choose action [1-{len(actions)}] (s=state, h=help, q=quit): ")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting game.")
            return None

        choice = raw.strip()
        lowered = choice.lower()

        if lowered in ("q", "quit"):
            return None
        if lowered in ("h", "help"):
            _print_interactive_help(len(actions))
            continue
        if lowered in ("s", "state"):
            print()
            print(format_board_state(state, viewer=viewer))
            _print_actions(actions)
            continue

        if not choice:
            print(f"Please enter a number between 1 and {len(actions)}, or s/h/q.")
            continue

        try:
            idx = int(choice)
        except ValueError:
            print(
                f"Invalid input '{choice}'. Enter a number between 1 and {len(actions)}, or s/h/q."
            )
            continue

        if 1 <= idx <= len(actions):
            return actions[idx - 1]

        print(
            f"Choice {idx} is out of range. Enter a number between 1 and {len(actions)}, or s/h/q."
        )


# =============================================================================
# Subcommand Handlers
# =============================================================================


def run(args: argparse.Namespace) -> int:
    rng = random.Random(args.seed)

    env = PokemonTCG(
        seed=args.seed,
        deck1=args.deck1,
        deck2=args.deck2,
        verbose=args.verbose,
        record_game=args.record,
    )
    env.set_seed(args.seed)

    _obs, reward, done, info = env.reset()
    steps = 0

    while not done and steps < args.max_steps:
        actions = info.get("raw_available_actions", [])
        if not actions:
            print(f"No available actions at step {steps}.")
            return 2

        if args.policy == "human":
            state = info.get("full_state", env.gamestate)
            action = prompt_human_action(actions, state, info, viewer=info.get("turn"))
            if action is None:
                print(f"Game quit after {steps} steps.")
                return 0
        else:
            action = select_action(actions, args.policy, rng)
            if not args.quiet:
                turn = info.get("turn")
                print(f"{steps + 1:04d} {turn}: {describe_action(action)}")

        _obs, reward, done, info = env.step(action)
        steps += 1

    winner = info.get("winner") or env.winner
    if done:
        print(f"Game finished in {steps} steps. Winner: {winner}. Reward: {reward}.")
        return 0

    print(f"Stopped after {steps} steps without a winner. Last reward: {reward}.")
    return 1


def play(args: argparse.Namespace) -> int:
    """Interactive gameplay: Player 1 is human, Player 2 uses --opponent policy."""
    rng = random.Random(args.seed)

    env = PokemonTCG(
        seed=args.seed,
        deck1=args.deck1,
        deck2=args.deck2,
        verbose=False,
        record_game=False,
    )
    env.set_seed(args.seed)

    _obs, reward, done, info = env.reset()
    steps = 0
    max_steps = getattr(args, "max_steps", 1000)

    print("Starting interactive Pokemon TCG match (You = Player1, Opponent = Player2).")
    print("Type 'h' for help, 's' to inspect state, or 'q' to quit.")

    while not done and steps < max_steps:
        actions = info.get("raw_available_actions", [])
        if not actions:
            print(f"No available actions at step {steps}.")
            return 2

        turn = info.get("turn")
        state = info.get("full_state", env.gamestate)

        if turn == PlayerId.PLAYER2:
            action = select_action(actions, args.opponent, rng)
            print(f"[Opponent] {describe_action(action)}")
        else:
            action = prompt_human_action(actions, state, info, viewer=PlayerId.PLAYER1)
            if action is None:
                print(f"Quit interactive match after {steps} steps.")
                return 0

        _obs, reward, done, info = env.step(action)
        steps += 1

    winner = info.get("winner") or env.winner
    if done:
        print(f"\nGame finished in {steps} steps. Winner: {winner}. Reward: {reward}.")
        return 0

    print(f"\nStopped after {steps} steps without a winner. Last reward: {reward}.")
    return 1


def _card_type_label(card: Card) -> tuple[str, str]:
    """Return (display_type, subtype_name) for a card instance."""
    if isinstance(card, PokemonCard):
        stage_name = card.stage.name if hasattr(card.stage, "name") else str(card.stage)
        stage_label = stage_name.replace("_", " ").title()
        return f"Pokemon ({stage_label})", stage_name
    if isinstance(card, TrainerCard):
        trainer_name = (
            card.trainerType.name if hasattr(card.trainerType, "name") else str(card.trainerType)
        )
        return f"Trainer ({trainer_name.title()})", trainer_name
    if isinstance(card, EnergyCard):
        energy_name = (
            card.energyType.name if hasattr(card.energyType, "name") else str(card.energyType)
        )
        return f"Energy ({energy_name.title()})", energy_name
    super_name = card.superType.name if hasattr(card.superType, "name") else str(card.superType)
    return super_name.title(), super_name


def _matches_type_filter(card: Card, type_filter: str) -> bool:
    if type_filter == "pokemon":
        return isinstance(card, PokemonCard) or card.superType == SuperType.POKEMON
    if type_filter == "trainer":
        return isinstance(card, TrainerCard) or card.superType == SuperType.TRAINER
    if type_filter == "energy":
        return isinstance(card, EnergyCard) or card.superType == SuperType.ENERGY
    if type_filter == "item":
        return isinstance(card, ItemCard) or (
            isinstance(card, TrainerCard) and card.trainerType == TrainerType.ITEM
        )
    if type_filter == "supporter":
        return isinstance(card, SupporterCard) or (
            isinstance(card, TrainerCard) and card.trainerType == TrainerType.SUPPORTER
        )
    if type_filter == "tool":
        return isinstance(card, ToolCard) or (
            isinstance(card, TrainerCard) and card.trainerType == TrainerType.TOOL
        )
    if type_filter == "stadium":
        return isinstance(card, StadiumCard) or (
            isinstance(card, TrainerCard) and card.trainerType == TrainerType.STADIUM
        )
    if type_filter == "basic":
        return isinstance(card, EnergyCard) and card.energyType == EnergyType.BASIC
    if type_filter == "special":
        return isinstance(card, EnergyCard) and card.energyType == EnergyType.SPECIAL
    return False


def query_cards(
    set_name: str | None = None,
    card_type: str | None = None,
    search: str | None = None,
) -> list[dict[str, str]]:
    """Query implemented cards from the registry with optional filters."""
    results: list[dict[str, str]] = []
    set_upper = set_name.upper() if set_name else None
    search_lower = search.lower() if search else None

    for card_id in sorted(registry.list_all()):
        card_cls = registry.get(card_id)
        if card_cls is None:
            continue
        card = card_cls()

        if set_upper and card.set_name.upper() != set_upper:
            continue
        if card_type and not _matches_type_filter(card, card_type):
            continue
        if search_lower and (
            search_lower not in card.name.lower() and search_lower not in card.id.lower()
        ):
            continue

        type_label, subtype = _card_type_label(card)
        super_name = card.superType.name if hasattr(card.superType, "name") else str(card.superType)
        results.append(
            {
                "id": card.id,
                "name": card.name,
                "type": type_label,
                "super_type": super_name,
                "subtype": subtype,
                "set": card.set_name,
                "number": card.number,
            }
        )

    return results


def cards(args: argparse.Namespace) -> int:
    """List or search implemented cards."""
    matched = query_cards(
        set_name=args.set_name,
        card_type=args.card_type,
        search=args.search,
    )

    if args.as_json:
        print(json.dumps(matched, indent=2))
        return 0

    if not matched:
        print("No cards found matching the given filters.")
        return 0

    id_w = max(len("ID"), *(len(c["id"]) for c in matched))
    name_w = max(len("Name"), *(len(c["name"]) for c in matched))
    type_w = max(len("Type"), *(len(c["type"]) for c in matched))
    set_w = max(len("Set"), *(len(c["set"]) for c in matched))

    header = f"{'ID':<{id_w}}  {'Name':<{name_w}}  {'Type':<{type_w}}  Set"
    sep = f"{'-' * id_w}  {'-' * name_w}  {'-' * type_w}  {'-' * set_w}"
    print(header)
    print(sep)
    for row in matched:
        print(
            f"{row['id']:<{id_w}}  {row['name']:<{name_w}}  {row['type']:<{type_w}}  {row['set']}"
        )
    print(f"\nTotal: {len(matched)} card(s)")
    return 0


def audit_deck(deck_source: str | Path) -> dict[str, Any]:
    """Parse and audit a deck file without failing on the first missing card."""
    deck_path = _resolve_deck_path(str(deck_source))
    lines = deck_path.read_text(encoding="utf-8").splitlines()

    total_cards = 0
    found_cards = 0
    pokemon_count = 0
    trainer_count = 0
    energy_count = 0
    basic_pokemon_count = 0

    found_entries: list[dict[str, Any]] = []
    missing_entries: list[dict[str, Any]] = []
    parse_errors: list[str] = []
    copy_counts: Counter[str] = Counter()

    for line_num, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" in line and not line[0].isdigit():
            continue

        parts = line.split()
        if len(parts) < 4:
            parse_errors.append(
                f"Line {line_num}: Invalid format '{line}'. "
                "Expected: <count> <card_name> <set> <number>"
            )
            continue

        try:
            count = int(parts[0])
        except ValueError:
            parse_errors.append(f"Line {line_num}: Invalid count '{parts[0]}'")
            continue

        if count <= 0:
            parse_errors.append(f"Line {line_num}: Count must be positive (got {count})")
            continue

        raw_name = " ".join(parts[1:-2])
        set_name = parts[-2]
        number = parts[-1].zfill(3)
        card_id = f"{set_name}-{number}"

        total_cards += count
        card_cls, alias_note = registry.resolve(set_name, number, card_name=raw_name)
        if card_cls is None:
            missing_entries.append(
                {"line": line_num, "count": count, "id": card_id, "name": raw_name}
            )
            copy_counts[raw_name] += count
            continue

        card = card_cls()
        found_cards += count
        entry = {"line": line_num, "count": count, "id": card.id, "name": card.name}
        if alias_note:
            entry["alias"] = alias_note
        found_entries.append(entry)

        is_basic_energy = isinstance(card, EnergyCard) and card.energyType == EnergyType.BASIC
        if not is_basic_energy:
            copy_counts[card.name] += count

        if card.superType == SuperType.POKEMON:
            pokemon_count += count
            if isinstance(card, PokemonCard) and card.stage == Stage.BASIC:
                basic_pokemon_count += count
        elif card.superType == SuperType.TRAINER:
            trainer_count += count
        elif card.superType == SuperType.ENERGY:
            energy_count += count

    copy_limit_violations = [
        {"name": name, "count": cnt}
        for name, cnt in sorted(copy_counts.items())
        if cnt > MAX_CARD_COPIES
    ]

    valid = (
        not parse_errors
        and not missing_entries
        and total_cards == STANDARD_DECK_SIZE
        and basic_pokemon_count >= 1
        and not copy_limit_violations
    )

    return {
        "path": str(deck_path),
        "total_cards": total_cards,
        "found_cards": found_cards,
        "missing_cards": total_cards - found_cards,
        "found_entries": found_entries,
        "missing_entries": missing_entries,
        "parse_errors": parse_errors,
        "pokemon_count": pokemon_count,
        "trainer_count": trainer_count,
        "energy_count": energy_count,
        "basic_pokemon_count": basic_pokemon_count,
        "copy_limit_violations": copy_limit_violations,
        "valid": valid,
    }


def decks(args: argparse.Namespace) -> int:
    """List bundled decks or check a deck file."""
    if not args.check:
        available = get_available_decks()
        if not available:
            print("No bundled decks found.")
            return 0
        print("Available bundled decks:")
        for name in available:
            print(f"  - {name}")
        return 0

    try:
        report = audit_deck(args.check)
    except FileNotFoundError as exc:
        print(f"Error: {exc}")
        return 1

    status = "VALID" if report["valid"] else "INVALID"
    print(f"Deck audit: {report['path']}")
    print(f"Status: {status}")
    print(
        f"Total cards: {report['total_cards']} "
        f"(Found: {report['found_cards']}, Missing: {report['missing_cards']})"
    )
    print(
        f"Breakdown: Pokemon={report['pokemon_count']} "
        f"(Basic={report['basic_pokemon_count']}), "
        f"Trainer={report['trainer_count']}, Energy={report['energy_count']}"
    )

    checks = [
        (
            "Deck size == 60",
            report["total_cards"] == STANDARD_DECK_SIZE,
            f"got {report['total_cards']}",
        ),
        (
            "All cards implemented",
            len(report["missing_entries"]) == 0,
            f"{len(report['missing_entries'])} missing entry(s)",
        ),
        (
            "At least 1 Basic Pokemon",
            report["basic_pokemon_count"] >= 1,
            f"got {report['basic_pokemon_count']}",
        ),
        (
            f"Copy limit (<= {MAX_CARD_COPIES}, excl. Basic Energy)",
            len(report["copy_limit_violations"]) == 0,
            f"{len(report['copy_limit_violations'])} violation(s)",
        ),
        (
            "Line format valid",
            len(report["parse_errors"]) == 0,
            f"{len(report['parse_errors'])} error(s)",
        ),
    ]
    print("Checks:")
    for label, passed, detail in checks:
        mark = "PASS" if passed else "FAIL"
        print(f"  [{mark}] {label} ({detail})")

    if report["missing_entries"]:
        print("Missing cards:")
        for entry in report["missing_entries"]:
            print(f"  - Line {entry['line']}: {entry['count']}x {entry['name']} ({entry['id']})")

    if report["copy_limit_violations"]:
        print("Copy limit violations:")
        for v in report["copy_limit_violations"]:
            print(f"  - {v['name']}: {v['count']} copies (max {MAX_CARD_COPIES})")

    if report["parse_errors"]:
        print("Parse errors:")
        for err in report["parse_errors"]:
            print(f"  - {err}")

    return 0 if report["valid"] else 1


def bench(args: argparse.Namespace) -> int:
    """Run a batch of N simulations with seeds seed..seed+N-1."""
    if args.games <= 0:
        print("Error: --games must be at least 1.")
        return 1

    p1_wins = 0
    p2_wins = 0
    draws_or_timeouts = 0
    errors = 0
    total_steps = 0
    completed_runs = 0
    error_details: list[str] = []

    for i in range(args.games):
        game_seed = args.seed + i
        rng = random.Random(game_seed)
        try:
            env = PokemonTCG(
                seed=game_seed,
                deck1=args.deck1,
                deck2=args.deck2,
                verbose=False,
                record_game=False,
            )
            env.set_seed(game_seed)
            _obs, _reward, done, info = env.reset()
            steps = 0
            stalled = False

            while not done and steps < args.max_steps:
                actions = info.get("raw_available_actions", [])
                if not actions:
                    stalled = True
                    break
                action = select_action(actions, args.policy, rng)
                _obs, _reward, done, info = env.step(action)
                steps += 1

            if stalled:
                errors += 1
                error_details.append(f"seed={game_seed}: no available actions at step {steps}")
                continue

            total_steps += steps
            completed_runs += 1
            winner = info.get("winner") or env.winner
            if done and winner == PlayerId.PLAYER1:
                p1_wins += 1
            elif done and winner == PlayerId.PLAYER2:
                p2_wins += 1
            else:
                draws_or_timeouts += 1
        except Exception as exc:  # noqa: BLE001 - report per-seed simulation errors
            errors += 1
            error_details.append(f"seed={game_seed}: {type(exc).__name__}: {exc}")

    avg_steps = (total_steps / completed_runs) if completed_runs else 0.0
    p1_rate = (p1_wins / args.games) * 100.0
    p2_rate = (p2_wins / args.games) * 100.0
    d1 = args.deck1 or "default"
    d2 = args.deck2 or "default"
    end_seed = args.seed + args.games - 1

    print(f"Benchmark: {d1} (P1) vs {d2} (P2)")
    print(
        f"Config: games={args.games}, policy={args.policy}, "
        f"seeds={args.seed}..{end_seed}, max_steps={args.max_steps}"
    )
    print()
    rows = [
        ("P1 wins", f"{p1_wins} ({p1_rate:.1f}%)"),
        ("P2 wins", f"{p2_wins} ({p2_rate:.1f}%)"),
        ("Draws/Timeouts", str(draws_or_timeouts)),
        ("Errors", str(errors)),
        ("Avg steps", f"{avg_steps:.1f}"),
    ]
    metric_w = max(len("Metric"), *(len(r[0]) for r in rows))
    value_w = max(len("Value"), *(len(r[1]) for r in rows))
    print(f"{'Metric':<{metric_w}}  Value")
    print(f"{'-' * metric_w}  {'-' * value_w}")
    for metric, value in rows:
        print(f"{metric:<{metric_w}}  {value}")

    if error_details:
        print("\nError details:")
        for detail in error_details:
            print(f"  - {detail}")

    return 0 if errors == 0 else 1


def run_play(args: argparse.Namespace) -> int:
    from ptcg.console import PlayConfig, RichTerminal, run_interactive

    config = PlayConfig(
        deck=args.deck,
        opponent_deck=args.opponent_deck,
        opponent_policy=args.opponent_policy,
        seed=args.seed,
        max_steps=args.max_steps,
        record=args.record,
        verbose=args.verbose,
    )
    result = run_interactive(config, RichTerminal())
    return result.exit_code


def main(argv: Sequence[str] | None = None) -> int:
    argv_list = list(sys.argv[1:]) if argv is None else list(argv)

    if argv_list and argv_list[0] == "play":
        return run_play(build_play_parser().parse_args(argv_list[1:]))

    if argv_list and argv_list[0] in ("run", "cards", "decks", "bench"):
        parser = build_subcommand_parser()
        args = parser.parse_args(argv_list)
        handlers = {
            "run": run,
            "cards": cards,
            "decks": decks,
            "bench": bench,
        }
        return handlers[args.command](args)

    parser = build_parser()
    args = parser.parse_args(argv_list)
    return run(args)
