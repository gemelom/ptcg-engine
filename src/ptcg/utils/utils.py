from __future__ import annotations

import random
from collections import Counter
from typing import TYPE_CHECKING, cast

from ptcg.core.ability import ActiveAbility
from ptcg.core.card import Card, EnergyCard, PokemonCard
from ptcg.core.enums import (
    ActionType,
    CardPosition,
    CardType,
    Coin,
    PlayerId,
    PokemonPosition,
    Stage,
    SuperType,
)
from ptcg.core.exceptions import GameTermination

if TYPE_CHECKING:
    from ptcg.core.action import Action
    from ptcg.core.player import Player
    from ptcg.core.state import State


def flip_coin(state: State | None = None) -> Coin:
    rng = state.rng if state is not None and state.rng is not None else random
    if rng.randint(0, 1) == 0:
        result = Coin.HEAD
    else:
        result = Coin.TAIL
    if state is not None:
        side = "HEADS" if result == Coin.HEAD else "TAILS"
        state.auto_events.append(f"Coin flip: {side}.")
    return result


def shuffle_cards(cards: list[Card], state: State | None = None) -> None:
    rng = state.rng if state is not None and state.rng is not None else random
    rng.shuffle(cards)
    for idx, card in enumerate(cards):
        card.index = idx + 1


def move_cards(
    cards: Card | list[Card] | tuple[Card, ...],
    source_pos: tuple[PlayerId, CardPosition] | tuple[PlayerId, CardPosition, int],
    target_pos: tuple[PlayerId, CardPosition] | tuple[PlayerId, CardPosition, int],
    state: State,
) -> None:
    """
    move cards among hand/left/prize/discard
    cards are appended to the end of target list in this way
    """
    source = cast(list[Card], state.get_area(source_pos))
    target = cast(list[Card], state.get_area(target_pos))
    if isinstance(cards, (list, tuple)):
        c_cards = list(cards)
        for card in c_cards:
            source.remove(card)
        for card in c_cards:
            card.cardPosition = target_pos[1]
            if isinstance(card, PokemonCard):
                if target_pos[1] == CardPosition.ACTIVE:
                    card.position = PokemonPosition.ACTIVE
                elif target_pos[1] == CardPosition.BENCH:
                    card.position = PokemonPosition.BENCH
        target.extend(c_cards)
    else:
        # print("move_cards", cards)
        source.remove(cards)
        cards.cardPosition = target_pos[1]
        if isinstance(cards, PokemonCard):
            if target_pos[1] == CardPosition.ACTIVE:
                cards.position = PokemonPosition.ACTIVE
            elif target_pos[1] == CardPosition.BENCH:
                cards.position = PokemonPosition.BENCH
        target.append(cards)  # type: ignore[union-attr]

    for idx, card in enumerate(source):
        card.index = idx + 1
    for idx, card in enumerate(target):
        card.index = idx + 1


def move_pokemon(player: Player, pokemon: PokemonCard | list[PokemonCard]) -> None:
    """
    move pokemon between bench and target
    """
    pokemon_card: PokemonCard = (
        cast(list[PokemonCard], pokemon)[0] if isinstance(pokemon, list) else pokemon
    )

    try:
        if pokemon_card.position == PokemonPosition.ACTIVE:
            player.active.remove(pokemon_card)
            player.bench.append(pokemon_card)
            pokemon_card.position = PokemonPosition.BENCH
            pokemon_card.cardPosition = CardPosition.BENCH
        elif pokemon_card.position == PokemonPosition.BENCH:
            player.bench.remove(pokemon_card)
            player.active.append(pokemon_card)
            pokemon_card.position = PokemonPosition.ACTIVE
            pokemon_card.cardPosition = CardPosition.ACTIVE

            for idx, card in enumerate(player.active):
                card.index = idx + 1
            for idx, benched_card in enumerate(player.bench):
                benched_card.index = idx + 1
    except Exception as exc:
        raise ValueError(
            f"Failed to move pokemon {pokemon_card} from position {pokemon_card.position}"
        ) from exc


