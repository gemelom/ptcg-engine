import random

import pytest

from ptcg.core.action import (
    AttackAction,
    DiscardStadiumAction,
    EvolvePokemonAction,
    PassTurn,
    PlayPokemonAction,
    PutStadiumAction,
    UseAbilityAction,
    UseItemAction,
    UseSupporterAction,
    UseToolAction,
)
from ptcg.core.enums import CardTag, CardType, PlayerId, PokemonPosition
from ptcg.core.envs import PokemonTCG
from ptcg.core.exceptions import GameTermination
from ptcg.utils.load_deck import load_deck
from ptcg.utils.utils import check_evolve, next_turn
from tests.helpers.cards import make_card
from tests.helpers.generator_driver import drive_choices
from tests.helpers.state_builder import PlayerZones, make_state

# =============================================================================
# Audited Dragapult Line Fixes (TWM-128, TWM-129, TWM-200)
# =============================================================================


@pytest.mark.card("TWM-200")
@pytest.mark.card_coverage(
    "TWM-200",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "damage",
    "ko",
)
def test_dragapult_ex_evolution_and_phantom_dive_bench_ko():
    dreepy = make_card("TWM-128")
    dreepy.firstTurnPlayed = False
    drakloak = make_card("TWM-129")
    dragapult = make_card("TWM-200")

    # Normal evolution chain: Dreepy -> Drakloak -> Dragapult ex
    state = make_state(PlayerZones(hand=[drakloak, dragapult], active=[dreepy]))
    assert check_evolve(drakloak, state) == [dreepy]
    assert check_evolve(dragapult, state) == []

    # Rare Candy evolution: Dreepy -> Dragapult ex
    rare_candy = make_card("PAF-089")
    state.player1.hand.append(rare_candy)
    assert len(rare_candy.get_actions(state)) == 1

    # Evolve Dreepy -> Drakloak -> Dragapult ex
    list(drakloak.reduce_action(EvolvePokemonAction(PlayerId.PLAYER1, drakloak, dreepy), state))
    drakloak.firstTurnPlayed = False
    assert check_evolve(dragapult, state) == [drakloak]
    list(dragapult.reduce_action(EvolvePokemonAction(PlayerId.PLAYER1, dragapult, drakloak), state))
    assert state.player1.active == [dragapult]

    # Phantom Dive: damages active, KOs bench with counters, player1 takes prize, turn switches ONCE
    dragapult.energy = [CardType.FIRE, CardType.PSYCHIC]
    opp_active = make_card("PAF-054")
    opp_bench = make_card("SFA-018")  # 60 HP Duskull
    p1_prize1 = make_card("SVE-002")
    p1_prize2 = make_card("SVE-005")
    battle_state = make_state(
        PlayerZones(
            left=[make_card("SVE-002"), make_card("SVE-005")],
            prize=[p1_prize1, p1_prize2],
            active=[dragapult],
        ),
        PlayerZones(
            left=[make_card("SVE-002"), make_card("SVE-005")],
            prize=[make_card("SVE-002"), make_card("SVE-005")],
            active=[opp_active],
            bench=[opp_bench],
        ),
    )

    phantom_dive = next(
        a
        for a in dragapult.get_actions(battle_state)
        if isinstance(a, AttackAction) and a.attack.name == "Phantom Dive"
    )
    drive_choices(
        dragapult.reduce_action(phantom_dive, battle_state),
        [
            lambda _info: [opp_bench],
            lambda _info: [opp_bench],
            lambda _info: [opp_bench],
            lambda _info: [opp_bench],
            lambda _info: [opp_bench],
            lambda _info: [opp_bench],
            lambda _info: [p1_prize1],
        ],
    )

    assert opp_active.hp == 130  # 330 - 200
    assert opp_bench not in battle_state.player2.bench
    assert p1_prize1 in battle_state.player1.hand
    assert len(battle_state.player1.prize) == 1
    assert battle_state.turn == PlayerId.PLAYER2
    assert len(battle_state.player2.hand) == 1  # drew 1 card on turn switch


