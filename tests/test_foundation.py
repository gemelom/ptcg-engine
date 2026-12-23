from unittest.mock import MagicMock

import pytest

from ptcg.core.ability import PassiveAbility
from ptcg.core.ability_handler import (
    _has_passive_ability,
    trigger_passive_ability,
    trigger_retreat_abilities,
)
from ptcg.core.action import AttackAction, RetreatAction, UseItemAction, UseSupporterAction
from ptcg.core.card import StadiumCard
from ptcg.core.card_registry import registry
from ptcg.core.deck import Deck
from ptcg.core.enums import (
    AbilityTrigger,
    AbilityType,
    CardTag,
    CardType,
    EnergyType,
    PlayerId,
    SuperType,
    TrainerType,
)
from ptcg.core.reducer import reduce_attack_action, reduce_retreat_action
from ptcg.utils.deck_validation import get_available_decks, validate_deck
from ptcg.utils.load_deck import load_deck
from ptcg.utils.utils import (
    check_energy,
    get_effective_retreat_cost,
    is_tools_suppressed,
    next_turn,
)
from tests.helpers.cards import make_card
from tests.helpers.generator_driver import drive_choices
from tests.helpers.state_builder import PlayerZones, make_state


class _MockToolSuppressingStadium(StadiumCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "TST"
        self.number = "001"
        self.id = "TST-001"
        self.name = "Jamming Tower Mock"
        self.cardType = CardType.NONE
        self.text = "Pokémon Tools attached to each Pokémon have no effect."
        self.suppresses_tools = True

    def get_actions(self, state):
        return []


# =============================================================================
# 1. Passive Ability Handler (list & single instance) + Tool Suppression
# =============================================================================


def test_passive_ability_supports_both_list_and_single_instance():
    state = make_state()
    ability = PassiveAbility(
        {
            "name": "Test Passive",
            "abilityType": AbilityType.PASSIVE_ABILITY,
            "abilityTrigger": AbilityTrigger.ATTACKED,
            "onceUsedPerTurn": False,
            "text": "Test",
        }
    )

    card_single = MagicMock()
    card_single.name = "SingleCard"
    card_single.ability = ability
    card_single.trainerType = None

    card_list = MagicMock()
    card_list.name = "ListCard"
    card_list.ability = [ability]
    card_list.trainerType = None

    assert _has_passive_ability(card_single, AbilityTrigger.ATTACKED) is True
    assert _has_passive_ability(card_list, AbilityTrigger.ATTACKED) is True
    assert _has_passive_ability(card_list, AbilityTrigger.ATTACKING) is False

    action = MagicMock()
    trigger_passive_ability(card_single, action, state, AbilityTrigger.ATTACKED)
    trigger_passive_ability(card_list, action, state, AbilityTrigger.ATTACKED)

    card_single.use_ability.assert_called_once_with(action, state)
    card_list.use_ability.assert_called_once_with(action, state)
    assert state.auto_events == [
        "Passive ability triggered: SingleCard's Test Passive.",
        "Passive ability triggered: ListCard's Test Passive.",
    ]


def test_defiance_band_fires_during_attack_and_is_suppressed_by_stadium():
    attacker = make_card("PAF-007")  # Charmander: Steady Firebreathing 30
    attacker.energy = [CardType.FIRE, CardType.FIRE]
    band = make_card("SVI-169")
    band.hasAttached = True
    band.attachedTo = [attacker]
    attacker.attachment = [band]

    defender = make_card("PAF-054")  # 330 HP
    state = make_state(
        PlayerZones(
            left=[make_card("SVE-002")],
            prize=[make_card("SVE-002"), make_card("SVE-002")],
            active=[attacker],
        ),
        PlayerZones(
            left=[make_card("SVE-004")],
            prize=[make_card("SVE-004")],
            active=[defender],
        ),
    )

    attack_action = AttackAction(PlayerId.PLAYER1, attacker, attacker.attacks[1], defender)
    list(reduce_attack_action(attack_action, state, auto_end_turn=False))
    assert defender.hp == 270  # 330 - (30 + 30)

    # Now suppress tools via stadium; Defiance Band should NOT trigger
    attacker2 = make_card("PAF-007")
    attacker2.energy = [CardType.FIRE, CardType.FIRE]
    band2 = make_card("SVI-169")
    band2.hasAttached = True
    band2.attachedTo = [attacker2]
    attacker2.attachment = [band2]
    defender2 = make_card("PAF-054")

    state2 = make_state(
        PlayerZones(
            left=[make_card("SVE-002")],
            prize=[make_card("SVE-002"), make_card("SVE-002")],
            active=[attacker2],
        ),
        PlayerZones(
            left=[make_card("SVE-004")],
            prize=[make_card("SVE-004")],
            active=[defender2],
        ),
    )
    state2.stadium = [_MockToolSuppressingStadium()]
    assert is_tools_suppressed(state2) is True

    attack_action2 = AttackAction(PlayerId.PLAYER1, attacker2, attacker2.attacks[1], defender2)
    list(reduce_attack_action(attack_action2, state2, auto_end_turn=False))
    assert defender2.hp == 300  # 330 - 30 (no +30 from Defiance Band)


def test_rigid_band_fires_during_attack_and_is_suppressed_by_stadium():
    attacker = make_card("PAF-008")  # Charmeleon: Combustion 50
    attacker.energy = [CardType.FIRE, CardType.FIRE]
    defender = make_card("MEW-017")  # Pidgeotto Stage 1, 80 HP
    rigid_band = make_card("MEW-165")
    rigid_band.hasAttached = True
    rigid_band.attachedTo = [defender]
    defender.attachment = [rigid_band]

    state = make_state(
        PlayerZones(left=[make_card("SVE-002")], prize=[make_card("SVE-002")], active=[attacker]),
        PlayerZones(left=[make_card("SVE-004")], prize=[make_card("SVE-004")], active=[defender]),
    )

    action = AttackAction(PlayerId.PLAYER1, attacker, attacker.attacks[0], defender)
    list(reduce_attack_action(action, state, auto_end_turn=False))
    assert defender.hp == 60  # 80 - (50 - 30)

    # With tool-suppressing stadium, Rigid Band does not reduce damage
    attacker2 = make_card("PAF-008")
    attacker2.energy = [CardType.FIRE, CardType.FIRE]
    defender2 = make_card("MEW-017")
    rigid_band2 = make_card("MEW-165")
    rigid_band2.hasAttached = True
    rigid_band2.attachedTo = [defender2]
    defender2.attachment = [rigid_band2]

    state2 = make_state(
        PlayerZones(left=[make_card("SVE-002")], prize=[make_card("SVE-002")], active=[attacker2]),
        PlayerZones(left=[make_card("SVE-004")], prize=[make_card("SVE-004")], active=[defender2]),
    )
    state2.stadium = [_MockToolSuppressingStadium()]

    action2 = AttackAction(PlayerId.PLAYER1, attacker2, attacker2.attacks[0], defender2)
    list(reduce_attack_action(action2, state2, auto_end_turn=False))
    assert defender2.hp == 30  # 80 - 50


def test_bidoof_active_still_takes_damage_while_benched_bidoof_blocks():
    attacker = make_card("PAF-007")  # Steady Firebreathing: 30 damage
    attacker.energy = [CardType.FIRE, CardType.FIRE]
    bidoof = make_card("CRZ-111")  # 60 HP
    state = make_state(
        PlayerZones(left=[make_card("SVE-002")], prize=[make_card("SVE-002")], active=[attacker]),
        PlayerZones(left=[make_card("SVE-004")], prize=[make_card("SVE-004")], active=[bidoof]),
    )

    action = AttackAction(PlayerId.PLAYER1, attacker, attacker.attacks[1], bidoof)
    list(reduce_attack_action(action, state, auto_end_turn=False))
    assert bidoof.hp == 30  # Active Bidoof takes full 30 damage


def test_tool_suppression_blocks_retreat_tool_and_attached_tool_actions():
    active = make_card("PAF-008")  # retreat cost 2
    bench = make_card("PAF-007")
    rescue_board = make_card("TEF-159")
    rescue_board.hasAttached = True
    rescue_board.attachedTo = [active]
    rescue_board._base_retreat_len = 2
    active.attachment = [rescue_board]

    state = make_state(PlayerZones(active=[active], bench=[bench]))
    state.stadium = [_MockToolSuppressingStadium()]

    trigger_retreat_abilities(RetreatAction(PlayerId.PLAYER1, state.player1, active), state)
    assert len(active.retreat) == 2  # Rescue Board did not reduce retreat cost

    # Attached Forest Seal Stone should not expose its VSTAR action when tools are suppressed
    v_mon = make_card("BRS-040")  # Lumineon V
    seal = make_card("SIT-156")
    seal.hasAttached = True
    seal.attachedTo = [v_mon]
    v_mon.attachment = [seal]
    state2 = make_state(
        PlayerZones(left=[make_card("SVE-002")], active=[v_mon]),
        PlayerZones(active=[make_card("PAF-054")]),
    )
    state2.player1.firstTurn = False
    state2.player1.onceUsedGame[CardTag.VSTAR] = False

    unsuppressed_actions = state2.player1.get_actions(state2)
    assert any(getattr(a, "source", None) is seal for a in unsuppressed_actions)

    state2.stadium = [_MockToolSuppressingStadium()]
    suppressed_actions = state2.player1.get_actions(state2)
    assert not any(getattr(a, "source", None) is seal for a in suppressed_actions)


# =============================================================================
# 2. Item Lock & Free Basic Retreat Hooks
# =============================================================================


def test_item_lock_blocks_items_in_hand_only_and_resets_next_turn():
    nest_ball = make_card("PAF-084")  # Item
    iono = make_card("PAF-080")  # Supporter
    state = make_state(
        PlayerZones(
            hand=[nest_ball, iono],
            left=[make_card("PAF-007"), make_card("SVE-002")],
            prize=[make_card("SVE-002")],
            active=[make_card("PAF-007")],
        ),
        PlayerZones(
            left=[make_card("SVE-004")],
            prize=[make_card("SVE-004")],
            active=[make_card("PAF-054")],
        ),
    )
    state.player1.firstTurn = False

    # Normal turn: both Item and Supporter are playable
    normal_actions = state.player1.get_actions(state)
    assert any(isinstance(a, UseItemAction) for a in normal_actions)
    assert any(isinstance(a, UseSupporterAction) for a in normal_actions)

    # Item-locked: Items skipped, Supporters still playable
    state.player1.itemLockedTurn = True
    locked_actions = state.player1.get_actions(state)
    assert not any(isinstance(a, UseItemAction) for a in locked_actions)
    assert any(isinstance(a, UseSupporterAction) for a in locked_actions)

    # Next turn resets itemLockedTurn
    next_turn(state)
    assert state.player1.itemLockedTurn is False


def test_effective_retreat_cost_free_basic_retreat_and_suppression():
    active_basic = make_card("LOR-143")  # Snorlax: Basic, retreat cost 4
    bench_helper = make_card("PAF-007")
    bench_helper.grants_free_basic_retreat = True

    state = make_state(
        PlayerZones(active=[active_basic], bench=[bench_helper]),
        PlayerZones(active=[make_card("PAF-054")]),
    )
    state.player1.firstTurn = False

    assert get_effective_retreat_cost(active_basic, state) == []
    assert any(isinstance(a, RetreatAction) for a in state.player1.get_actions(state))

    # Execute retreat with 0 energy attached
    retreat_action = next(
        a for a in state.player1.get_actions(state) if isinstance(a, RetreatAction)
    )
    drive_choices(
        reduce_retreat_action(retreat_action, state),
        [lambda _info: [bench_helper]],
    )
    assert state.player1.active == [bench_helper]
    assert state.player1.bench == [active_basic]

    # Stage 1 Pokemon does NOT get free basic retreat
    stage1 = make_card("PAF-008")  # Charmeleon: Stage 1, retreat cost 2
    state_stage1 = make_state(
        PlayerZones(active=[stage1], bench=[bench_helper]),
        PlayerZones(active=[make_card("PAF-054")]),
    )
    assert len(get_effective_retreat_cost(stage1, state_stage1)) == 2

    # When grants_free_basic_retreat Pokemon is ACTIVE and opponent has Flutter Mane Active,
    # its ability is suppressed so retreat cost is NOT free!
    active_granter = make_card("LOR-143")  # Basic, retreat 4
    active_granter.grants_free_basic_retreat = True
    flutter_mane = make_card("PRE-043")  # Midnight Fluttering suppresses opp active abilities
    state_suppressed = make_state(
        PlayerZones(active=[active_granter], bench=[make_card("PAF-007")]),
        PlayerZones(active=[flutter_mane]),
    )
    assert len(get_effective_retreat_cost(active_granter, state_suppressed)) == 4

    # When grants_free_basic_retreat Pokemon is on BENCH, Flutter Mane does NOT suppress it
    state_bench_granter = make_state(
        PlayerZones(active=[make_card("LOR-143")], bench=[bench_helper]),
        PlayerZones(active=[flutter_mane]),
    )
    assert (
        get_effective_retreat_cost(state_bench_granter.player1.active[0], state_bench_granter) == []
    )


# =============================================================================
# 3. CardRegistry: get_by_name, resolve, search
# =============================================================================


def test_registry_get_by_name():
    charmanders = registry.get_by_name("charmander")
    ids = [cls().id for cls in charmanders]
    assert "OBF-026" in ids
    assert "PAF-007" in ids
    assert registry.get_by_name("No Such Card") == []


def test_registry_resolve_exact_energy_and_trainer_reprints():
    # Exact match returns None alias note
    cls, note = registry.resolve("PAF", "54", "Charizard ex")
    assert cls is not None and cls().id == "PAF-054"
    assert note is None

    # Basic Energy alias resolution
    cls, note = registry.resolve("Energy", "10", "Basic {R} Energy")
    assert cls is not None and cls().id == "SVE-002"
    assert note is not None

    cls, note = registry.resolve("SVE", "13", "Basic {P} Energy")
    assert cls is not None and cls().id == "SVE-005"
    assert note is not None

    cls, note = registry.resolve("MEE", "7", "Darkness Energy")
    assert cls is not None and cls().id == "SVE-007"
    assert note is not None

    # Same-name Trainer reprint fallback (including curly apostrophe)
    cls, note = registry.resolve("SVI", "196", "Ultra Ball")
    assert cls is not None and cls().id == "PAF-091"
    assert note is not None

    cls, note = registry.resolve("PAL", "172", "Boss\u2019s Orders")
    assert cls is not None and cls().id == "PAL-265"
    assert note is not None

    # Pokemon with different set/number should NOT fall back by name
    cls, note = registry.resolve("SVI", "999", "Charmander")
    assert cls is None and note is None


def test_registry_search_filters():
    paf_items = registry.search(set_name="paf", supertype="trainer", trainer_type=TrainerType.ITEM)
    paf_item_ids = {cls().id for cls in paf_items}
    assert {"PAF-084", "PAF-089", "PAF-091"}.issubset(paf_item_ids)

    basic_energies = registry.search(supertype=SuperType.ENERGY, energy_type="basic")
    assert all(cls().energyType == EnergyType.BASIC for cls in basic_energies)
    assert len(basic_energies) >= 5

    charizards = registry.search(query="charizard")
    charizard_ids = {cls().id for cls in charizards}
    assert {"PAF-054", "CRZ-020", "VIV-025"}.issubset(charizard_ids)

    by_id_query = registry.search(query="VIV-025")
    assert [cls().id for cls in by_id_query] == ["VIV-025"]

    assert registry.search(supertype="INVALID_ENUM") == []


# =============================================================================
# 4. load_deck, Deck.validate / is_valid, and Card Pool Cleanup
# =============================================================================


def test_load_deck_ptcgl_format_reprints_and_energy_aliases():
    lines = [
        "Pokémon: 4",
        "4 Charmander PAF 7",
        "",
        "Trainer: 6",
        "4 Ultra Ball SVI 196",
        "2 Iono PAL 185",
        "",
        "Energy: 15",
        "7 Basic {R} Energy Energy 10",
        "8 Psychic Energy SVE 5",
        "",
        "Total Cards: 25",
    ]
    deck = load_deck(lines)
    assert len(deck.cards) == 25
    assert sum(1 for c in deck.cards if c.id == "PAF-007") == 4
    assert sum(1 for c in deck.cards if c.id == "PAF-091") == 4
    assert sum(1 for c in deck.cards if c.id == "PAF-080") == 2
    assert sum(1 for c in deck.cards if c.id == "SVE-002") == 7
    assert sum(1 for c in deck.cards if c.id == "SVE-005") == 8


def test_load_deck_collects_all_missing_cards_in_single_error():
    lines = [
        "4 Charmander PAF 7",
        "2 Fake Mon One XXX 1",
        "1 Fake Trainer Two YYY 2",
        "3 Another Missing ZZZ 99",
    ]
    with pytest.raises(ValueError) as exc_info:
        load_deck(lines)

    message = str(exc_info.value)
    assert "3 error(s)" in message
    assert "Fake Mon One" in message
    assert "Fake Trainer Two" in message
    assert "Another Missing" in message


def test_deck_validate_checks_all_rules():
    # Valid 60-card deck: 4 Charmander + 56 Basic Fire Energy
    valid_cards = [make_card("PAF-007") for _ in range(4)] + [
        make_card("SVE-002") for _ in range(56)
    ]
    valid_deck = Deck(valid_cards)
    assert valid_deck.validation_errors() == []
    valid_deck.validate()
    assert valid_deck.is_valid() is True

    # Invalid count (59 cards)
    short_deck = Deck(valid_cards[:-1])
    assert any("60 cards" in e for e in short_deck.validation_errors())
    assert short_deck.is_valid() is False

    # Missing Basic Pokemon
    no_basic = Deck([make_card("SVE-002") for _ in range(60)])
    assert any("Basic Pokemon" in e for e in no_basic.validation_errors())

    # More than 4 copies of non-Basic Energy card (5 Charmanders)
    too_many = Deck(
        [make_card("PAF-007") for _ in range(5)] + [make_card("SVE-002") for _ in range(55)]
    )
    assert any("Charmander" in e and "at most 4" in e for e in too_many.validation_errors())

    # More than 1 ACE SPEC
    two_ace = Deck(
        [make_card("PAF-007"), make_card("TEF-157"), make_card("TWM-163")]
        + [make_card("SVE-002") for _ in range(57)]
    )
    assert any("ACE SPEC" in e for e in two_ace.validation_errors())

    # More than 1 Radiant
    two_radiant = Deck(
        [make_card("CRZ-020"), make_card("ASR-046")] + [make_card("SVE-002") for _ in range(58)]
    )
    assert any("Radiant" in e for e in two_radiant.validation_errors())


def test_card_pool_cleanup_and_deck_aliases():
    # SVI-165 is properly implemented as Flamigo and MEW-165 is Rigid Band
    svi_165 = registry.get("SVI-165")
    assert svi_165 is not None
    assert svi_165().name == "Flamigo"
    assert registry.get("MEW-165") is not None

    # gardevoir_ex is listed in available decks; gardevori_ex alias resolves cleanly
    available = get_available_decks()
    assert "gardevoir_ex" in available
    assert "gardevori_ex" not in available
    assert validate_deck("gardevoir_ex") == "gardevoir_ex"
    assert validate_deck("gardevori_ex") == "gardevoir_ex"


def test_check_energy_mixed_types_and_colorless_order_independent():
    # Higher enum value extra energy (LIGHTNING=8 > WATER=7) must still satisfy COLORLESS
    cost = [CardType.WATER, CardType.COLORLESS]
    energy = [CardType.WATER, CardType.LIGHTNING]
    assert check_energy(cost, energy)
    # Input lists should not be mutated in place
    assert cost == [CardType.WATER, CardType.COLORLESS]
    assert energy == [CardType.WATER, CardType.LIGHTNING]

    assert check_energy(
        [CardType.WATER, CardType.WATER, CardType.COLORLESS],
        [CardType.FIRE, CardType.WATER, CardType.WATER],
    )
    assert not check_energy(
        [CardType.WATER, CardType.WATER, CardType.COLORLESS],
        [CardType.WATER, CardType.LIGHTNING, CardType.FIRE],
    )
    # Double Turbo Energy provides [COLORLESS, COLORLESS]
    dte = make_card("BRS-151")
    assert check_energy(
        [CardType.WATER, CardType.COLORLESS, CardType.COLORLESS],
        [CardType.WATER, *dte.provides],
    )
    assert not check_energy(
        [CardType.WATER, CardType.WATER, CardType.COLORLESS],
        [CardType.WATER, *dte.provides],
    )
    # CardType.ANY wildcard satisfies colored or Colorless costs
    assert check_energy([CardType.FIRE, CardType.PSYCHIC], [CardType.FIRE, CardType.ANY])
    assert check_energy([CardType.FIRE, CardType.COLORLESS], [CardType.ANY, CardType.ANY])
    assert check_energy([], [])
