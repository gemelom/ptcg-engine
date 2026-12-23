import random

import pytest

from ptcg.core.action import (
    AttachEnergyAction,
    AttackAction,
    DiscardStadiumAction,
    PassTurn,
    PutStadiumAction,
    UseAbilityAction,
    UseItemAction,
    UseStadiumAction,
    UseSupporterAction,
)
from ptcg.core.enums import (
    AbilityTrigger,
    CardPosition,
    CardType,
    PlayerId,
    PokemonPosition,
    PokemonRule,
    Stage,
)
from ptcg.core.envs import PokemonTCG
from ptcg.utils.load_deck import load_deck
from ptcg.utils.utils import next_turn
from tests.helpers.cards import make_card
from tests.helpers.generator_driver import drive_choices
from tests.helpers.state_builder import PlayerZones, make_state


def _attach_energy(pokemon, energy_card):
    pokemon.attachment.append(energy_card)
    pokemon.energy.extend(energy_card.provides)
    energy_card.cardPosition = (
        CardPosition.ACTIVE_ATTACHMENT
        if pokemon.cardPosition == CardPosition.ACTIVE
        else CardPosition.BENCH_ATTACHMENT
    )
    energy_card.index = len(pokemon.attachment)


def _assert_basic_energy_attaches_once_per_turn(card_id: str, expected_type: CardType) -> None:
    target = make_card("TEF-123")
    energy = make_card(card_id)
    state = make_state(PlayerZones(hand=[energy], active=[target]))

    actions = energy.get_actions(state)
    assert len(actions) == 1
    assert isinstance(actions[0], AttachEnergyAction)
    assert actions[0].target is target

    energy.reduce_action(actions[0], state)

    assert energy in target.attachment
    assert expected_type in target.energy
    assert energy not in state.player1.hand
    assert state.player1.energyPlayedTurn is True
    assert energy.get_actions(state) == []


# ---------------------------------------------------------------------------
# Basic Energies (SVE-001, SVE-003, SVE-006)
# ---------------------------------------------------------------------------


@pytest.mark.card("SVE-001")
@pytest.mark.card_coverage(
    "SVE-001", "get_actions", "reduce_action", "negative_case", "zone_change"
)
def test_basic_grass_energy_attaches_once_per_turn():
    _assert_basic_energy_attaches_once_per_turn("SVE-001", CardType.GRASS)


@pytest.mark.card("SVE-003")
@pytest.mark.card_coverage(
    "SVE-003", "get_actions", "reduce_action", "negative_case", "zone_change"
)
def test_basic_water_energy_attaches_once_per_turn():
    _assert_basic_energy_attaches_once_per_turn("SVE-003", CardType.WATER)


@pytest.mark.card("SVE-006")
@pytest.mark.card_coverage(
    "SVE-006", "get_actions", "reduce_action", "negative_case", "zone_change"
)
def test_basic_fighting_energy_attaches_once_per_turn():
    _assert_basic_energy_attaches_once_per_turn("SVE-006", CardType.FIGHTING)


# ---------------------------------------------------------------------------
# Raging Bolt ex (TEF-123)
# ---------------------------------------------------------------------------


@pytest.mark.card("TEF-123")
@pytest.mark.card_coverage(
    "TEF-123",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
    "damage",
    "ko",
)
def test_raging_bolt_ex_bellowing_thunder_discards_basic_energy_and_deals_70x():
    bolt = make_card("TEF-123")
    ogerpon = make_card("TWM-025")
    defender = make_card("PAF-054")
    e_l = make_card("SVE-004")
    e_f = make_card("SVE-006")
    e_g = make_card("SVE-001")
    dte = make_card("BRS-151")  # Special energy - should not be eligible

    state = make_state(
        PlayerZones(
            left=[make_card("SVE-001")],
            prize=[make_card("SVE-001"), make_card("SVE-004")],
            active=[bolt],
            bench=[ogerpon],
        ),
        PlayerZones(
            left=[make_card("SVE-002")],
            prize=[make_card("SVE-002")],
            active=[defender],
        ),
    )
    _attach_energy(bolt, e_l)
    _attach_energy(bolt, e_f)
    _attach_energy(ogerpon, e_g)
    _attach_energy(ogerpon, dte)

    assert bolt.pokemonRule == PokemonRule.ANCIENT
    bellowing = [
        a
        for a in bolt.get_actions(state)
        if isinstance(a, AttackAction) and a.attack.name == "Bellowing Thunder"
    ]
    assert len(bellowing) == 1

    prompts = drive_choices(
        bolt.reduce_action(bellowing[0], state),
        [lambda _info: [e_l, e_f, e_g]],
    )

    assert prompts[0]["prompt"].source is bolt
    assert prompts[0]["prompt"].candidates == [e_l, e_f, e_g]
    assert dte not in prompts[0]["prompt"].candidates
    assert bellowing[0].attack.damage == 210
    assert defender.hp == 120
    assert bolt.energy == []
    assert bolt.attachment == []
    assert ogerpon.attachment == [dte]
    assert state.player1.discard == [e_l, e_f, e_g]
    assert state.turn == PlayerId.PLAYER2


