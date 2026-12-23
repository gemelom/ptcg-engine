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
from ptcg.utils.utils import (
    check_energy,
    current_player,
    is_active_ability_suppressed,
    opponent_active,
    opponent_player,
)


class TWM141BloodmoonUrsalunaEX(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "TWM"
        self.number = "141"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Bloodmoon Ursaluna ex"
        self.hp = 260
        self.pokemonType = PokemonType.EX
        self.pokemonRule = PokemonRule.NONE
        self.stage = Stage.BASIC
        self.cardType = CardType.COLORLESS
        self.retreat = [CardType.COLORLESS, CardType.COLORLESS, CardType.COLORLESS]
        self.weakness = [CardType.FIGHTING]
        self.resistance = []
        self.prize = 2

        self.energy = []
        self.attachment = []
        self.evolveFrom = []
        self.evolved = []

        self.attacks = [
            Attack(
                {
                    "name": "Blood Moon",
                    "damage": 240,
                    "cost": [
                        CardType.COLORLESS,
                        CardType.COLORLESS,
                        CardType.COLORLESS,
                        CardType.COLORLESS,
                        CardType.COLORLESS,
                    ],
                    "text": "During your next turn, this Pokémon can't attack.",
                }
            )
        ]

        self.useAttackLastTurn = False
        self.ability = [
            PassiveAbility(
                {
                    "name": "Seasoned Skill",
                    "abilityType": AbilityType.PASSIVE_ABILITY,
                    "abilityTrigger": AbilityTrigger.OTHER,
                    "onceUsedPerTurn": False,
                    "text": (
                        "Blood Moon attacks used by this Pokémon cost {C} less for each "
                        "Prize card your opponent has taken."
                    ),
                }
            )
        ]

    def _effective_blood_moon_cost(self, state):
        base_cost = list(self.attacks[0].cost)
        if is_active_ability_suppressed(current_player(state), state):
            return base_cost
        opponent = opponent_player(state)
        prizes_taken = max(0, 6 - len(opponent.prize))
        for _ in range(prizes_taken):
            if CardType.COLORLESS not in base_cost:
                break
            base_cost.remove(CardType.COLORLESS)
        return base_cost

    def get_actions(self, state):
        actions = []
        targets = opponent_active(state)

        if self.position == PokemonPosition.ACTIVE and not self.useAttackLastTurn:
            for attack in self.attacks:
                effective_cost = (
                    self._effective_blood_moon_cost(state)
                    if attack.name == "Blood Moon"
                    else list(attack.cost)
                )
                if check_energy(effective_cost, list(self.energy)):
                    actions.extend(
                        [AttackAction(state.turn, self, attack, target) for target in targets]
                    )

        return actions

    def reduce_action(self, action, state):
        if isinstance(action, PlayPokemonAction):
            reduce_play_pokemon_action(action, state)

        elif isinstance(action, AttackAction):
            yield from reduce_attack_action(action, state)
            if action.attack.name == "Blood Moon":
                self.useAttackLastTurn = True
