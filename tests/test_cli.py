"""Tests for the upgraded ptcg CLI and card scaffolding script."""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from ptcg import cli
from ptcg.console.model import SessionResult
from ptcg.core.card import EnergyCard, PokemonCard, TrainerCard
from ptcg.core.enums import CardType, PlayerId
from tests.helpers.cards import make_card
from tests.helpers.state_builder import PlayerZones, make_state

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"


def _load_script_module(script_name: str):
    path = SCRIPTS_DIR / script_name
    spec = importlib.util.spec_from_file_location(script_name.removesuffix(".py"), path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# =============================================================================
# Backwards-Compatible Default CLI & `ptcg run`
# =============================================================================


def test_build_parser_backwards_compatible():
    parser = cli.build_parser()
    args = parser.parse_args(
        [
            "--deck1",
            "charizard_ex",
            "--deck2",
            "miraidon_ex",
            "--seed",
            "7",
            "--policy",
            "random",
            "--max-steps",
            "50",
            "--record",
            "--verbose",
            "--quiet",
        ]
    )
    assert args.deck1 == "charizard_ex"
    assert args.deck2 == "miraidon_ex"
    assert args.seed == 7
    assert args.policy == "random"
    assert args.max_steps == 50
    assert args.record is True
    assert args.verbose is True
    assert args.quiet is True


def test_default_quiet_simulation(capsys):
    rc = cli.main(["--quiet", "--seed", "1"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "Game finished in" in out
    assert "Winner:" in out


def test_default_max_steps_stop(capsys):
    rc = cli.main(["--quiet", "--seed", "1", "--max-steps", "5"])
    out = capsys.readouterr().out
    assert rc == 1
    assert "Stopped after 5 steps without a winner." in out


def test_run_subcommand_random_policy(capsys):
    rc = cli.main(["run", "--quiet", "--seed", "2", "--policy", "random", "--max-steps", "10"])
    out = capsys.readouterr().out
    assert rc in (0, 1)
    assert out.strip() != ""


# =============================================================================
# `ptcg cards`
# =============================================================================


def test_cards_list_and_filters(capsys):
    rc = cli.main(["cards", "--set", "paf", "--type", "pokemon"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "PAF-054" in out
    assert "Charizard ex" in out
    assert "Total:" in out


@pytest.mark.parametrize(
    "card_type,expected_id",
    [
        ("pokemon", "PAF-054"),
        ("trainer", "PAL-188"),
        ("energy", "SVE-002"),
        ("item", "PAL-188"),
        ("supporter", "PAL-265"),
        ("tool", "SVI-169"),
        ("stadium", "PAL-171"),
        ("basic", "SVE-002"),
        ("special", "PAL-190"),
    ],
)
def test_cards_type_filters_json(card_type: str, expected_id: str, capsys):
    rc = cli.main(["cards", "--type", card_type, "--json"])
    out = capsys.readouterr().out
    assert rc == 0
    data = json.loads(out)
    assert isinstance(data, list)
    ids = {entry["id"] for entry in data}
    assert expected_id in ids
    for entry in data:
        assert {"id", "name", "type", "set", "number", "super_type", "subtype"} <= set(entry)


def test_cards_search_and_empty_result(capsys):
    rc = cli.main(["cards", "--search", "charizard", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert len(data) >= 1
    assert all("charizard" in c["name"].lower() or "charizard" in c["id"].lower() for c in data)

    rc_empty = cli.main(["cards", "--search", "definitely_not_a_real_card_xyz"])
    out_empty = capsys.readouterr().out
    assert rc_empty == 0
    assert "No cards found" in out_empty


# =============================================================================
# `ptcg decks`
# =============================================================================


def test_decks_list(capsys):
    rc = cli.main(["decks"])
    out = capsys.readouterr().out
    assert rc == 0
    for expected in (
        "charizard_ex",
        "chien_pao_ex",
        "dragapult_ex",
        "gardevoir_ex",
        "gholdengo_ex",
        "lugia_archeops",
        "miraidon_ex",
        "raging_bolt_ex",
    ):
        assert expected in out


def test_decks_check_valid_bundled_deck(capsys):
    rc = cli.main(["decks", "--check", "charizard_ex"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "Status: VALID" in out
    assert "Total cards: 60 (Found: 60, Missing: 0)" in out
    assert "[PASS] Deck size == 60" in out
    assert "[PASS] At least 1 Basic Pokemon" in out
    assert "[PASS] Copy limit" in out


def test_decks_check_invalid_deck(tmp_path: Path, capsys):
    bad_deck = tmp_path / "invalid_deck.txt"
    bad_deck.write_text(
        "# Comment line should be ignored\n"
        "Pokémon: 6\n"
        "5 Charizard ex PAF 54\n"
        "1 MissingMon XXX 999\n"
        "Trainer: 2\n"
        "2 Super Rod PAL 188\n"
        "bad line format\n"
        "Energy: 10\n"
        "10 Basic Fire Energy SVE 2\n",
        encoding="utf-8",
    )

    rc = cli.main(["decks", "--check", str(bad_deck)])
    out = capsys.readouterr().out
    assert rc == 1
    assert "Status: INVALID" in out
    assert "Total cards: 18 (Found: 17, Missing: 1)" in out
    assert "[FAIL] Deck size == 60" in out
    assert "[FAIL] All cards implemented" in out
    assert "[FAIL] At least 1 Basic Pokemon (got 0)" in out
    assert "[FAIL] Copy limit" in out
    assert "[FAIL] Line format valid" in out
    assert "XXX-999" in out
    assert "Charizard ex: 5 copies" in out
    # Basic energy (10 copies) must NOT trigger a copy-limit violation
    assert "Fire Energy: 10 copies" not in out


def test_decks_check_missing_file(capsys):
    rc = cli.main(["decks", "--check", "does_not_exist_deck_xyz"])
    out = capsys.readouterr().out
    assert rc == 1
    assert "Error:" in out


# =============================================================================
# `ptcg bench`
# =============================================================================


def test_bench_small_run(capsys):
    rc = cli.main(
        ["bench", "--games", "3", "--seed", "0", "--policy", "first", "--max-steps", "500"]
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "seeds=0..2" in out
    assert "P1 wins" in out
    assert "P2 wins" in out
    assert "Draws/Timeouts" in out
    assert "Errors" in out
    assert "Avg steps" in out
    assert "%" in out


def test_bench_random_and_invalid_games(capsys):
    rc = cli.main(
        ["bench", "--games", "3", "--seed", "10", "--policy", "random", "--max-steps", "100"]
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "policy=random" in out

    rc_bad = cli.main(["bench", "--games", "0"])
    out_bad = capsys.readouterr().out
    assert rc_bad == 1
    assert "--games must be at least 1" in out_bad


# =============================================================================
# `ptcg play` & `--policy human` & Board Renderer
# =============================================================================


def test_format_board_state_shows_hp_damage_energy_tools_stadium_hand():
    active = make_card("PAF-007")  # Charmander (70 HP)
    assert isinstance(active, PokemonCard)
    active.hp -= 20
    active.energy = [CardType.FIRE, CardType.FIRE]
    tool = make_card("SVI-169")  # Defiance Band
    active.attachment = [tool]

    bench = make_card("MEW-016")  # Pidgey
    opp_active = make_card("PAF-007")
    hand_card = make_card("PAL-188")  # Super Rod
    stadium = make_card("PAL-171")  # Artazon
    prizes = [make_card("SVE-002") for _ in range(6)]

    state = make_state(
        PlayerZones(active=[active], bench=[bench], hand=[hand_card], prize=prizes),
        PlayerZones(active=[opp_active], prize=prizes[:4]),
        turn=PlayerId.PLAYER1,
    )
    state.turn_number = 3
    state.stadium = [stadium]  # type: ignore[list-item]

    rendered = cli.format_board_state(state, viewer=PlayerId.PLAYER1)
    assert "Turn 3" in rendered
    assert "Stadium: Artazon" in rendered
    assert "Prizes: 6" in rendered
    assert "Prizes: 4" in rendered
    assert "Charmander (HP 50/70, dmg 20)" in rendered
    assert "Energy: Fire x2" in rendered
    assert "Tools: Defiance Band" in rendered
    assert "Pidgey" in rendered
    assert "Hand (1): Super Rod" in rendered


def test_play_interactive_commands_and_quit(monkeypatch, capsys):
    # First prompt: help -> state -> invalid text -> out of range -> zero -> blank -> choose 1
    # Next human prompt: quit
    inputs = iter(["h", "s", "not_a_number", "999", "0", "", "1", "q"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(inputs))

    args = argparse.Namespace(
        deck1=None,
        deck2=None,
        seed=1,
        opponent="first",
        max_steps=1000,
    )
    rc = cli.play(args)
    out = capsys.readouterr().out
    assert rc == 0
    assert "Commands:" in out
    assert "Invalid input 'not_a_number'" in out
    assert "Choice 999 is out of range" in out
    assert "Choice 0 is out of range" in out
    assert "Please enter a number" in out
    assert "[Opponent]" in out
    assert "Quit interactive match" in out


def test_run_policy_human_and_eof(monkeypatch, capsys):
    inputs = iter(["help", "state", "1", "quit"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(inputs))

    rc = cli.main(["run", "--policy", "human", "--seed", "1"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "Legal actions:" in out
    assert "Game quit after 1 steps." in out

    # EOFError should exit cleanly without raising
    def raise_eof(_prompt: str = "") -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", raise_eof)
    rc_eof = cli.main(["--policy", "human", "--seed", "1"])
    out_eof = capsys.readouterr().out
    assert rc_eof == 0
    assert "Exiting game." in out_eof


# =============================================================================
# `scripts/new_card.py`
# =============================================================================


@pytest.mark.parametrize(
    "card_type,name,expected_base",
    [
        ("pokemon", "Test Chu ex", PokemonCard),
        ("item", "Test Ball", TrainerCard),
        ("supporter", "Boss's Test", TrainerCard),
        ("tool", "Test Belt", TrainerCard),
        ("stadium", "Test Arena", TrainerCard),
        ("energy", "Test Energy", EnergyCard),
    ],
)
def test_new_card_scaffolds_all_types(
    card_type: str,
    name: str,
    expected_base: type,
    tmp_path: Path,
    capsys,
):
    new_card = _load_script_module("new_card.py")
    coverage_mod = _load_script_module("card_test_coverage.py")

    rc = new_card.main(
        [
            "--type",
            card_type,
            "--set",
            "twm",
            "--number",
            "7",
            "--name",
            name,
            "--output-dir",
            str(tmp_path),
        ]
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "Created card file:" in out
    assert "Created test file:" in out

    slug = new_card.slugify(name)
    card_file = tmp_path / "src" / "ptcg" / "cards" / "TWM" / f"{slug}.py"
    test_file = tmp_path / "tests" / "cards" / f"test_twm_{slug}.py"
    assert card_file.exists()
    assert test_file.exists()

    # Both generated files must be syntactically valid Python
    card_src = card_file.read_text(encoding="utf-8")
    test_src = test_file.read_text(encoding="utf-8")
    ast.parse(card_src)
    ast.parse(test_src)

    # Test template must include proper pytest markers discoverable by card_test_coverage.py
    assert '@pytest.mark.card("TWM-007")' in test_src
    assert '@pytest.mark.card_coverage("TWM-007"' in test_src
    original_root = coverage_mod.ROOT
    try:
        coverage_mod.ROOT = tmp_path
        hits = coverage_mod.collect_marker_hits(tmp_path / "tests")
        assert "TWM-007" in hits
        assert len(hits["TWM-007"]) == 1
        assert "metadata" in hits["TWM-007"][0].features
    finally:
        coverage_mod.ROOT = original_root

    # Dynamically import the generated card class and verify metadata contracts
    spec = importlib.util.spec_from_file_location(f"generated_{slug}", card_file)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class_name = new_card.make_class_name("TWM", "007", name)
    card_cls = getattr(mod, class_name)
    card = card_cls()
    assert isinstance(card, expected_base)
    assert card.id == "TWM-007"
    assert card.name == name
    assert card.set_name == "TWM"
    assert card.number == "007"
    assert card.get_info()["name"] == name


def test_new_card_dry_run_and_overwrite_protection(tmp_path: Path, capsys):
    new_card = _load_script_module("new_card.py")

    rc = new_card.main(
        [
            "--type",
            "item",
            "--set",
            "SVI",
            "--number",
            "42",
            "--name",
            "Dry Run Potion",
            "--dry-run",
            "--output-dir",
            str(tmp_path),
        ]
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "[dry-run]" in out
    assert not (tmp_path / "src").exists()
    assert not (tmp_path / "tests").exists()

    # First real write succeeds
    rc_create = new_card.main(
        [
            "--type",
            "item",
            "--set",
            "SVI",
            "--number",
            "42",
            "--name",
            "Dry Run Potion",
            "--output-dir",
            str(tmp_path),
        ]
    )
    assert rc_create == 0

    # Second write without --force refuses to overwrite
    rc_dup = new_card.main(
        [
            "--type",
            "item",
            "--set",
            "SVI",
            "--number",
            "42",
            "--name",
            "Dry Run Potion",
            "--output-dir",
            str(tmp_path),
        ]
    )
    out_dup = capsys.readouterr().out
    assert rc_dup == 1
    assert "already exist" in out_dup

    # With --force succeeds
    rc_force = new_card.main(
        [
            "--type",
            "item",
            "--set",
            "SVI",
            "--number",
            "42",
            "--name",
            "Dry Run Potion",
            "--output-dir",
            str(tmp_path),
            "--force",
        ]
    )
    assert rc_force == 0


# =============================================================================
# `ptcg play` (Rich interactive console dispatch)
# =============================================================================


def test_play_parser_uses_confirmed_defaults():
    args = cli.build_play_parser().parse_args([])

    assert args.deck is None
    assert args.opponent_deck is None
    assert args.opponent_policy == "random"
    assert args.seed == 0
    assert args.max_steps == 1000


def test_main_dispatches_play_subcommand(monkeypatch):
    captured = {}

    def fake_run_interactive(config, terminal):
        captured["config"] = config
        captured["terminal"] = terminal
        return SessionResult(status="finished", steps=3, reward=1.0, winner="player1")

    monkeypatch.setattr("ptcg.console.run_interactive", fake_run_interactive)

    exit_code = cli.main(
        [
            "play",
            "--deck",
            "charizard_ex",
            "--opponent-deck",
            "miraidon_ex",
            "--opponent-policy",
            "first",
            "--seed",
            "7",
        ]
    )

    assert exit_code == 0
    assert captured["config"].deck == "charizard_ex"
    assert captured["config"].opponent_deck == "miraidon_ex"
    assert captured["config"].opponent_policy == "first"
    assert captured["config"].seed == 7


def test_main_keeps_legacy_simulation_dispatch(monkeypatch):
    captured = {}

    def fake_run(args):
        captured["args"] = args
        return 17

    monkeypatch.setattr(cli, "run", fake_run)

    exit_code = cli.main(["--deck1", "charizard_ex", "--policy", "first", "--quiet"])

    assert exit_code == 17
    assert captured["args"].deck1 == "charizard_ex"
    assert captured["args"].policy == "first"
    assert captured["args"].quiet is True


def test_play_parser_rejects_a_non_positive_step_limit():
    with pytest.raises(SystemExit):
        cli.build_play_parser().parse_args(["--max-steps", "0"])