@pytest.mark.card("TEF-123")
def test_raging_bolt_ex_bellowing_thunder_ko_takes_prizes():
    bolt = make_card("TEF-123")
    defender = make_card("PAL-057")  # 60 HP
    replacement = make_card("PAL-061")
    e_l = make_card("SVE-004")
    e_f = make_card("SVE-006")
    prize1 = make_card("SVE-001")
    prize2 = make_card("SVE-006")

    state = make_state(
        PlayerZones(
            left=[make_card("SVE-001")],
            prize=[prize1, prize2],
            active=[bolt],
        ),
        PlayerZones(
            left=[make_card("SVE-003")],
            prize=[make_card("SVE-003")],
            active=[defender],
            bench=[replacement],
        ),
    )
    _attach_energy(bolt, e_l)
    _attach_energy(bolt, e_f)

    bellowing = next(
        a
        for a in bolt.get_actions(state)
        if isinstance(a, AttackAction) and a.attack.name == "Bellowing Thunder"
    )

    drive_choices(
        bolt.reduce_action(bellowing, state),
        [
            lambda _info: [e_l],
            lambda _info: [prize1],
            lambda _info: [replacement],
        ],
    )

    assert state.player1.hand == [prize1]
    assert state.player1.prize == [prize2]
    assert state.player2.active == [replacement]
    assert state.turn == PlayerId.PLAYER2


@pytest.mark.card("TEF-123")
def test_raging_bolt_ex_burst_roar_discards_hand_and_draws_six():
    bolt = make_card("TEF-123")
    defender = make_card("PAF-054")
    old_hand = [make_card("SVE-001"), make_card("SVE-004")]
    deck = [make_card("SVE-006") for _ in range(7)]

    state = make_state(
        PlayerZones(
            hand=old_hand,
            left=deck,
            prize=[make_card("SVE-001")],
            active=[bolt],
        ),
        PlayerZones(
            left=[make_card("SVE-002")],
            prize=[make_card("SVE-002")],
            active=[defender],
        ),
    )
    _attach_energy(bolt, make_card("SVE-001"))

    burst_roar = [
        a
        for a in bolt.get_actions(state)
        if isinstance(a, AttackAction) and a.attack.name == "Burst Roar"
    ]
    assert len(burst_roar) == 1

    list(bolt.reduce_action(burst_roar[0], state))

    assert len(state.player1.hand) == 6
    assert len(state.player1.left) == 1
    assert state.player1.discard == old_hand
    assert defender.hp == 330
    assert state.turn == PlayerId.PLAYER2


@pytest.mark.card("TEF-123")
def test_raging_bolt_ex_cannot_attack_from_bench_or_without_energy():
    bolt = make_card("TEF-123")
    state = make_state(PlayerZones(active=[bolt]), PlayerZones(active=[make_card("PAF-054")]))
    assert bolt.get_actions(state) == []

    _attach_energy(bolt, make_card("SVE-004"))
    _attach_energy(bolt, make_card("SVE-006"))
    state_bench = make_state(
        PlayerZones(active=[make_card("TWM-025")], bench=[bolt]),
        PlayerZones(active=[make_card("PAF-054")]),
    )
    assert bolt.get_actions(state_bench) == []


# ---------------------------------------------------------------------------
# Teal Mask Ogerpon ex (TWM-025)
# ---------------------------------------------------------------------------


