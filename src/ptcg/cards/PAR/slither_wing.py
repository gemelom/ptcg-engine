from ptcg.core.action import AttackAction, PlayPokemonAction
from ptcg.core.attack import Attack
from ptcg.core.card import PokemonCard
from ptcg.core.enums import (
    CardPosition,
    CardType,
    PokemonPosition,
    PokemonRule,
    PokemonType,
    Stage,
)
from ptcg.core.reducer import reduce_attack_action, reduce_play_pokemon_action
from ptcg.utils.utils import (
    check_energy,
    move_cards,
    opponent_active,
    opponent_player,
)


class PAR107SlitherWing(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "PAR"
        self.number = "107"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Slither Wing"
        self.hp = 140
        self.pokemonType = PokemonType.NORMAL
        self.pokemonRule = PokemonRule.ANCIENT
        self.stage = Stage.BASIC
        self.cardType = CardType.FIGHTING
        self.retreat = [CardType.COLORLESS, CardType.COLORLESS, CardType.COLORLESS]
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
                    "name": "Stomp Off",
                    "damage": 0,
                    "cost": [CardType.FIGHTING],
                    "text": "Discard the top card of your opponent's deck.",
                }
            ),
            Attack(
                {
                    "name": "Burning Charge",
                    "damage": 120,
                    "cost": [CardType.FIGHTING, CardType.FIGHTING],
                    "text": "",
                }
            ),
        ]
        self.ability = []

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

    def reduce_action(self, action, state):
        if isinstance(action, PlayPokemonAction):
            reduce_play_pokemon_action(action, state)

        elif isinstance(action, AttackAction):
            if action.attack.name == "Stomp Off":
                opponent = opponent_player(state)
                if opponent.left:
                    move_cards(
                        opponent.left[0],
                        (opponent.id, CardPosition.LEFT),
                        (opponent.id, CardPosition.DISCARD),
                        state,
                    )
                yield from reduce_attack_action(action, state)
            else:
                yield from reduce_attack_action(action, state)