def switch_pokemon(pokemon1: PokemonCard, pokemon2: PokemonCard, player: Player) -> None:
    """
    Switch pokemon between active and bench
    """
    assert pokemon1.cardPosition != pokemon2.cardPosition

    def swap_pos() -> None:
        tmp_pos, tmp_card_pos, tmp_idx = pokemon1.position, pokemon1.cardPosition, pokemon1.index
        pokemon1.position, pokemon1.cardPosition, pokemon1.index = (
            pokemon2.position,
            pokemon2.cardPosition,
            pokemon2.index,
        )
        pokemon2.position, pokemon2.cardPosition, pokemon2.index = tmp_pos, tmp_card_pos, tmp_idx

    try:
        if (
            pokemon1.cardPosition == CardPosition.ACTIVE
            and pokemon2.cardPosition == CardPosition.BENCH
        ):
            player.active[pokemon1.index - 1], player.bench[pokemon2.index - 1] = pokemon2, pokemon1
            swap_pos()
        else:
            player.active[pokemon2.index - 1], player.bench[pokemon1.index - 1] = pokemon1, pokemon2
            swap_pos()
    except Exception as exc:
        raise RuntimeError(
            "Failed to switch pokemon "
            f"{pokemon1.cardPosition}:{pokemon1.index} and "
            f"{pokemon2.cardPosition}:{pokemon2.index}"
        ) from exc


def discard_pokemon(player: Player, pokemon: PokemonCard | list[PokemonCard]) -> None:
    """
    discard pokemon and all its attachment to discard
    """
    pokemon_card: PokemonCard = (
        cast(list[PokemonCard], pokemon)[0] if isinstance(pokemon, list) else pokemon
    )

    try:
        if pokemon_card.position == PokemonPosition.ACTIVE:
            player.active.remove(pokemon_card)
        elif pokemon_card.position == PokemonPosition.BENCH:
            player.bench.remove(pokemon_card)
            for idx, card in enumerate(player.bench):
                card.index = idx + 1
    except Exception as exc:
        raise ValueError(f"Failed to discard pokemon {pokemon_card}") from exc

    for attached_card in pokemon_card.attachment:
        item = type(attached_card)()
        item.cardPosition = CardPosition.DISCARD
        player.discard.append(item)

    if hasattr(pokemon_card, "evolved"):
        for evolved_card in pokemon_card.evolved:
            item = type(evolved_card)()
            item.cardPosition = CardPosition.DISCARD
            player.discard.append(item)

    item = type(pokemon_card)()
    item.cardPosition = CardPosition.DISCARD
    player.discard.append(item)

    for idx, discarded_card in enumerate(player.discard):
        discarded_card.index = idx + 1


def discard_card(player: Player, card: Card) -> None:
    item = type(card)()
    item.cardPosition = CardPosition.DISCARD
    item.index = len(player.discard) + 1
    player.discard.append(item)


def check_energy(cost: list[CardType], energy: list[CardType]) -> bool:
    """Check whether attached ``energy`` satisfies an attack or retreat ``cost``.

    Matches specific typed energy requirements first (using ``CardType.ANY`` as a
    wildcard if present), then checks that the remaining energy count covers all
    ``CardType.COLORLESS`` requirements. Does not mutate ``cost`` or ``energy``.
    """
    available = Counter(energy)
    wildcards = available.pop(CardType.ANY, 0)
    colorless_needed = 0

    for req in cost:
        if req == CardType.COLORLESS:
            colorless_needed += 1
        elif available[req] > 0:
            available[req] -= 1
        elif wildcards > 0:
            wildcards -= 1
        else:
            return False

    remaining = sum(available.values()) + wildcards
    return remaining >= colorless_needed


def check_evolve(evolved_card: PokemonCard, state: State) -> list[PokemonCard]:
    can_evolve: list[PokemonCard] = []
    for pokemon in current_all_pokemon(state):
        if pokemon.name == evolved_card.evolveFrom[0] and not pokemon.firstTurnPlayed:
            can_evolve.append(pokemon)

    return can_evolve


def judge_termination(state: State) -> tuple[bool, PlayerId | None]:
    """
    Judge whether the game ends

    Returns:
        terminated (bool): true if game terminated
        winner (PlayerId): winner playerId
    """
    terminated = False
    winner: PlayerId | None = None
    player1, player2 = state.player1, state.player2
    if state.termination_reason == "deck_out" and state.termination_loser is not None:
        terminated = True
        winner = player2.id if state.termination_loser == player1.id else player1.id
    elif len(player1.prize) == 0 or len(player2.active) + len(player2.bench) == 0:
        terminated = True
        winner = player1.id
    elif len(player2.prize) == 0 or len(player1.active) + len(player1.bench) == 0:
        terminated = True
        winner = player2.id
    return terminated, winner


