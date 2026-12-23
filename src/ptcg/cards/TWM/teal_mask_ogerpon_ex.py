from ptcg.core.ability import ActiveAbility
from ptcg.core.action import (
    AttackAction,
    PlayPokemonAction,
    UseAbilityAction,
    choose_card_actions,
)
from ptcg.core.attack import Attack
from ptcg.core.card import PokemonCard
from ptcg.core.enums import (
    AbilityType,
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
    current_player,
    move_cards,
    opponent_active,
)


class TWM025TealMaskOgerponEX(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "TWM"
        self.number = "025"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Teal Mask Ogerpon ex"
        self.hp = 210
        self.pokemonType = PokemonType.EX
        self.pokemonRule = PokemonRule.TERA
        self.stage = Stage.BASIC
        self.cardType = CardType.GRASS
        self.retreat = [CardType.COLORLESS]
        self.weakness = [CardType.FIRE]
        self.resistance = []
        self.prize = 2

        self.energy = []
        self.attachment = []
        self.evolveFrom = []
        self.evolved = []

        self.abilityUsed = False
        self.ability = [
            ActiveAbility(
                {
                    "name": "Teal Dance",
                    "abilityType": AbilityType.ACTIVE_ABILITY,
                    "onceUsedPerTurn": True,
                    "text": (
                        "Once during your turn, you may attach a Basic {G} Energy card from "
                        "your hand to this Pokémon. If you attached Energy to a Pokémon in "
                        "this way, draw a card."
                    ),
                }
            )
        ]

        self.attacks = [
            Attack(
                {
                    "name": "Myriad Leaf Shower",
                    "damage": 30,
                    "cost": [CardType.GRASS, CardType.GRASS, CardType.GRASS],
                    "text": (
                        "This attack does 30 more damage for each Energy attached to both "
                        "Active Pokémon."
                    ),
                }
            )
        ]

    def _basic_grass_in_hand(self, player):
        return [
            card
            for card in player.hand
            if card.superType == SuperType.ENERGY
            and card.energyType == EnergyType.BASIC
            and CardType.GRASS in card.provides
        ]

    def get_actions(self, state):
        actions = []
        player = current_player(state)
        targets = opponent_active(state)

        if self.position == PokemonPosition.ACTIVE:
            for attack in self.attacks:
                if check_energy(list(attack.cost), list(self.energy)):
                    actions.extend(
                        [AttackAction(state.turn, self, attack, target) for target in targets]
                    )

        if not self.abilityUsed and self._basic_grass_in_hand(player):
            actions.append(UseAbilityAction(state.turn, self, self.ability[0]))

        return actions

    def reduce_action(self, action, state):
        if isinstance(action, PlayPokemonAction):
            reduce_play_pokemon_action(action, state)

        elif isinstance(action, UseAbilityAction):
            yield from self._teal_dance_ability(state)

        elif isinstance(action, AttackAction):
            total_energy = len(self.energy) + len(action.target.energy)
            action.attack.damage = 30 + 30 * total_energy
            yield from reduce_attack_action(action, state)

    def _teal_dance_ability(self, state):
        player = current_player(state)
        grass_energies = self._basic_grass_in_hand(player)

        if not grass_energies:
            return

        tips = (
            "You used Teal Dance. Choose 1 Basic Grass Energy card from your hand to attach "
            "to this Pokémon, then draw a card."
        )
        actions = choose_card_actions(
            player.id, player.id, 1, 1, grass_energies, tips=tips, source=self
        )
        chosen = yield from reduce_choose_card_actions(actions, state)

        if chosen:
            energy_card = chosen[0]
            self.energy.extend(energy_card.provides)
            if self.cardPosition == CardPosition.ACTIVE:
                target_pos = (player.id, CardPosition.ACTIVE_ATTACHMENT, self.index)
            else:
                target_pos = (player.id, CardPosition.BENCH_ATTACHMENT, self.index)
            move_cards(energy_card, (player.id, CardPosition.HAND), target_pos, state)

            if player.left:
                move_cards(
                    player.left[0],
                    (player.id, CardPosition.LEFT),
                    (player.id, CardPosition.HAND),
                    state,
                )

            self.abilityUsed = True