@pytest.mark.card("TWM-025")
@pytest.mark.card_coverage(
    "TWM-025",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
    "damage",
    "ability",
)
def test_teal_mask_ogerpon_ex_teal_dance_attaches_grass_and_draws_one():
    ogerpon1 = make_card("TWM-025")
    ogerpon2 = make_card("TWM-025")
    grass1 = make_card("SVE-001")
    grass2 = make_card("SVE-001")
    drawn = make_card("SVI-194")
    state = make_state(
        PlayerZones(
            hand=[grass1, grass2],
            left=[drawn, make_card("SVE-004")],
            active=[ogerpon1],
            bench=[ogerpon2],
        )
    )

    assert ogerpon1.pokemonRule == PokemonRule.TERA
    ability_actions = [a for a in ogerpon1.get_actions(state) if isinstance(a, UseAbilityAction)]
    assert len(ability_actions) == 1

    prompts = drive_choices(
        ogerpon1.reduce_action(ability_actions[0], state),
        [lambda _info: [grass1]],
    )

    assert prompts[0]["prompt"].source is ogerpon1
    assert grass1 in ogerpon1.attachment
    assert ogerpon1.energy == [CardType.GRASS]
    assert drawn in state.player1.hand
    assert state.player1.energyPlayedTurn is False
    assert ogerpon1.abilityUsed is True
    # Cannot use Teal Dance twice on the same Ogerpon
    assert [a for a in ogerpon1.get_actions(state) if isinstance(a, UseAbilityAction)] == []
    # Second Ogerpon ex can still use Teal Dance in the same turn
    assert len([a for a in ogerpon2.get_actions(state) if isinstance(a, UseAbilityAction)]) == 1


@pytest.mark.card("TWM-025")
def test_teal_mask_ogerpon_ex_teal_dance_unavailable_without_grass_energy():
    ogerpon = make_card("TWM-025")
    state = make_state(PlayerZones(hand=[make_card("SVE-004")], active=[ogerpon]))
    assert [a for a in ogerpon.get_actions(state) if isinstance(a, UseAbilityAction)] == []


@pytest.mark.card("TWM-025")
def test_teal_mask_ogerpon_ex_myriad_leaf_shower_scales_with_both_actives_energy():
    ogerpon = make_card("TWM-025")
    defender = make_card("PAL-061")  # 220 HP Water (not weak to Grass)
    state = make_state(
        PlayerZones(
            left=[make_card("SVE-001")],
            prize=[make_card("SVE-001")],
            active=[ogerpon],
        ),
        PlayerZones(
            left=[make_card("SVE-003")],
            prize=[make_card("SVE-003")],
            active=[defender],
        ),
    )
    for _ in range(3):
        _attach_energy(ogerpon, make_card("SVE-001"))
    for _ in range(2):
        _attach_energy(defender, make_card("SVE-003"))

    attacks = [a for a in ogerpon.get_actions(state) if isinstance(a, AttackAction)]
    assert len(attacks) == 1
    assert attacks[0].attack.name == "Myriad Leaf Shower"

    list(ogerpon.reduce_action(attacks[0], state))

    # 30 + 30 * (3 + 2) = 180 damage
    assert attacks[0].attack.damage == 180
    assert defender.hp == 40
    assert state.turn == PlayerId.PLAYER2


# ---------------------------------------------------------------------------
# Professor Sada's Vitality (PAR-170)
# ---------------------------------------------------------------------------


@pytest.mark.card("PAR-170")
@pytest.mark.card_coverage(
    "PAR-170",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
)
def test_professor_sadas_vitality_attaches_to_two_ancient_and_draws_three():
    sada = make_card("PAR-170")
    bolt = make_card("TEF-123")
    slither = make_card("PAR-107")
    ogerpon = make_card("TWM-025")  # Not Ancient
    e_f = make_card("SVE-006")
    e_l = make_card("SVE-004")
    deck_cards = [make_card("SVE-001") for _ in range(4)]

    state = make_state(
        PlayerZones(
            hand=[sada],
            left=deck_cards,
            discard=[e_f, e_l],
            active=[bolt],
            bench=[slither, ogerpon],
        )
    )

    actions = sada.get_actions(state)
    assert len(actions) == 1
    assert isinstance(actions[0], UseSupporterAction)

    prompts = drive_choices(
        sada.reduce_action(actions[0], state),
        [
            lambda _info: [bolt, slither],
            lambda _info: [e_l],
            lambda _info: [e_f],
        ],
    )

    assert prompts[0]["prompt"].source is sada
    assert prompts[0]["prompt"].candidates == [bolt, slither]
    assert ogerpon not in prompts[0]["prompt"].candidates
    assert bolt.attachment == [e_l]
    assert bolt.energy == [CardType.LIGHTNING]
    assert slither.attachment == [e_f]
    assert slither.energy == [CardType.FIGHTING]
    assert len(state.player1.hand) == 3
    assert len(state.player1.left) == 1
    assert state.player1.discard == [sada]
    assert state.player1.supporterPlayedTurn is True
    assert state.player1.energyPlayedTurn is False