@pytest.mark.card("TWM-129")
@pytest.mark.card_coverage("TWM-129", "get_actions", "negative_case", "ability")
def test_drakloak_recon_directive_safe_without_once_used_key_and_empty_deck():
    drakloak = make_card("TWM-129")
    state = make_state(PlayerZones(left=[make_card("SVE-002")], active=[drakloak]))
    # onceUsedTurn does not contain "Recon Directive" in real games because onceUsedPerTurn=False
    assert "Recon Directive" not in state.player1.onceUsedTurn
    assert len([a for a in drakloak.get_actions(state) if isinstance(a, UseAbilityAction)]) == 1

    # Empty deck -> ability not offered
    state.player1.left.clear()
    assert [a for a in drakloak.get_actions(state) if isinstance(a, UseAbilityAction)] == []


# =============================================================================
# 1. Duskull (SFA-018)
# =============================================================================


@pytest.mark.card("SFA-018")
@pytest.mark.card_coverage(
    "SFA-018",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
    "damage",
)
def test_duskull_come_and_get_you_benches_duskulls_from_discard():
    active_duskull = make_card("SFA-018")
    active_duskull.energy = [CardType.PSYCHIC]
    d1 = make_card("SFA-018")
    d2 = make_card("SFA-018")
    other = make_card("TWM-128")
    opp_active = make_card("PAF-054")

    state = make_state(
        PlayerZones(
            left=[make_card("SVE-005")],
            discard=[d1, d2, other],
            prize=[make_card("SVE-005")],
            active=[active_duskull],
        ),
        PlayerZones(
            left=[make_card("SVE-002")],
            prize=[make_card("SVE-002")],
            active=[opp_active],
        ),
    )

    attacks = [
        a
        for a in active_duskull.get_actions(state)
        if isinstance(a, AttackAction) and a.attack.name == "Come and Get You"
    ]
    assert len(attacks) == 1

    drive_choices(
        active_duskull.reduce_action(attacks[0], state),
        [lambda _info: [d1, d2]],
    )

    assert d1 in state.player1.bench
    assert d2 in state.player1.bench
    assert other in state.player1.discard
    assert state.turn == PlayerId.PLAYER2


def test_duskull_mumble_and_negative_no_energy():
    duskull = make_card("SFA-018")
    defender = make_card("PAF-054")
    state = make_state(
        PlayerZones(left=[make_card("SVE-005")], prize=[make_card("SVE-005")], active=[duskull]),
        PlayerZones(left=[make_card("SVE-002")], prize=[make_card("SVE-002")], active=[defender]),
    )
    assert [a for a in duskull.get_actions(state) if isinstance(a, AttackAction)] == []

    duskull.energy = [CardType.PSYCHIC, CardType.COLORLESS]
    mumble = next(
        a
        for a in duskull.get_actions(state)
        if isinstance(a, AttackAction) and a.attack.name == "Mumble"
    )
    list(duskull.reduce_action(mumble, state))
    assert defender.hp == 300  # 330 - 30
    assert state.turn == PlayerId.PLAYER2


# =============================================================================
# 2. Dusclops (SFA-019)
# =============================================================================


@pytest.mark.card("SFA-019")
@pytest.mark.card_coverage(
    "SFA-019",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
    "damage",
    "ko",
    "ability",
)
def test_dusclops_cursed_blast_places_5_counters_and_self_kos():
    active_p1 = make_card("TWM-128")
    dusclops = make_card("SFA-019")
    opp_active = make_card("PAF-054")
    opp_prize1 = make_card("SVE-002")
    opp_prize2 = make_card("SVE-002")

    state = make_state(
        PlayerZones(
            left=[make_card("SVE-005")],
            prize=[make_card("SVE-005"), make_card("SVE-005")],
            active=[active_p1],
            bench=[dusclops],
        ),
        PlayerZones(
            left=[make_card("SVE-002")],
            prize=[opp_prize1, opp_prize2],
            active=[opp_active],
        ),
    )

    ability_actions = [a for a in dusclops.get_actions(state) if isinstance(a, UseAbilityAction)]
    assert len(ability_actions) == 1

    drive_choices(
        dusclops.reduce_action(ability_actions[0], state),
        [lambda _info: [opp_active], lambda _info: [opp_prize1]],
    )

    assert opp_active.hp == 280  # 330 - 50
    assert dusclops not in state.player1.bench
    assert any(c.name == "Dusclops" for c in state.player1.discard)
    assert opp_prize1 in state.player2.hand
    assert len(state.player2.prize) == 1
    assert state.turn == PlayerId.PLAYER1  # still player1's turn!


