from ptcg.core.action import AttackAction, PlayPokemonAction, choose_card_actions
from ptcg.core.attack import Attack
from ptcg.core.card import PokemonCard
from ptcg.core.enums import (
    CardPosition,
    CardType,
    EnergyType,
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
    check_energy,
    current_all_pokemon,
    current_player,
    move_cards,
    opponent_active,
)


class TEF123RagingBoltEX(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "TEF"
        self.number = "123"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Raging Bolt ex"
        self.hp = 240
        self.pokemonType = PokemonType.EX
        self.pokemonRule = PokemonRule.ANCIENT
        self.stage = Stage.BASIC
        self.cardType = CardType.DRAGON
        self.retreat = [CardType.COLORLESS, CardType.COLORLESS, CardType.COLORLESS]
        self.weakness = []
        self.resistance = []
        self.prize = 2

        self.energy = []
        self.attachment = []
        self.evolveFrom = []
        self.evolved = []

        self.attacks = [
            Attack(
                {
                    "name": "Burst Roar",
                    "damage": 0,
                    "cost": [CardType.COLORLESS],
                    "text": "Discard your hand and draw 6 cards.",
                }
            ),
            Attack(
                {
                    "name": "Bellowing Thunder",
                    "damage": 0,
                    "cost": [CardType.LIGHTNING, CardType.FIGHTING],
                    "text": (
                        "You may discard any amount of Basic Energy from your Pokémon. "
                        "This attack does 70 damage for each card you discarded in this way."
                    ),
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
            if action.attack.name == "Burst Roar":
                yield from self._burst_roar_attack(action, state)
            elif action.attack.name == "Bellowing Thunder":
                yield from self._bellowing_thunder_attack(action, state)
            else:
                raise ValueError(f"Invalid attack: {action.attack}")

    def _burst_roar_attack(self, action, state):
        player = current_player(state)

        for card in list(player.hand):
            move_cards(
                card,
                (player.id, CardPosition.HAND),
                (player.id, CardPosition.DISCARD),
                state,
            )

        draw_count = min(6, len(player.left))
        for _ in range(draw_count):
            move_cards(
                player.left[0],
                (player.id, CardPosition.LEFT),
                (player.id, CardPosition.HAND),
                state,
            )

        action.attack.damage = 0
        yield from reduce_attack_action(action, state)

    def _bellowing_thunder_attack(self, action, state):
        player = current_player(state)

        basic_energy_cards = []
        for pokemon in current_all_pokemon(state):
            for card in pokemon.attachment:
                if card.superType == SuperType.ENERGY and card.energyType == EnergyType.BASIC:
                    basic_energy_cards.append(card)

        if basic_energy_cards:
            tips = (
                "You used Bellowing Thunder. You may discard any amount of Basic Energy "
                "from your Pokémon. This attack does 70 damage for each card discarded."
            )
            actions = choose_card_actions(
                player.id,
                player.id,
                0,
                len(basic_energy_cards),
                basic_energy_cards,
                tips=tips,
                source=self,
            )
            chosen_cards = yield from reduce_choose_card_actions(actions, state)

            for energy_card in chosen_cards:
                source_pokemon = None
                for pokemon in current_all_pokemon(state):
                    if energy_card in pokemon.attachment:
                        source_pokemon = pokemon
                        break
                if source_pokemon is not None:
                    if source_pokemon.cardPosition == CardPosition.ACTIVE:
                        source_pos = (player.id, CardPosition.ACTIVE_ATTACHMENT)
                    else:
                        source_pos = (
                            player.id,
                            CardPosition.BENCH_ATTACHMENT,
                            source_pokemon.index,
                        )
                    move_cards(
                        energy_card,
                        source_pos,
                        (player.id, CardPosition.DISCARD),
                        state,
                    )
                    for energy_type in energy_card.provides:
                        if energy_type in source_pokemon.energy:
                            source_pokemon.energy.remove(energy_type)

            action.attack.damage = 70 * len(chosen_cards)
        else:
            action.attack.damage = 0

        yield from reduce_attack_action(action, state)
