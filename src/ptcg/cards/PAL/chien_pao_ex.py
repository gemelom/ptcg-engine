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
    current_all_pokemon,
    current_player,
    move_cards,
    opponent_active,
    shuffle_cards,
)


class PAL061ChienPaoEX(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "PAL"
        self.number = "061"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Chien-Pao ex"
        self.hp = 220
        self.pokemonType = PokemonType.EX
        self.pokemonRule = PokemonRule.NONE
        self.stage = Stage.BASIC
        self.cardType = CardType.WATER
        self.retreat = [CardType.COLORLESS, CardType.COLORLESS]
        self.weakness = [CardType.METAL]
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
                    "name": "Shivery Chill",
                    "abilityType": AbilityType.ACTIVE_ABILITY,
                    "onceUsedPerTurn": True,
                    "text": (
                        "Once during your turn, if this Pokémon is in the Active Spot, you may "
                        "search your deck for up to 2 Basic {W} Energy cards, reveal them, and "
                        "put them into your hand. Then, shuffle your deck."
                    ),
                }
            )
        ]

        self.attacks = [
            Attack(
                {
                    "name": "Hail Blade",
                    "damage": 0,
                    "cost": [CardType.WATER, CardType.WATER],
                    "text": (
                        "You may discard any amount of {W} Energy from your Pokémon. "
                        "This attack does 60 damage for each card you discarded in this way."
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

            if not self.abilityUsed:
                actions.append(UseAbilityAction(state.turn, self, self.ability[0]))

        return actions

    def reduce_action(self, action, state):
        if isinstance(action, PlayPokemonAction):
            reduce_play_pokemon_action(action, state)

        elif isinstance(action, UseAbilityAction):
            yield from self._shivery_chill_ability(state)

        elif isinstance(action, AttackAction):
            yield from self._hail_blade_attack(action, state)

    def _shivery_chill_ability(self, state):
        player = current_player(state)
        water_energies = [
            card
            for card in player.left
            if card.superType == SuperType.ENERGY
            and card.energyType == EnergyType.BASIC
            and CardType.WATER in card.provides
        ]

        if water_energies:
            tips = (
                "You used Shivery Chill. Choose up to 2 Basic Water Energy cards from your "
                "deck to put into your hand."
            )
            actions = choose_card_actions(
                player.id,
                player.id,
                0,
                min(2, len(water_energies)),
                water_energies,
                tips=tips,
                source=self,
            )
            chosen = yield from reduce_choose_card_actions(actions, state)
            if chosen:
                move_cards(
                    chosen,
                    (player.id, CardPosition.LEFT),
                    (player.id, CardPosition.HAND),
                    state,
                )

        shuffle_cards(player.left)
        self.abilityUsed = True

    def _hail_blade_attack(self, action, state):
        player = current_player(state)

        water_energy_cards = []
        for pokemon in current_all_pokemon(state):
            for card in pokemon.attachment:
                if card.superType == SuperType.ENERGY and CardType.WATER in card.provides:
                    water_energy_cards.append(card)

        if water_energy_cards:
            tips = (
                "You used Hail Blade. You may discard any amount of Water Energy from your "
                "Pokémon. This attack does 60 damage for each card discarded."
            )
            actions = choose_card_actions(
                player.id,
                player.id,
                0,
                len(water_energy_cards),
                water_energy_cards,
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

            action.attack.damage = 60 * len(chosen_cards)
        else:
            action.attack.damage = 0

        yield from reduce_attack_action(action, state)