def next_turn(state: State) -> None:
    state.turn_number += 1
    player = current_player(state)

    # Extract current player's actions from this turn before switching.
    # These will become "opponent's last turn actions" for the next player.
    # Reactive ChooseCardActions from the opponent (e.g. bench replacement after KO)
    # may appear at the tail of actions_buffer after the current player's last action.
    # We skip those trailing opponent ChooseCardActions before collecting.
    current_turn_actions: list[Action] = []
    found_current_player = False
    for action in reversed(state.actions_buffer):
        if action.playerId == player.id:
            found_current_player = True
            current_turn_actions.append(action)
        elif not found_current_player and action.actionType == ActionType.CHOOSE_CARD_ACTION:
            # Skip opponent's reactive card selections at the tail (e.g. bench replacement)
            continue
        else:
            break
    state.last_turn_opponent_actions = list(reversed(current_turn_actions))
    state.turn_just_switched = True

    # Reset statistics at end of turn
    player.reset_turn_stats()

    # reset all pokemons' states
    for pokemon in current_all_pokemon(state):
        # Call reset_turn_stats method if it exists
        if hasattr(pokemon, "reset_turn_stats") and callable(pokemon.reset_turn_stats):
            pokemon.reset_turn_stats()  # type: ignore[union-attr]

        # reset active ability usability
        if hasattr(pokemon, "abilityUsed") and isinstance(pokemon.ability[0], ActiveAbility):
            pokemon.abilityUsed = False  # type: ignore[union-attr]
        # reset first turn played state
        if pokemon.firstTurnPlayed:
            pokemon.firstTurnPlayed = False
        # reset attack restriction for cards like Miraidon ex
        if hasattr(pokemon, "useAttackLastTurn"):
            pokemon.useAttackLastTurn = False  # type: ignore[union-attr]

    # reset player states
    for key in player.onceUsedTurn:
        player.onceUsedTurn[key] = False
    if player.firstTurn:
        player.firstTurn = False

    # pokemon dead last turn
    player.hasPokemonDead = False

    # Change turn and draw one card. An empty deck loses only when the player
    # must draw at the start of their turn, not when an effect empties it.
    # Source: Pokemon TCG Rulebook, Turn Actions and deck-out FAQ.
    # https://www.pokemon.com/static-assets/content-assets/cms2/pdf/trading-card-game/rulebook/par_rulebook_en.pdf
    done, _ = judge_termination(state)
    if done:  # can't draw card if game ends
        return

    if state.turn == state.player1.id:
        state.turn = state.player2.id
        next_player = state.player2
        new_player_name = "PLAYER2"
    else:
        state.turn = state.player1.id
        next_player = state.player1
        new_player_name = "PLAYER1"

    if not next_player.left:
        state.termination_reason = "deck_out"
        state.termination_loser = next_player.id
        state.auto_events.append(
            f"{new_player_name} could not draw at the start of the turn and lost."
        )
        raise GameTermination

    move_cards(
        next_player.left[0],
        (next_player.id, CardPosition.LEFT),
        (next_player.id, CardPosition.HAND),
        state,
    )
    state.auto_events.append(f"Turn switched to {new_player_name}. 1 card drawn from deck to hand.")
    state.end_turn = True


def auto_end_turn(state: State) -> None:
    """
    automatically end turn after attack (if reduce_attack_action is not called) or ability
    """
    next_turn(state)


def opponent_active(state: State) -> list[PokemonCard]:
    """
    get opponent's active pokemon
    """
    if state.turn == state.player1.id:
        return state.player2.active
    else:
        return state.player1.active


def opponent_bench(state: State) -> list[PokemonCard]:
    """
    get opponent's bench pokemon
    """
    if state.turn == state.player1.id:
        return state.player2.bench
    else:
        return state.player1.bench


def opponent_all_pokemon(state: State) -> list[PokemonCard]:
    """
    get opponent's active pokemon + bench pokemon
    """
    if state.turn == state.player1.id:
        return state.player2.active + state.player2.bench
    else:
        return state.player1.active + state.player1.bench


