from ptcg.core.ability import PassiveAbility
from ptcg.core.action import AttackAction, PlayPokemonAction
from ptcg.core.attack import Attack
from ptcg.core.card import PokemonCard
from ptcg.core.enums import (
    AbilityTrigger,
    AbilityType,
    CardType,
    PokemonPosition,
    PokemonRule,
    PokemonType,
    Stage,
)
from ptcg.core.reducer import reduce_attack_action, reduce_play_pokemon_action
from ptcg.utils.utils import check_energy, opponent_active


class SSP076LatiasEX(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "SSP"
        self.number = "076"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Latias ex"
        self.hp = 210
        self.pokemonType = PokemonType.EX
        self.pokemonRule = PokemonRule.NONE
        self.stage = Stage.BASIC
        self.cardType = CardType.PSYCHIC
        self.retreat = [CardType.COLORLESS, CardType.COLORLESS]
        self.weakness = [CardType.DARK]
        self.resistance = [CardType.FIGHTING]
        self.prize = 2

        self.energy = []
        self.attachment = []
        self.evolveFrom = []
        self.evolved = []

        self.grants_free_basic_retreat = True
        self.useAttackLastTurn = False
        self.attackDisabledTurns = 0

        self.ability = [
            PassiveAbility(
                {
                    "name": "Skyliner",
                    "abilityType": AbilityType.PASSIVE_ABILITY,
                    "abilityTrigger": AbilityTrigger.RETREAT,
                    "onceUsedPerTurn": False,
                    "text": "Your Basic Pokémon in play have no Retreat Cost.",
                }
            )
        ]

        self.attacks = [
            Attack(
                {
                    "name": "Eon Blade",
                    "damage": 200,
                    "cost": [CardType.PSYCHIC, CardType.PSYCHIC, CardType.COLORLESS],
                    "text": "During your next turn, this Pokémon can't attack.",
                }
            )
        ]

    def get_actions(self, state):
        actions = []
        targets = opponent_active(state)

        if (
            self.position == PokemonPosition.ACTIVE
            and not self.useAttackLastTurn
            and self.attackDisabledTurns <= 0
        ):
            for attack in self.attacks:
                if check_energy(list(attack.cost), list(self.energy)):
                    actions.extend(
                        [AttackAction(state.turn, self, attack, target) for target in targets]
                    )

        return actions

    def reduce_action(self, action, state):
        if isinstance(action, PlayPokemonAction):
            reduce_play_pokemon_action(action, state)

        elif isinstance(action, AttackAction):
            self.useAttackLastTurn = True
            if action.attack.name == "Eon Blade":
                self.attackDisabledTurns = 2
            yield from reduce_attack_action(action, state)

    def reset_turn_stats(self):
        if self.attackDisabledTurns > 0:
            self.attackDisabledTurns -= 1