def test_dusclops_cursed_blast_from_active_forces_replacement_and_will_o_wisp():
    dusclops = make_card("SFA-019")
    bench_p1 = make_card("TWM-128")
    opp_active = make_card("PAF-054")
    opp_prize1 = make_card("SVE-002")
    opp_prize2 = make_card("SVE-002")

    state = make_state(
        PlayerZones(
            left=[make_card("SVE-005")],
            prize=[make_card("SVE-005"), make_card("SVE-005")],
            active=[dusclops],
            bench=[bench_p1],
        ),
        PlayerZones(
            left=[make_card("SVE-002")],
            prize=[opp_prize1, opp_prize2],
            active=[opp_active],
        ),
    )

    ability_action = next(a for a in dusclops.get_actions(state) if isinstance(a, UseAbilityAction))
    drive_choices(
        dusclops.reduce_action(ability_action, state),
        [lambda _info: [opp_active], lambda _info: [opp_prize1], lambda _info: [bench_p1]],
    )
    assert state.player1.active == [bench_p1]
    assert state.turn == PlayerId.PLAYER1

    # Will-O-Wisp + negative case when abilityUsed or no energy
    d2 = make_card("SFA-019")
    d2.abilityUsed = True
    state2 = make_state(
        PlayerZones(left=[make_card("SVE-005")], prize=[make_card("SVE-005")], active=[d2]),
        PlayerZones(
            left=[make_card("SVE-002")], prize=[make_card("SVE-002")], active=[make_card("PAF-054")]
        ),
    )
    assert d2.get_actions(state2) == []

    d2.energy = [CardType.PSYCHIC, CardType.PSYCHIC]
    attack = next(a for a in d2.get_actions(state2) if isinstance(a, AttackAction))
    list(d2.reduce_action(attack, state2))
    assert state2.player2.active[0].hp == 280


# =============================================================================
# 3. Dusknoir (SFA-020)
# =============================================================================


@pytest.mark.card("SFA-020")
@pytest.mark.card_coverage(
    "SFA-020",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
    "damage",
    "ko",
    "ability",
)
def test_dusknoir_cursed_blast_places_13_counters_kos_target_and_self():
    active_p1 = make_card("TWM-128")
    dusknoir = make_card("SFA-020")
    opp_active = make_card("PAF-054")
    opp_bench = make_card("PAF-007")  # 70 HP Charmander -> KO'd by 13 counters
    p1_prize1 = make_card("SVE-005")
    p1_prize2 = make_card("SVE-005")
    p2_prize1 = make_card("SVE-002")
    p2_prize2 = make_card("SVE-002")

    state = make_state(
        PlayerZones(
            left=[make_card("SVE-005")],
            prize=[p1_prize1, p1_prize2],
            active=[active_p1],
            bench=[dusknoir],
        ),
        PlayerZones(
            left=[make_card("SVE-002")],
            prize=[p2_prize1, p2_prize2],
            active=[opp_active],
            bench=[opp_bench],
        ),
    )

    ability_action = next(a for a in dusknoir.get_actions(state) if isinstance(a, UseAbilityAction))
    drive_choices(
        dusknoir.reduce_action(ability_action, state),
        [
            lambda _info: [opp_bench],  # target for Cursed Blast
            lambda _info: [p1_prize1],  # P1 takes prize for KO'ing Charmander
            lambda _info: [p2_prize1],  # P2 takes prize for Dusknoir self-KO
        ],
    )

    assert opp_bench not in state.player2.bench
    assert p1_prize1 in state.player1.hand
    assert dusknoir not in state.player1.bench
    assert p2_prize1 in state.player2.hand
    assert state.turn == PlayerId.PLAYER1