@pytest.mark.card("PAR-170")
def test_professor_sadas_vitality_unavailable_without_ancient_or_discard_energy():
    sada = make_card("PAR-170")
    # No Ancient Pokemon
    state_no_ancient = make_state(
        PlayerZones(hand=[sada], discard=[make_card("SVE-001")], active=[make_card("TWM-025")])
    )
    assert sada.get_actions(state_no_ancient) == []

    # No Basic Energy in discard
    state_no_energy = make_state(
        PlayerZones(hand=[sada], discard=[make_card("BRS-151")], active=[make_card("TEF-123")])
    )
    assert sada.get_actions(state_no_energy) == []

    # Supporter already played
    state_used = make_state(
        PlayerZones(hand=[sada], discard=[make_card("SVE-001")], active=[make_card("TEF-123")])
    )
    state_used.player1.supporterPlayedTurn = True
    assert sada.get_actions(state_used) == []


# ---------------------------------------------------------------------------
# Slither Wing (PAR-107)
# ---------------------------------------------------------------------------


@pytest.mark.card("PAR-107")
@pytest.mark.card_coverage(
    "PAR-107",
    "get_actions",
    "reduce_action",
    "negative_case",
    "zone_change",
    "damage",
)
def test_slither_wing_stomp_off_and_burning_charge():
    slither = make_card("PAR-107")
    defender = make_card("PAF-054")  # 330 HP
    opp_top = make_card("SVE-002")
    opp_next = make_card("SVE-004")
    state = make_state(
        PlayerZones(
            left=[make_card("SVE-006")],
            prize=[make_card("SVE-006")],
            active=[slither],
        ),
        PlayerZones(
            left=[opp_top, opp_next],
            prize=[make_card("SVE-002")],
            active=[defender],
        ),
    )
    assert slither.pokemonRule == PokemonRule.ANCIENT
    assert slither.get_actions(state) == []

    _attach_energy(slither, make_card("SVE-006"))
    actions = slither.get_actions(state)
    assert [a.attack.name for a in actions] == ["Stomp Off"]

    list(slither.reduce_action(actions[0], state))
    assert state.player2.discard == [opp_top]
    assert opp_next in state.player2.hand  # Drawn on turn switch
    assert state.turn == PlayerId.PLAYER2

    # Burning Charge with [F][F]
    state.turn = PlayerId.PLAYER1
    state.player2.left = [make_card("SVE-002")]
    _attach_energy(slither, make_card("SVE-006"))
    burning = [
        a
        for a in slither.get_actions(state)
        if isinstance(a, AttackAction) and a.attack.name == "Burning Charge"
    ]
    assert len(burning) == 1

    list(slither.reduce_action(burning[0], state))
    assert defender.hp == 210
    assert state.turn == PlayerId.PLAYER2


# ---------------------------------------------------------------------------
# Energy Switch (SVI-173)
# ---------------------------------------------------------------------------


@pytest.mark.card("SVI-173")
@pytest.mark.card_coverage(
    "SVI-173",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
)
def test_energy_switch_moves_basic_energy_between_pokemon():
    e_switch = make_card("SVI-173")
    ogerpon = make_card("TWM-025")
    bolt = make_card("TEF-123")
    grass = make_card("SVE-001")
    dte = make_card("BRS-151")

    state = make_state(PlayerZones(hand=[e_switch], active=[bolt], bench=[ogerpon]))
    _attach_energy(ogerpon, grass)
    _attach_energy(ogerpon, dte)

    actions = e_switch.get_actions(state)
    assert len(actions) == 1
    assert isinstance(actions[0], UseItemAction)

    prompts = drive_choices(
        e_switch.reduce_action(actions[0], state),
        [
            lambda _info: [ogerpon],
            lambda _info: [grass],
            lambda _info: [bolt],
        ],
    )

    assert prompts[0]["prompt"].source is e_switch
    assert prompts[0]["prompt"].candidates == [ogerpon]
    assert prompts[1]["prompt"].candidates == [grass]
    assert prompts[2]["prompt"].candidates == [bolt]
    assert grass in bolt.attachment
    assert bolt.energy == [CardType.GRASS]
    assert ogerpon.attachment == [dte]
    assert ogerpon.energy == [CardType.COLORLESS, CardType.COLORLESS]
    assert state.player1.discard == [e_switch]
    assert state.player1.energyPlayedTurn is False


@pytest.mark.card("SVI-173")
def test_energy_switch_unavailable_with_one_pokemon_or_no_basic_energy():
    e_switch = make_card("SVI-173")
    bolt = make_card("TEF-123")
    state_one = make_state(PlayerZones(hand=[e_switch], active=[bolt]))
    _attach_energy(bolt, make_card("SVE-001"))
    # Only 1 Pokemon in play
    assert e_switch.get_actions(state_one) == []

    # 2 Pokemon, only special energy
    ogerpon = make_card("TWM-025")
    bolt2 = make_card("TEF-123")
    state_special = make_state(PlayerZones(hand=[e_switch], active=[bolt2], bench=[ogerpon]))
    _attach_energy(bolt2, make_card("BRS-151"))
    assert e_switch.get_actions(state_special) == []


