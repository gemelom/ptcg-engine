from ptcg.core.ability import ActiveAbility
from ptcg.core.action import (
    AttackAction,
    EvolvePokemonAction,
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
    reduce_evolve_pokemon_action,
)
from ptcg.utils.utils import (
    check_energy,
    current_all_pokemon,
    current_player,
    move_cards,
    opponent_active,
)


class PAL060Baxcalibur(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "PAL"
        self.number = "060"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Baxcalibur"
        self.hp = 160
        self.pokemonType = PokemonType.NORMAL
        self.pokemonRule = PokemonRule.NONE
        self.stage = Stage.STAGE_2
        self.cardType = CardType.WATER
        self.retreat = [CardType.COLORLESS, CardType.COLORLESS]
        self.weakness = [CardType.METAL]
        self.resistance = []
        self.prize = 1

        self.energy = []
        self.attachment = []
        self.evolveFrom = ["Arctibax", "Frigibax"]
        self.evolved = []

        self.ability = [
            ActiveAbility(
                {
                    "name": "Super Cold",
                    "abilityType": AbilityType.ACTIVE_ABILITY,
                    "onceUsedPerTurn": False,
                    "text": (
                        "As often as you like during your turn, you may attach a Basic {W} "
                        "Energy card from your hand to 1 of your Pokémon."
                    ),
                }
            )
        ]

        self.attacks = [
            Attack(
                {
                    "name": "Buster Tail",
                    "damage": 130,
                    "cost": [CardType.WATER, CardType.WATER, CardType.COLORLESS],
                    "text": "",
                }
            )
        ]

    def _basic_water_in_hand(self, player):
        return [
            card
            for card in player.hand
            if card.superType == SuperType.ENERGY
            and card.energyType == EnergyType.BASIC
            and CardType.WATER in card.provides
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

        if self._basic_water_in_hand(player) and current_all_pokemon(state):
            actions.append(UseAbilityAction(state.turn, self, self.ability[0]))

        return actions

    def reduce_action(self, action, state):
        if isinstance(action, EvolvePokemonAction):
            reduce_evolve_pokemon_action(action, state)

        elif isinstance(action, UseAbilityAction):
            yield from self._super_cold_ability(state)

        elif isinstance(action, AttackAction):
            yield from reduce_attack_action(action, state)

    def _super_cold_ability(self, state):
        player = current_player(state)
        water_energies = self._basic_water_in_hand(player)
        all_pokemon = current_all_pokemon(state)

        if not water_energies or not all_pokemon:
            return

        energy_tips = (
            "You used Super Cold. Choose 1 Basic Water Energy card from your hand to attach."
        )
        energy_actions = choose_card_actions(
            player.id, player.id, 1, 1, water_energies, tips=energy_tips, source=self
        )
        chosen_energy = yield from reduce_choose_card_actions(energy_actions, state)
        if not chosen_energy:
            return
        energy_card = chosen_energy[0]

        target_tips = (
            f"Choose 1 of your Pokémon to attach {energy_card.name} to."
        )
        target_actions = choose_card_actions(
            player.id, player.id, 1, 1, all_pokemon, tips=target_tips, source=self
        )
        chosen_target = yield from reduce_choose_card_actions(target_actions, state)
        if not chosen_target:
            return
        target_pokemon = chosen_target[0]

        target_pokemon.energy.extend(energy_card.provides)
        if target_pokemon.cardPosition == CardPosition.ACTIVE:
            target_pos = (player.id, CardPosition.ACTIVE_ATTACHMENT, target_pokemon.index)
        else:
            target_pos = (player.id, CardPosition.BENCH_ATTACHMENT, target_pokemon.index)
        move_cards(energy_card, (player.id, CardPosition.HAND), target_pos, state)