def is_active_ability_suppressed(player: Player, state: State) -> bool:
    """Check if a player's active Pokémon's abilities are suppressed.

    Returns True if the opponent has a Pokémon in the Active Spot whose
    ability has suppresses_opponent_active_abilities set to True
    (e.g., Flutter Mane's Midnight Fluttering).
    """
    opponent = state.player1 if player == state.player2 else state.player2
    for pokemon in opponent.active:
        if hasattr(pokemon, "ability") and pokemon.ability:
            for ab in pokemon.ability:
                if getattr(ab, "suppresses_opponent_active_abilities", False):
                    return True
    return False


def is_tools_suppressed(state: State) -> bool:
    """Return True if any active stadium suppresses Pokémon Tools (e.g., Jamming Tower)."""
    return any(getattr(stadium, "suppresses_tools", False) for stadium in state.stadium)


def get_effective_retreat_cost(pokemon: PokemonCard, state: State) -> list[CardType]:
    """Return the effective retreat cost for a Pokémon, accounting for field effects.

    Returns ``[]`` if ``pokemon`` is a Basic Pokémon and its owning player has any
    active or benched Pokémon with ``grants_free_basic_retreat`` enabled whose
    ability is not suppressed (e.g., Latias ex's Skyliner). Otherwise returns
    ``list(pokemon.retreat)``.
    """
    if getattr(pokemon, "stage", None) == Stage.BASIC:
        owner: Player | None = None
        if pokemon in state.player1.active or pokemon in state.player1.bench:
            owner = state.player1
        elif pokemon in state.player2.active or pokemon in state.player2.bench:
            owner = state.player2
        else:
            owner = current_player(state)

        active_suppressed = is_active_ability_suppressed(owner, state)
        for field_pokemon in owner.active + owner.bench:
            if not getattr(field_pokemon, "grants_free_basic_retreat", False):
                continue
            if field_pokemon in owner.active and active_suppressed:
                continue
            return []

    return list(pokemon.retreat)


def current_active(state: State) -> list[PokemonCard]:
    """
    get my active pokemon
    """
    if state.turn == state.player1.id:
        return state.player1.active
    else:
        return state.player2.active


def current_bench(state: State) -> list[PokemonCard]:
    """
    get my bench pokemon
    """
    if state.turn == state.player1.id:
        return state.player1.bench
    else:
        return state.player2.bench


def current_all_pokemon(state: State) -> list[PokemonCard]:
    """
    get my active pokemon + bench pokemon
    """
    if state.turn == state.player1.id:
        return state.player1.active + state.player1.bench
    else:
        return state.player2.active + state.player2.bench


def current_player(state: State) -> Player:
    """
    get whose turn now
    """
    if state.turn == PlayerId.PLAYER1:
        return state.player1
    else:
        return state.player2


def opponent_player(state: State) -> Player:
    """
    get who play againt now
    """
    if state.turn == PlayerId.PLAYER1:
        return state.player2
    else:
        return state.player1


def can_attach_energy(state: State) -> bool:
    return not current_player(state).energyPlayedTurn


def can_attach_tool(pokemon: PokemonCard) -> bool:
    return bool(
        hasattr(pokemon, "attachment")
        and all(card.superType != SuperType.TRAINER for card in pokemon.attachment)
    )


def retreat_combinations(energy: list[EnergyCard], retreat_cnt: int) -> list[list[EnergyCard]]:
    """
    get discard energy combinations for retreat
    """

    def check_combo(combo: list[EnergyCard]) -> bool:
        all_provides = 0
        for card in combo:
            all_provides += len(card.provides)
        if all_provides < retreat_cnt:
            return False
        for card in combo:
            if all_provides - len(card.provides) >= retreat_cnt:
                return False
        return True

    all_combinations: list[list[EnergyCard]] = [[]]
    for card in energy:
        all_combinations += [cur + [card] for cur in all_combinations]

    result: list[list[EnergyCard]] = []
    for combination in all_combinations:
        if check_combo(combination):
            result.append(combination)

    return result


def get_name(cards: list[Card]) -> list[str]:
    """
    get card name in a list, especially for print_log()
    """
    name_list: list[str] = []
    for card in cards:
        if hasattr(card, "name"):
            name_list.append(card.name)
    return name_list