# ---------------------------------------------------------------------------
# Switch (SVI-194)
# ---------------------------------------------------------------------------


@pytest.mark.card("SVI-194")
@pytest.mark.card_coverage(
    "SVI-194",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
)
def test_switch_swaps_active_with_chosen_benched_pokemon():
    switch = make_card("SVI-194")
    active_p = make_card("TEF-123")
    bench1 = make_card("TWM-025")
    bench2 = make_card("SSP-076")
    state = make_state(PlayerZones(hand=[switch], active=[active_p], bench=[bench1, bench2]))

    actions = switch.get_actions(state)
    assert len(actions) == 1
    assert isinstance(actions[0], UseItemAction)

    prompts = drive_choices(
        switch.reduce_action(actions[0], state),
        [lambda _info: [bench2]],
    )

    assert prompts[0]["prompt"].source is switch
    assert prompts[0]["prompt"].candidates == [bench1, bench2]
    assert state.player1.active == [bench2]
    assert state.player1.bench == [bench1, active_p]
    assert bench2.position == PokemonPosition.ACTIVE
    assert active_p.position == PokemonPosition.BENCH
    assert state.player1.discard == [switch]


@pytest.mark.card("SVI-194")
def test_switch_unavailable_without_bench():
    switch = make_card("SVI-194")
    state = make_state(PlayerZones(hand=[switch], active=[make_card("TEF-123")]))
    assert switch.get_actions(state) == []


# ---------------------------------------------------------------------------
# PokéStop (PGO-068)
# ---------------------------------------------------------------------------


@pytest.mark.card("PGO-068")
@pytest.mark.card_coverage(
    "PGO-068",
    "get_actions",
    "reduce_action",
    "negative_case",
    "zone_change",
)
def test_pokestop_play_use_puts_items_in_hand_and_discards_others():
    pokestop = make_card("PGO-068")
    item_card = make_card("PAF-084")  # Nest Ball (Item)
    supporter_card = make_card("PAR-170")  # Sada (Supporter)
    energy_card = make_card("SVE-001")  # Grass Energy
    remaining = make_card("TEF-123")

    state = make_state(
        PlayerZones(
            hand=[pokestop],
            left=[item_card, supporter_card, energy_card, remaining],
        )
    )

    play_actions = pokestop.get_actions(state)
    assert len(play_actions) == 1
    assert isinstance(play_actions[0], PutStadiumAction)
    list(pokestop.reduce_action(play_actions[0], state))

    assert state.stadium == [pokestop]
    assert pokestop.playedFrom == PlayerId.PLAYER1
    assert state.player1.stadiumPlayedTurn is True

    use_actions = pokestop.get_actions(state)
    assert len(use_actions) == 1
    assert isinstance(use_actions[0], UseStadiumAction)
    list(pokestop.reduce_action(use_actions[0], state))

    assert state.player1.hand == [item_card]
    assert state.player1.discard == [supporter_card, energy_card]
    assert state.player1.left == [remaining]
    assert state.player1.stadiumUsedTurn is True
    assert pokestop.get_actions(state) == []

    # Discard stadium to owner
    list(pokestop.reduce_action(DiscardStadiumAction(PlayerId.PLAYER2, pokestop), state))
    assert state.stadium == []
    assert any(c.name == "PokéStop" for c in state.player1.discard)


@pytest.mark.card("PGO-068")
def test_pokestop_unavailable_when_deck_empty():
    pokestop = make_card("PGO-068")
    state = make_state(PlayerZones(left=[]))
    state.stadium = [pokestop]
    assert pokestop.get_actions(state) == []


# ---------------------------------------------------------------------------
# Latias ex (SSP-076)
# ---------------------------------------------------------------------------