def test_dusknoir_evolution_shadow_bind_and_negative_cases():
    duskull = make_card("SFA-018")
    duskull.firstTurnPlayed = False
    dusclops = make_card("SFA-019")
    dusclops.firstTurnPlayed = False
    dusknoir = make_card("SFA-020")
    rare_candy = make_card("PAF-089")

    # Rare Candy works from Duskull; normal evolve works from Dusclops
    state = make_state(PlayerZones(hand=[dusknoir, rare_candy], active=[duskull], bench=[dusclops]))
    assert check_evolve(dusknoir, state) == [dusclops]
    assert len(rare_candy.get_actions(state)) == 1

    # Shadow Bind deals 150 damage; unavailable without energy / after abilityUsed
    dusknoir.abilityUsed = True
    state2 = make_state(
        PlayerZones(left=[make_card("SVE-005")], prize=[make_card("SVE-005")], active=[dusknoir]),
        PlayerZones(
            left=[make_card("SVE-002")], prize=[make_card("SVE-002")], active=[make_card("PAF-054")]
        ),
    )
    assert dusknoir.get_actions(state2) == []

    dusknoir.energy = [CardType.PSYCHIC, CardType.PSYCHIC, CardType.COLORLESS]
    attack = next(a for a in dusknoir.get_actions(state2) if isinstance(a, AttackAction))
    list(dusknoir.reduce_action(attack, state2))
    assert state2.player2.active[0].hp == 180  # 330 - 150


def test_dusknoir_cursed_blast_last_opponent_prize_triggers_game_termination():
    dusknoir = make_card("SFA-020")
    opp_active = make_card("PAF-054")
    last_prize = make_card("SVE-002")

    state = make_state(
        PlayerZones(active=[make_card("TWM-128")], bench=[dusknoir], prize=[make_card("SVE-005")]),
        PlayerZones(active=[opp_active], prize=[last_prize]),
    )
    ability_action = next(a for a in dusknoir.get_actions(state) if isinstance(a, UseAbilityAction))
    with pytest.raises(GameTermination):
        drive_choices(
            dusknoir.reduce_action(ability_action, state),
            [lambda _info: [opp_active], lambda _info: [last_prize]],
        )


# =============================================================================
# 4. Crispin (SCR-133)
# =============================================================================


@pytest.mark.card("SCR-133")
@pytest.mark.card_coverage(
    "SCR-133",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
)
def test_crispin_finds_two_different_basic_energies_hand_and_attach():
    crispin = make_card("SCR-133")
    fire_e = make_card("SVE-002")
    psychic_e = make_card("SVE-005")
    fire_e2 = make_card("SVE-002")
    dreepy = make_card("TWM-128")

    state = make_state(
        PlayerZones(
            hand=[crispin],
            left=[fire_e, psychic_e, fire_e2],
            active=[dreepy],
        )
    )

    actions = crispin.get_actions(state)
    assert len(actions) == 1 and isinstance(actions[0], UseSupporterAction)

    infos = drive_choices(
        crispin.reduce_action(actions[0], state),
        [
            lambda _info: [fire_e],  # 1st energy to hand
            lambda info: (
                # Verify same-type Fire energy is excluded from 2nd prompt
                assert_only_different_type(info, fire_e, psychic_e)
            ),
            lambda _info: [dreepy],  # attach target
        ],
    )
    assert len(infos) == 3
    assert crispin in state.player1.discard
    assert fire_e in state.player1.hand
    assert psychic_e in dreepy.attachment
    assert CardType.PSYCHIC in dreepy.energy
    assert state.player1.supporterPlayedTurn is True
    assert state.player1.energyPlayedTurn is False  # does not consume manual attachment!


