from ptcg.core.ability import InstantAbility
from ptcg.core.action import AttackAction, EffectAction, PlayPokemonAction, choose_card_actions
from ptcg.core.attack import Attack
from ptcg.core.card import PokemonCard
from ptcg.core.effect import Effect
from ptcg.core.enums import (
    AbilityType,
    CardType,
    PokemonPosition,
    PokemonRule,
    PokemonType,
    Stage,
)
from ptcg.core.reducer import (
    reduce_attack_action,
    reduce_choose_card_actions,
    reduce_effect_action,
    reduce_play_pokemon_action,
)
from ptcg.utils.utils import (
    check_energy,
    current_player,
    opponent_active,
    opponent_player,
)


class SVI118Hawlucha(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "SVI"
        self.number = "118"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Hawlucha"
        self.hp = 70
        self.pokemonType = PokemonType.NORMAL
        self.pokemonRule = PokemonRule.NONE
        self.stage = Stage.BASIC
        self.cardType = CardType.FIGHTING
        self.retreat = [CardType.COLORLESS]
        self.weakness = [CardType.PSYCHIC]
        self.resistance = []
        self.prize = 1

        self.energy = []
        self.attachment = []
        self.evolveFrom = []
        self.evolved = []

        self.attacks = [
            Attack(
                {
                    "name": "Wing Attack",
                    "damage": 70,
                    "cost": [CardType.FIGHTING, CardType.COLORLESS, CardType.COLORLESS],
                    "text": "",
                }
            )
        ]

        self.ability = [
            InstantAbility(
                {
                    "name": "Flying Entry",
                    "abilityType": AbilityType.INSTANT_ABILITY,
                    "onceUsedPerTurn": False,
                    "text": (
                        "When you play this Pokémon from your hand onto your Bench during your "
                        "turn, you may choose 2 of your opponent's Benched Pokémon and put 1 "
                        "damage counter on each of them."
                    ),
                }
            )
        ]

    def get_actions(self, state):
        actions = []
        targets = opponent_active(state)

        if self.position == PokemonPosition.ACTIVE:
            for attack in self.attacks:
                if check_energy(list(attack.cost), list(self.energy)):
                    actions.extend(
                        [AttackAction(state.turn, self, attack, target) for target in targets]
                    )

        return actions

    def use_ability(self, action, state):
        if isinstance(action, PlayPokemonAction) and action.position == PokemonPosition.BENCH:
            player = current_player(state)
            opponent = opponent_player(state)
            bench = list(opponent.bench)
            if not bench:
                return

            max_targets = min(len(bench), 2)
            tips = (
                f"You used Flying Entry. Choose up to {max_targets} of your opponent's "
                "Benched Pokémon to put 1 damage counter on each."
            )
            actions = choose_card_actions(
                player.id, opponent.id, 0, max_targets, bench, tips=tips, source=self
            )
            chosen_targets = yield from reduce_choose_card_actions(actions, state)
            effect = Effect(1)
            for target in chosen_targets:
                if target in opponent.bench:
                    yield from reduce_effect_action(
                        EffectAction(player.id, self, effect, target), state
                    )

    def reduce_action(self, action, state):
        if isinstance(action, PlayPokemonAction):
            reduce_play_pokemon_action(action, state)
            if action.position == PokemonPosition.BENCH:
                yield from self.use_ability(action, state)

        elif isinstance(action, AttackAction):
            yield from reduce_attack_action(action, state)
