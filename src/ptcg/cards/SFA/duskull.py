from ptcg.core.action import AttackAction, PlayPokemonAction, choose_card_actions
from ptcg.core.attack import Attack
from ptcg.core.card import PokemonCard
from ptcg.core.enums import (
    CardPosition,
    CardType,
    PokemonPosition,
    PokemonRule,
    PokemonType,
    Stage,
    SuperType,
)
from ptcg.core.reducer import (
    reduce_attack_action,
    reduce_choose_card_actions,
    reduce_play_pokemon_action,
)
from ptcg.utils.utils import (
    auto_end_turn,
    check_energy,
    current_player,
    move_cards,
    opponent_active,
)


class SFA018Duskull(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "SFA"
        self.number = "018"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Duskull"
        self.hp = 60
        self.pokemonType = PokemonType.NORMAL
        self.pokemonRule = PokemonRule.NONE
        self.stage = Stage.BASIC
        self.cardType = CardType.PSYCHIC
        self.retreat = [CardType.COLORLESS]
        self.weakness = [CardType.DARK]
        self.resistance = [CardType.FIGHTING]
        self.prize = 1

        self.energy = []
        self.attachment = []
        self.evolveFrom = []
        self.evolved = []

        self.attacks = [
            Attack(
                {
                    "name": "Come and Get You",
                    "damage": 0,
                    "cost": [CardType.PSYCHIC],
                    "text": "Put up to 3 Duskull from your discard pile onto your Bench.",
                }
            ),
            Attack(
                {
                    "name": "Mumble",
                    "damage": 30,
                    "cost": [CardType.PSYCHIC, CardType.COLORLESS],
                    "text": "",
                }
            ),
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

    def reduce_action(self, action, state):
        if isinstance(action, PlayPokemonAction):
            reduce_play_pokemon_action(action, state)

        elif isinstance(action, AttackAction):
            if action.attack.name == "Come and Get You":
                player = current_player(state)
                duskulls = [
                    card
                    for card in player.discard
                    if card.superType == SuperType.POKEMON and card.name == "Duskull"
                ]
                bench_left = player.benchSize - len(player.bench)
                max_pick = min(len(duskulls), bench_left, 3)

                if max_pick > 0:
                    tips = (
                        f"You used Come and Get You. Choose up to {max_pick} Duskull "
                        "from your discard pile to put onto your Bench."
                    )
                    actions = choose_card_actions(
                        player.id, player.id, 0, max_pick, duskulls, tips=tips, source=self
                    )
                    chosen = yield from reduce_choose_card_actions(actions, state)
                    if chosen and all(card in player.discard for card in chosen):
                        move_cards(
                            chosen,
                            (player.id, CardPosition.DISCARD),
                            (player.id, CardPosition.BENCH),
                            state,
                        )
                        for card in chosen:
                            card.firstTurnPlayed = True

                auto_end_turn(state)
            else:
                yield from reduce_attack_action(action, state)