def assert_only_different_type(info, first_energy, expected_second):
    candidates = info["prompt"].candidates
    assert all(c.cardType != first_energy.cardType for c in candidates)
    return [expected_second]


def test_crispin_single_energy_type_only_adds_to_hand_and_negative_supporter_used():
    crispin = make_card("SCR-133")
    fire1 = make_card("SVE-002")
    fire2 = make_card("SVE-002")
    dreepy = make_card("TWM-128")
    state = make_state(PlayerZones(hand=[crispin], left=[fire1, fire2], active=[dreepy]))

    # Only 1 prompt because no different-type basic energy remains
    drive_choices(
        crispin.reduce_action(crispin.get_actions(state)[0], state), [lambda _info: [fire1]]
    )
    assert fire1 in state.player1.hand
    assert dreepy.energy == []

    # Negative case: supporter already played this turn
    crispin2 = make_card("SCR-133")
    state.player1.hand.append(crispin2)
    assert crispin2.get_actions(state) == []


# =============================================================================
# 5. Sparkling Crystal (SCR-142)
# =============================================================================


@pytest.mark.card("SCR-142")
@pytest.mark.card_coverage(
    "SCR-142",
    "get_actions",
    "reduce_action",
    "negative_case",
    "zone_change",
    "ability",
)
def test_sparkling_crystal_reduces_tera_attack_cost_and_respects_jamming_tower():
    crystal = make_card("SCR-142")
    assert crystal.is_ace_spec is True
    assert crystal.cardTag == CardTag.ACE_SPEC

    dragapult = make_card("TWM-200")
    dragapult.energy = [CardType.FIRE]  # Phantom Dive needs [R, P], so short by 1!
    opp_active = make_card("PAF-054")

    state = make_state(
        PlayerZones(
            hand=[crystal],
            left=[make_card("SVE-002")],
            prize=[make_card("SVE-005")],
            active=[dragapult],
        ),
        PlayerZones(
            left=[make_card("SVE-002")],
            prize=[make_card("SVE-002")],
            active=[opp_active],
        ),
    )
    state.player1.firstTurn = False

    # Before attaching: Dragapult can't use Phantom Dive
    assert not any(
        isinstance(a, AttackAction) and a.attack.name == "Phantom Dive"
        for a in dragapult.get_actions(state)
    )

    attach_actions = crystal.get_actions(state)
    assert len(attach_actions) == 1 and isinstance(attach_actions[0], UseToolAction)
    crystal.reduce_action(attach_actions[0], state)
    assert crystal in dragapult.attachment
    assert crystal.hasAttached is True

    # After attaching: crystal grants Phantom Dive (and does NOT duplicate Jet Headbutt!)
    tool_actions = crystal.get_actions(state)
    assert len(tool_actions) == 1
    assert isinstance(tool_actions[0], AttackAction)
    assert tool_actions[0].attack.name == "Phantom Dive"
    assert tool_actions[0].source is dragapult

    # Suppressed when Jamming Tower is in play
    jamming = make_card("TWM-153")
    state.stadium.append(jamming)
    assert crystal.get_actions(state) == []
    state.stadium.clear()

    # Blocked on first turn
    state.player1.firstTurn = True
    assert crystal.get_actions(state) == []
    state.player1.firstTurn = False

    # Executing the discounted attack works end-to-end
    list(dragapult.reduce_action(tool_actions[0], state))
    assert opp_active.hp == 130


def test_sparkling_crystal_no_discount_for_non_tera_pokemon():
    crystal = make_card("SCR-142")
    drakloak = make_card("TWM-129")
    drakloak.energy = [CardType.FIRE]
    state = make_state(
        PlayerZones(hand=[crystal], active=[drakloak]),
        PlayerZones(active=[make_card("PAF-054")]),
    )
    state.player1.firstTurn = False

    crystal.reduce_action(crystal.get_actions(state)[0], state)
    assert crystal.get_actions(state) == []


