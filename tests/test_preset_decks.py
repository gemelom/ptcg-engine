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
    ["charizard_ex", "gardevoir_ex", "gholdengo_ex", "lugia_archeops", "miraidon_ex"],
)
def test_preset_deck_loads_and_runs(deck_name: str) -> None:
    deck = load_deck(deck_name)
    assert deck.validate() == []
    assert deck.is_valid() is True
    _run_smoke(deck_name)


def test_gardevoir_backwards_compat_alias_loads_and_runs() -> None:
    assert validate_deck("gardevori_ex") == "gardevoir_ex"
    canonical = load_deck("gardevoir_ex")
    aliased = load_deck("gardevori_ex")
    assert [c.id for c in aliased.cards] == [c.id for c in canonical.cards]
    assert aliased.is_valid() is True
    _run_smoke("gardevori_ex", steps=10)