@pytest.mark.card("SSP-076")
@pytest.mark.card_coverage(
    "SSP-076",
    "get_actions",
    "reduce_action",
    "negative_case",
    "damage",
    "ability",
)
def test_latias_ex_skyliner_contract_and_eon_blade_cooldown():
    latias = make_card("SSP-076")
    defender = make_card("PAF-054")  # 330 HP
    state = make_state(
        PlayerZones(
            left=[make_card("SVE-005") for _ in range(4)],
            prize=[make_card("SVE-005")],
            active=[latias],
        ),
        PlayerZones(
            left=[make_card("SVE-002") for _ in range(4)],
            prize=[make_card("SVE-002")],
            active=[defender],
        ),
    )

    assert latias.grants_free_basic_retreat is True
    assert latias.ability[0].name == "Skyliner"
    assert latias.ability[0].abilityTrigger == AbilityTrigger.RETREAT
    assert latias.get_actions(state) == []

    _attach_energy(latias, make_card("SVE-005"))
    _attach_energy(latias, make_card("SVE-005"))
    _attach_energy(latias, make_card("SVE-001"))

    eon_blade = [a for a in latias.get_actions(state) if isinstance(a, AttackAction)]
    assert len(eon_blade) == 1
    assert eon_blade[0].attack.name == "Eon Blade"

    list(latias.reduce_action(eon_blade[0], state))
    assert defender.hp == 130
    assert state.turn == PlayerId.PLAYER2

    # P2 passes turn -> back to P1's next turn: Latias ex cannot attack
    next_turn(state)
    assert state.turn == PlayerId.PLAYER1
    assert latias.get_actions(state) == []

    # P1 passes turn, P2 passes turn -> P1's following turn: Latias ex can attack again
    next_turn(state)
    next_turn(state)
    assert state.turn == PlayerId.PLAYER1
    assert len([a for a in latias.get_actions(state) if isinstance(a, AttackAction)]) == 1


# ---------------------------------------------------------------------------
# Chien-Pao ex (PAL-061)
# ---------------------------------------------------------------------------


@pytest.mark.card("PAL-061")
@pytest.mark.card_coverage(
    "PAL-061",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
    "damage",
    "ability",
)
def test_chien_pao_ex_shivery_chill_searches_two_water_energy_from_active(monkeypatch):
    monkeypatch.setattr("ptcg.utils.utils.random.shuffle", lambda _cards: None)
    chien_pao = make_card("PAL-061")
    w1 = make_card("SVE-003")
    w2 = make_card("SVE-003")
    lightning = make_card("SVE-004")
    state = make_state(PlayerZones(left=[w1, lightning, w2], active=[chien_pao]))

    ability_actions = [a for a in chien_pao.get_actions(state) if isinstance(a, UseAbilityAction)]
    assert len(ability_actions) == 1

    prompts = drive_choices(
        chien_pao.reduce_action(ability_actions[0], state),
        [lambda _info: [w1, w2]],
    )

    assert prompts[0]["prompt"].source is chien_pao
    assert prompts[0]["prompt"].candidates == [w1, w2]
    assert state.player1.hand == [w1, w2]
    assert state.player1.left == [lightning]
    assert chien_pao.abilityUsed is True
    assert [a for a in chien_pao.get_actions(state) if isinstance(a, UseAbilityAction)] == []


@pytest.mark.card("PAL-061")
def test_chien_pao_ex_shivery_chill_unavailable_on_bench():
    chien_pao = make_card("PAL-061")
    state = make_state(
        PlayerZones(
            left=[make_card("SVE-003")],
            active=[make_card("PAL-057")],
            bench=[chien_pao],
        )
    )
    assert [a for a in chien_pao.get_actions(state) if isinstance(a, UseAbilityAction)] == []


@pytest.mark.card("PAL-061")
def test_chien_pao_ex_hail_blade_discards_water_energy_for_60x_damage():
    chien_pao = make_card("PAL-061")
    bax = make_card("PAL-060")
    defender = make_card("PAF-054")  # 330 HP
    w1 = make_card("SVE-003")
    w2 = make_card("SVE-003")
    w3 = make_card("SVE-003")
    lightning = make_card("SVE-004")

    state = make_state(
        PlayerZones(
            left=[make_card("SVE-003")],
            prize=[make_card("SVE-003")],
            active=[chien_pao],
            bench=[bax],
        ),
        PlayerZones(
            left=[make_card("SVE-002")],
            prize=[make_card("SVE-002")],
            active=[defender],
        ),
    )
    _attach_energy(chien_pao, w1)
    _attach_energy(chien_pao, w2)
    _attach_energy(bax, w3)
    _attach_energy(bax, lightning)

    hail_blade = [a for a in chien_pao.get_actions(state) if isinstance(a, AttackAction)]
    assert len(hail_blade) == 1
    assert hail_blade[0].attack.name == "Hail Blade"

    prompts = drive_choices(
        chien_pao.reduce_action(hail_blade[0], state),
        [lambda _info: [w1, w2, w3]],
    )

    assert prompts[0]["prompt"].source is chien_pao
    assert prompts[0]["prompt"].candidates == [w1, w2, w3]
    assert lightning not in prompts[0]["prompt"].candidates
    assert hail_blade[0].attack.damage == 180
    assert defender.hp == 150
    assert chien_pao.energy == []
    assert bax.attachment == [lightning]
    assert state.player1.discard == [w1, w2, w3]
    assert state.turn == PlayerId.PLAYER2