# =============================================================================
# 6. Unfair Stamp (TWM-165)
# =============================================================================


@pytest.mark.card("TWM-165")
@pytest.mark.card_coverage(
    "TWM-165",
    "get_actions",
    "reduce_action",
    "negative_case",
    "zone_change",
)
def test_unfair_stamp_requires_ko_and_shuffles_draw_5_and_2():
    stamp = make_card("TWM-165")
    assert stamp.is_ace_spec is True
    assert stamp.cardTag == CardTag.ACE_SPEC

    state = make_state(
        PlayerZones(
            hand=[stamp, make_card("SVE-002"), make_card("SVE-005")],
            left=[make_card("SVE-002") for _ in range(6)],
            active=[make_card("TWM-128")],
        ),
        PlayerZones(
            hand=[make_card("SVE-005") for _ in range(4)],
            left=[make_card("SVE-005") for _ in range(4)],
            active=[make_card("PAF-054")],
        ),
    )

    # Negative case: not playable if no Pokemon was KO'd
    assert state.player1.hasPokemonDead is False
    assert stamp.get_actions(state) == []

    # Playable when hasPokemonDead is True
    state.player1.hasPokemonDead = True
    actions = stamp.get_actions(state)
    assert len(actions) == 1 and isinstance(actions[0], UseItemAction)

    stamp.reduce_action(actions[0], state)
    assert stamp in state.player1.discard
    assert len(state.player1.hand) == 5
    assert len(state.player1.left) == 3  # (2 + 6) - 5
    assert len(state.player2.hand) == 2
    assert len(state.player2.left) == 6  # (4 + 4) - 2
    assert state.player1.supporterPlayedTurn is False


# =============================================================================
# 7. Jamming Tower (TWM-153)
# =============================================================================


@pytest.mark.card("TWM-153")
@pytest.mark.card_coverage(
    "TWM-153",
    "get_actions",
    "reduce_action",
    "negative_case",
    "zone_change",
)
def test_jamming_tower_play_replace_discard_and_negative_cases():
    tower = make_card("TWM-153")
    assert tower.suppresses_tools is True

    old_stadium = make_card("PAL-171")
    old_stadium.playedFrom = PlayerId.PLAYER2

    state = make_state(
        PlayerZones(hand=[tower], active=[make_card("TWM-128")]),
        PlayerZones(active=[make_card("PAF-054")]),
    )
    state.stadium.append(old_stadium)

    actions = tower.get_actions(state)
    assert len(actions) == 1 and isinstance(actions[0], PutStadiumAction)

    list(tower.reduce_action(actions[0], state))
    assert state.stadium == [tower]
    assert tower.playedFrom == PlayerId.PLAYER1
    assert state.player1.stadiumPlayedTurn is True
    assert any(c.name == "Artazon" for c in state.player2.discard)

    # Negative: cannot play another Jamming Tower while one is already in play or stadiumPlayedTurn
    tower2 = make_card("TWM-153")
    state.player1.hand.append(tower2)
    assert tower2.get_actions(state) == []
    state.player1.stadiumPlayedTurn = False
    assert tower2.get_actions(state) == []

    # Discard stadium sends it to owner's discard
    list(tower.reduce_action(DiscardStadiumAction(PlayerId.PLAYER1, tower), state))
    assert state.stadium == []
    assert any(c.name == "Jamming Tower" for c in state.player1.discard)


# =============================================================================
# 8. Budew (PRE-004)
# =============================================================================


