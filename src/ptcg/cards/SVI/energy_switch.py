from ptcg.core.action import UseItemAction, choose_card_actions
from ptcg.core.card import ItemCard
from ptcg.core.enums import CardPosition, CardType, EnergyType, SuperType
from ptcg.core.reducer import reduce_choose_card_actions
from ptcg.utils.utils import current_all_pokemon, current_player, move_cards


class SVI173EnergySwitch(ItemCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "SVI"
        self.number = "173"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Energy Switch"
        self.cardType = CardType.NONE
        self.text = "Move a Basic Energy from 1 of your Pokémon to another of your Pokémon."

    def _basic_energies_on(self, pokemon):
        return [
            card
            for card in pokemon.attachment
            if card.superType == SuperType.ENERGY and card.energyType == EnergyType.BASIC
        ]

    def _source_pokemon_candidates(self, state):
        return [
            pokemon
            for pokemon in current_all_pokemon(state)
            if self._basic_energies_on(pokemon)
        ]

    def get_actions(self, state):
        if len(current_all_pokemon(state)) < 2:
            return []
        if not self._source_pokemon_candidates(state):
            return []
        return [UseItemAction(state.turn, self)]

    def reduce_action(self, action, state):
        if isinstance(action, UseItemAction):
            player = current_player(state)

            move_cards(
                self,
                (player.id, CardPosition.HAND),
                (player.id, CardPosition.DISCARD),
                state,
            )

            all_pokemon = current_all_pokemon(state)
            source_candidates = self._source_pokemon_candidates(state)
            if len(all_pokemon) < 2 or not source_candidates:
                return

            tips = (
                "You used Energy Switch. Choose 1 of your Pokémon to move a Basic Energy from."
            )
            src_actions = choose_card_actions(
                player.id, player.id, 1, 1, source_candidates, tips=tips, source=self
            )
            chosen_source = yield from reduce_choose_card_actions(src_actions, state)
            source_pokemon = chosen_source[0]

            energy_candidates = self._basic_energies_on(source_pokemon)
            energy_tips = (
                f"Choose 1 Basic Energy attached to {source_pokemon.name} to move."
            )
            energy_actions = choose_card_actions(
                player.id, player.id, 1, 1, energy_candidates, tips=energy_tips, source=self
            )
            chosen_energy = yield from reduce_choose_card_actions(energy_actions, state)
            energy_card = chosen_energy[0]

            target_candidates = [p for p in all_pokemon if p is not source_pokemon]
            target_tips = (
                f"Choose another of your Pokémon to move {energy_card.name} to."
            )
            target_actions = choose_card_actions(
                player.id, player.id, 1, 1, target_candidates, tips=target_tips, source=self
            )
            chosen_target = yield from reduce_choose_card_actions(target_actions, state)
            target_pokemon = chosen_target[0]

            if source_pokemon.cardPosition == CardPosition.ACTIVE:
                source_pos = (player.id, CardPosition.ACTIVE_ATTACHMENT)
            else:
                source_pos = (player.id, CardPosition.BENCH_ATTACHMENT, source_pokemon.index)

            if target_pokemon.cardPosition == CardPosition.ACTIVE:
                target_pos = (player.id, CardPosition.ACTIVE_ATTACHMENT, target_pokemon.index)
            else:
                target_pos = (player.id, CardPosition.BENCH_ATTACHMENT, target_pokemon.index)

            move_cards(energy_card, source_pos, target_pos, state)

            for energy_type in energy_card.provides:
                if energy_type in source_pokemon.energy:
                    source_pokemon.energy.remove(energy_type)
            target_pokemon.energy.extend(energy_card.provides)