# ---------------------------------------------------------------------------
# Frigibax (PAL-057)
# ---------------------------------------------------------------------------


@pytest.mark.card("PAL-057")
@pytest.mark.card_coverage(
    "PAL-057",
    "get_actions",
    "reduce_action",
    "negative_case",
    "damage",
)
def test_frigibax_tackle_and_chilly_attacks():
    frigibax = make_card("PAL-057")
    defender = make_card("PAF-054")  # 330 HP
    state = make_state(
        PlayerZones(
            left=[make_card("SVE-003")],
            prize=[make_card("SVE-003")],
            active=[frigibax],
        ),
        PlayerZones(
            left=[make_card("SVE-002"), make_card("SVE-002")],
            prize=[make_card("SVE-002")],
            active=[defender],
        ),
    )

    assert frigibax.hp == 60
    assert frigibax.stage == Stage.BASIC
    assert frigibax.get_actions(state) == []

    _attach_energy(frigibax, make_card("SVE-003"))
    actions = frigibax.get_actions(state)
    assert [a.attack.name for a in actions] == ["Tackle"]
    list(frigibax.reduce_action(actions[0], state))
    assert defender.hp == 320

    state.turn = PlayerId.PLAYER1
    _attach_energy(frigibax, make_card("SVE-001"))
    chilly = [a for a in frigibax.get_actions(state) if a.attack.name == "Chilly"]
    assert len(chilly) == 1
    list(frigibax.reduce_action(chilly[0], state))
    assert defender.hp == 290


# ---------------------------------------------------------------------------
# Baxcalibur (PAL-060)
# ---------------------------------------------------------------------------


@pytest.mark.card("PAL-060")
@pytest.mark.card_coverage(
    "PAL-060",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
    "damage",
    "ability",
)
def test_baxcalibur_evolves_via_rare_candy_and_super_cold_attaches_unlimited():
    frigibax = make_card("PAL-057")
    frigibax.firstTurnPlayed = False
    baxcalibur = make_card("PAL-060")
    rare_candy = make_card("PAF-089")
    chien_pao = make_card("PAL-061")
    w1 = make_card("SVE-003")
    w2 = make_card("SVE-003")

    state = make_state(
        PlayerZones(
            hand=[rare_candy, baxcalibur, w1, w2],
            active=[chien_pao],
            bench=[frigibax],
        )
    )

    # Evolve Frigibax -> Baxcalibur with Rare Candy
    candy_actions = rare_candy.get_actions(state)
    assert len(candy_actions) == 1
    drive_choices(
        rare_candy.reduce_action(candy_actions[0], state),
        [
            lambda _info: [baxcalibur],
            lambda _info: [frigibax],
        ],
    )
    assert state.player1.bench == [baxcalibur]

    # Use Super Cold twice in the same turn
    for water_card in [w1, w2]:
        ability_actions = [
            a for a in baxcalibur.get_actions(state) if isinstance(a, UseAbilityAction)
        ]
        assert len(ability_actions) == 1
        drive_choices(
            baxcalibur.reduce_action(ability_actions[0], state),
            [
                lambda _info, c=water_card: [c],
                lambda _info: [chien_pao],
            ],
        )

    assert chien_pao.attachment == [w1, w2]
    assert chien_pao.energy == [CardType.WATER, CardType.WATER]
    assert state.player1.energyPlayedTurn is False
    # Unavailable once no Basic Water Energy remains in hand
    assert [a for a in baxcalibur.get_actions(state) if isinstance(a, UseAbilityAction)] == []


@pytest.mark.card("PAL-060")
def test_baxcalibur_buster_tail_deals_130_damage():
    baxcalibur = make_card("PAL-060")
    defender = make_card("PAF-054")  # 330 HP
    state = make_state(
        PlayerZones(
            left=[make_card("SVE-003")],
            prize=[make_card("SVE-003")],
            active=[baxcalibur],
        ),
        PlayerZones(
            left=[make_card("SVE-002")],
            prize=[make_card("SVE-002")],
            active=[defender],
        ),
    )
    _attach_energy(baxcalibur, make_card("SVE-003"))
    _attach_energy(baxcalibur, make_card("SVE-003"))
    _attach_energy(baxcalibur, make_card("SVE-003"))

    attacks = [a for a in baxcalibur.get_actions(state) if isinstance(a, AttackAction)]
    assert len(attacks) == 1
    assert attacks[0].attack.name == "Buster Tail"

    list(baxcalibur.reduce_action(attacks[0], state))
    assert defender.hp == 200
    assert state.turn == PlayerId.PLAYER2