@pytest.mark.card("PRE-004")
@pytest.mark.card_coverage(
    "PRE-004",
    "get_actions",
    "reduce_action",
    "negative_case",
    "damage",
)
def test_budew_itchy_pollen_zero_cost_deals_10_and_item_locks_opponent():
    budew = make_card("PRE-004")
    assert budew.hp == 30
    assert budew.retreat == []
    opp_active = make_card("TWM-200")  # Dragapult ex: 320 HP, no Grass weakness

    # Negative case: on Bench cannot attack
    bench_state = make_state(
        PlayerZones(active=[make_card("TWM-128")], bench=[budew]),
        PlayerZones(active=[opp_active]),
    )
    assert budew.get_actions(bench_state) == []

    # Active with 0 energy can use Itchy Pollen
    state = make_state(
        PlayerZones(left=[make_card("SVE-002")], prize=[make_card("SVE-002")], active=[budew]),
        PlayerZones(left=[make_card("SVE-005")], prize=[make_card("SVE-005")], active=[opp_active]),
    )
    actions = budew.get_actions(state)
    assert len(actions) == 1 and isinstance(actions[0], AttackAction)
    assert actions[0].attack.name == "Itchy Pollen"

    list(budew.reduce_action(actions[0], state))
    assert opp_active.hp == 310  # 320 - 10
    assert getattr(state.player2, "itemLockedTurn", False) is True
    assert state.turn == PlayerId.PLAYER2


# =============================================================================
# 9. Hawlucha (SVI-118)
# =============================================================================


@pytest.mark.card("SVI-118")
@pytest.mark.card_coverage(
    "SVI-118",
    "get_actions",
    "reduce_action",
    "choice_flow",
    "negative_case",
    "zone_change",
    "damage",
    "ability",
)
def test_hawlucha_flying_entry_damages_two_benched_pokemon():
    hawlucha = make_card("SVI-118")
    opp_active = make_card("PAF-054")
    opp_b1 = make_card("TWM-128")
    opp_b2 = make_card("SFA-018")
    opp_b3 = make_card("PAF-007")

    state = make_state(
        PlayerZones(hand=[hawlucha], active=[make_card("TWM-128")]),
        PlayerZones(active=[opp_active], bench=[opp_b1, opp_b2, opp_b3]),
    )

    play_action = PlayPokemonAction(PlayerId.PLAYER1, hawlucha, PokemonPosition.BENCH)
    drive_choices(
        hawlucha.reduce_action(play_action, state),
        [lambda _info: [opp_b1, opp_b2]],
    )

    assert hawlucha in state.player1.bench
    assert opp_b1.hp == 60  # 70 - 10
    assert opp_b2.hp == 50  # 60 - 10
    assert opp_b3.hp == 70  # untouched


def test_hawlucha_active_play_no_trigger_wing_attack_and_negative_energy():
    hawlucha = make_card("SVI-118")
    opp_b1 = make_card("TWM-128")
    state = make_state(
        PlayerZones(hand=[hawlucha], left=[make_card("SVE-002")], prize=[make_card("SVE-002")]),
        PlayerZones(
            left=[make_card("SVE-005")],
            prize=[make_card("SVE-005")],
            active=[make_card("PAF-054")],
            bench=[opp_b1],
        ),
    )

    # Playing to Active does not trigger Flying Entry
    list(
        hawlucha.reduce_action(
            PlayPokemonAction(PlayerId.PLAYER1, hawlucha, PokemonPosition.ACTIVE), state
        )
    )
    assert opp_b1.hp == 70

    # Negative: no attack without energy
    assert hawlucha.get_actions(state) == []

    # Wing Attack deals 70 damage
    hawlucha.energy = [CardType.FIGHTING, CardType.COLORLESS, CardType.COLORLESS]
    attack = next(a for a in hawlucha.get_actions(state) if isinstance(a, AttackAction))
    list(hawlucha.reduce_action(attack, state))
    assert state.player2.active[0].hp == 260  # 330 - 70


# =============================================================================
# 10. Bloodmoon Ursaluna ex (TWM-141)
# =============================================================================


