import pytest

from ptcg.core.action import PassTurn
from ptcg.core.envs import PokemonTCG
from ptcg.utils.deck_validation import validate_deck
from ptcg.utils.load_deck import load_deck


def _run_smoke(deck_name: str, steps: int = 30) -> None:
    """Load a preset deck vs itself, run up to `steps` steps without error."""
    env = PokemonTCG(seed=42, deck1=deck_name, deck2=deck_name)
    _obs, _reward, done, info = env.reset()

    for _ in range(steps):
        if done:
            break
        actions = info.get("raw_available_actions", [])
        if not actions:
            break
        action = next((a for a in actions if isinstance(a, PassTurn)), actions[0])
        _obs, _reward, done, info = env.step(action)


@pytest.mark.parametrize(
    "deck_name",
    [
        "charizard_ex",
        "chien_pao_ex",
        "dragapult_ex",
        "gardevoir_ex",
        "gholdengo_ex",
        "lugia_archeops",
        "miraidon_ex",
        "raging_bolt_ex",
    ],
)
def test_preset_deck_loads_and_runs(deck_name: str) -> None:
    deck = load_deck(deck_name)
    assert deck.validation_errors() == []
    deck.validate()
    assert deck.is_valid() is True
    _run_smoke(deck_name)


def test_cross_phase_staple_hooks_integration() -> None:
    """Verify Phase 1 engine hooks integrate cleanly with Phase 3 cards."""
    from ptcg.cards.MEW.rigid_band import MEW165RigidBand
    from ptcg.cards.PAF.nest_ball import PAF084NestBall
    from ptcg.cards.PRE.budew import PRE004Budew
    from ptcg.cards.SSP.latias_ex import SSP076LatiasEX
    from ptcg.cards.SVE.basic_fire_energy import SVE002BasicFireEnergy
    from ptcg.cards.TWM.jamming_tower import TWM153JammingTower
    from ptcg.core.action import AttackAction, RetreatAction, UseItemAction
    from ptcg.core.deck import Deck
    from ptcg.core.enums import CardPosition, PlayerId, PokemonPosition
    from ptcg.core.player import Player
    from ptcg.core.state import State
    from ptcg.utils.utils import get_effective_retreat_cost, is_tools_suppressed

    # 1. Budew Itchy Pollen sets opponent.itemLockedTurn and blocks ItemCard in Player.get_actions
    p1 = Player(Deck([]))
    p1.id = PlayerId.PLAYER1
    p2 = Player(Deck([]))
    p2.id = PlayerId.PLAYER2
    budew = PRE004Budew()
    budew.position = PokemonPosition.ACTIVE
    budew.cardPosition = CardPosition.ACTIVE
    p1.active = [budew]

    target = SSP076LatiasEX()
    target.position = PokemonPosition.ACTIVE
    target.cardPosition = CardPosition.ACTIVE
    p2.active = [target]
    p2.hand = [PAF084NestBall()]
    p2.deck = [PRE004Budew()]
    p2.left = list(p2.deck)
    p1.left = [SVE002BasicFireEnergy()]

    state = State(player1=p1, player2=p2, turn=PlayerId.PLAYER1)
    atk_actions = budew.get_actions(state)
    assert len(atk_actions) == 1
    gen = budew.reduce_action(atk_actions[0], state)
    list(gen)
    assert p2.itemLockedTurn is True

    state.turn = PlayerId.PLAYER2
    p2_actions = p2.get_actions(state)
    assert not any(isinstance(a, UseItemAction) for a in p2_actions)

    # 2. Latias ex grants free retreat to Basic Pokemon with 0 energy attached
    bench_mon = PRE004Budew()
    bench_mon.position = PokemonPosition.BENCH
    bench_mon.cardPosition = CardPosition.BENCH
    bench_mon.index = 1
    p2.bench = [bench_mon]
    assert get_effective_retreat_cost(target, state) == []
    assert any(isinstance(a, RetreatAction) for a in p2.get_actions(state))

    # 3. Jamming Tower suppresses attached tool passive abilities
    state.stadium = [TWM153JammingTower()]
    assert is_tools_suppressed(state) is True
    band = MEW165RigidBand()
    band.hasAttached = True
    band.attachedTo = [target]
    target.attachment = [band]
    # Rigid Band should not reduce damage while Jamming Tower is in play
    from ptcg.core.ability_handler import trigger_attack_abilities

    dummy_atk = AttackAction(PlayerId.PLAYER1, budew, budew.attacks[0], target)
    dummy_atk.attack.damage = 50
    state.turn = PlayerId.PLAYER1
    trigger_attack_abilities(dummy_atk, state)
    assert dummy_atk.attack.damage == 50


def test_gardevoir_backwards_compat_alias_loads_and_runs() -> None:
    assert validate_deck("gardevori_ex") == "gardevoir_ex"
    canonical = load_deck("gardevoir_ex")
    aliased = load_deck("gardevori_ex")
    assert [c.id for c in aliased.cards] == [c.id for c in canonical.cards]
    assert aliased.is_valid() is True
    _run_smoke("gardevori_ex", steps=10)