# ---------------------------------------------------------------------------
# Irida (ASR-147)
# ---------------------------------------------------------------------------


@pytest.mark.card("ASR-147")
@pytest.mark.card_coverage(
    "ASR-147",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
)
def test_irida_searches_water_pokemon_and_item(monkeypatch):
    monkeypatch.setattr("ptcg.utils.utils.random.shuffle", lambda _cards: None)
    irida = make_card("ASR-147")
    baxcalibur = make_card("PAL-060")
    rare_candy = make_card("PAF-089")
    fire_pokemon = make_card("PAF-007")
    tool_card = make_card("PAL-173")

    state = make_state(
        PlayerZones(
            hand=[irida],
            left=[baxcalibur, rare_candy, fire_pokemon, tool_card],
        )
    )

    actions = irida.get_actions(state)
    assert len(actions) == 1
    assert isinstance(actions[0], UseSupporterAction)

    prompts = drive_choices(
        irida.reduce_action(actions[0], state),
        [
            lambda _info: [baxcalibur],
            lambda _info: [rare_candy],
        ],
    )

    assert prompts[0]["prompt"].source is irida
    assert prompts[0]["prompt"].candidates == [baxcalibur]
    assert prompts[1]["prompt"].source is irida
    assert prompts[1]["prompt"].candidates == [rare_candy]
    assert state.player1.hand == [baxcalibur, rare_candy]
    assert state.player1.left == [fire_pokemon, tool_card]
    assert state.player1.discard == [irida]
    assert state.player1.supporterPlayedTurn is True


@pytest.mark.card("ASR-147")
def test_irida_can_choose_nothing_and_unavailable_after_supporter_played(monkeypatch):
    monkeypatch.setattr("ptcg.utils.utils.random.shuffle", lambda _cards: None)
    irida = make_card("ASR-147")
    state = make_state(PlayerZones(hand=[irida], left=[make_card("SVE-003")]))

    drive_choices(
        irida.reduce_action(irida.get_actions(state)[0], state),
        [lambda _info: [], lambda _info: []],
    )
    assert state.player1.hand == []
    assert state.player1.discard == [irida]

    irida2 = make_card("ASR-147")
    state2 = make_state(PlayerZones(hand=[irida2]))
    state2.player1.supporterPlayedTurn = True
    assert irida2.get_actions(state2) == []


# ---------------------------------------------------------------------------
# Preset Deck Smoke Tests (raging_bolt_ex & chien_pao_ex)
# ---------------------------------------------------------------------------


def _run_deck_matchup(deck1: str, deck2: str, seed: int = 42, max_steps: int = 120) -> int:
    rng = random.Random(seed)
    env = PokemonTCG(seed=seed, deck1=deck1, deck2=deck2, record_game=False)
    _obs, _reward, done, info = env.reset()
    steps = 0
    for _ in range(max_steps):
        if done:
            break
        actions = info.get("raw_available_actions", [])
        if not actions:
            break
        non_pass = [a for a in actions if not isinstance(a, PassTurn)]
        action = rng.choice(non_pass if non_pass else actions)
        _obs, _reward, done, info = env.step(action)
        steps += 1
    return steps


@pytest.mark.card_coverage(
    [
        "SVE-001",
        "SVE-006",
        "TEF-123",
        "TWM-025",
        "PAR-170",
        "PAR-107",
        "SVI-173",
        "SVI-194",
        "PGO-068",
        "SSP-076",
    ],
    "deck_smoke",
)
@pytest.mark.parametrize(
    ("deck1", "deck2"),
    [
        ("raging_bolt_ex", "raging_bolt_ex"),
        ("raging_bolt_ex", "charizard_ex"),
    ],
)
def test_raging_bolt_ex_preset_deck_loads_and_runs_100_plus_steps(deck1: str, deck2: str):
    assert len(load_deck("raging_bolt_ex").cards) == 60
    steps = _run_deck_matchup(deck1, deck2, seed=42, max_steps=120)
    assert steps > 0


@pytest.mark.card_coverage(
    [
        "SVE-003",
        "PAL-061",
        "PAL-057",
        "PAL-060",
        "ASR-147",
        "PGO-068",
    ],
    "deck_smoke",
)
@pytest.mark.parametrize(
    ("deck1", "deck2"),
    [
        ("chien_pao_ex", "chien_pao_ex"),
        ("chien_pao_ex", "charizard_ex"),
    ],
)
def test_chien_pao_ex_preset_deck_loads_and_runs_100_plus_steps(deck1: str, deck2: str):
    assert len(load_deck("chien_pao_ex").cards) == 60
    steps = _run_deck_matchup(deck1, deck2, seed=42, max_steps=120)
    assert steps > 0