@pytest.mark.card("TWM-141")
@pytest.mark.card_coverage(
    "TWM-141",
    "get_actions",
    "reduce_action",
    "negative_case",
    "damage",
    "ability",
)
def test_bloodmoon_ursaluna_ex_seasoned_skill_and_cant_attack_next_turn():
    ursaluna = make_card("TWM-141")
    opp_active = make_card("PAF-054")

    # Opponent has taken 0 prizes (6 remaining) -> needs 5 Colorless
    state = make_state(
        PlayerZones(
            left=[make_card("SVE-002"), make_card("SVE-005"), make_card("SVE-002")],
            prize=[make_card("SVE-002") for _ in range(6)],
            active=[ursaluna],
        ),
        PlayerZones(
            left=[make_card("SVE-005"), make_card("SVE-002"), make_card("SVE-005")],
            prize=[make_card("SVE-005") for _ in range(6)],
            active=[opp_active],
        ),
    )
    assert ursaluna.get_actions(state) == []

    # Opponent has taken 3 prizes (3 remaining) -> needs 2 Colorless
    state.player2.prize = state.player2.prize[:3]
    ursaluna.energy = [CardType.PSYCHIC]
    assert ursaluna.get_actions(state) == []
    ursaluna.energy = [CardType.PSYCHIC, CardType.FIRE]
    assert len(ursaluna.get_actions(state)) == 1

    # Opponent has taken 5 prizes (1 remaining) -> costs 0 Energy!
    state.player2.prize = state.player2.prize[:1]
    ursaluna.energy = []
    actions = ursaluna.get_actions(state)
    assert len(actions) == 1 and actions[0].attack.name == "Blood Moon"

    list(ursaluna.reduce_action(actions[0], state))
    assert opp_active.hp == 90  # 330 - 240
    assert ursaluna.useAttackLastTurn is True
    assert state.turn == PlayerId.PLAYER2

    # Advance opponent's turn back to Player 1 -> Ursaluna STILL can't attack!
    next_turn(state)
    assert state.turn == PlayerId.PLAYER1
    assert ursaluna.useAttackLastTurn is True
    assert ursaluna.get_actions(state) == []

    # End Player 1's turn without attacking -> restriction resets!
    next_turn(state)
    assert ursaluna.useAttackLastTurn is False


def test_bloodmoon_ursaluna_ex_suppressed_by_flutter_mane():
    ursaluna = make_card("TWM-141")
    flutter_mane = make_card("PRE-043")
    state = make_state(
        PlayerZones(active=[ursaluna]),
        PlayerZones(active=[flutter_mane], prize=[make_card("SVE-005")]),  # 5 prizes taken
    )
    # Midnight Fluttering suppresses Seasoned Skill -> 0 energy not enough
    assert ursaluna.get_actions(state) == []


# =============================================================================
# Preset Deck Smoke Tests: dragapult_ex
# =============================================================================


@pytest.mark.card_coverage(
    [
        "TWM-128",
        "TWM-129",
        "TWM-200",
        "SFA-018",
        "SFA-019",
        "SFA-020",
        "SCR-133",
        "TWM-165",
        "TWM-153",
        "PRE-004",
        "SVI-118",
        "TWM-141",
    ],
    "deck_smoke",
)
def test_dragapult_ex_preset_deck_composition_and_games():
    deck = load_deck("dragapult_ex")
    assert len(deck.cards) == 60
    ace_specs = [c for c in deck.cards if getattr(c, "is_ace_spec", False)]
    assert len(ace_specs) == 1

    for opponent_deck in ("charizard_ex", "dragapult_ex"):
        rng = random.Random(42)
        env = PokemonTCG(seed=42, deck1="dragapult_ex", deck2=opponent_deck, record_game=False)
        env.set_seed(42)
        _obs, _reward, done, info = env.reset()
        steps = 0
        for _ in range(150):
            if done:
                break
            actions = info["raw_available_actions"]
            non_pass = [a for a in actions if not isinstance(a, PassTurn)]
            action = (
                rng.choice(non_pass) if (non_pass and rng.random() < 0.85) else rng.choice(actions)
            )
            _obs, _reward, done, info = env.step(action)
            steps += 1
        assert steps >= 100 or done
