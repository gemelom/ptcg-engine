from ptcg.core.action import UseSupporterAction, choose_card_actions
from ptcg.core.card import SupporterCard
from ptcg.core.enums import (
    CardPosition,
    CardType,
    EnergyType,
    PokemonRule,
    SuperType,
)
from ptcg.core.reducer import reduce_choose_card_actions
from ptcg.utils.utils import current_all_pokemon, current_player, move_cards


class PAR170ProfessorSadasVitality(SupporterCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "PAR"
        self.number = "170"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Professor Sada's Vitality"
        self.cardType = CardType.NONE
        self.text = (
            "Choose up to 2 of your Ancient Pokémon and attach a Basic Energy card from your "
            "discard pile to each of them. If you attached any Energy in this way, draw 3 cards."
        )

    def _ancient_pokemon(self, state):
        return [
            pokemon
            for pokemon in current_all_pokemon(state)
            if pokemon.pokemonRule == PokemonRule.ANCIENT
        ]

    def _discard_basic_energy(self, player):
        return [
            card
            for card in player.discard
            if card.superType == SuperType.ENERGY and card.energyType == EnergyType.BASIC
        ]

    def get_actions(self, state):
        player = current_player(state)
        if player.supporterPlayedTurn:
            return []
        if not self._ancient_pokemon(state) or not self._discard_basic_energy(player):
            return []
        return [UseSupporterAction(state.turn, self)]

    def reduce_action(self, action, state):
        if isinstance(action, UseSupporterAction):
            player = current_player(state)
            player.supporterPlayedTurn = True

            move_cards(
                self,
                (player.id, CardPosition.HAND),
                (player.id, CardPosition.DISCARD),
                state,
            )

            ancient_pokemon = self._ancient_pokemon(state)
            basic_energies = self._discard_basic_energy(player)
            max_targets = min(2, len(ancient_pokemon), len(basic_energies))
            if max_targets == 0:
                return

            tips = (
                "You used Professor Sada's Vitality. Choose up to 2 of your Ancient Pokémon "
                "to attach a Basic Energy card from your discard pile to each."
            )
            target_actions = choose_card_actions(
                player.id,
                player.id,
                1,
                max_targets,
                ancient_pokemon,
                tips=tips,
                source=self,
            )
            chosen_pokemon = yield from reduce_choose_card_actions(target_actions, state)

            attached_count = 0
            for target_pokemon in chosen_pokemon:
                remaining_energies = self._discard_basic_energy(player)
                if not remaining_energies:
                    break
                energy_tips = (
                    f"Choose 1 Basic Energy card from your discard pile to attach to "
                    f"{target_pokemon.name}."
                )
                energy_actions = choose_card_actions(
                    player.id,
                    player.id,
                    1,
                    1,
                    remaining_energies,
                    tips=energy_tips,
                    source=self,
                )
                chosen_energy = yield from reduce_choose_card_actions(energy_actions, state)
                if chosen_energy:
                    energy_card = chosen_energy[0]
                    target_pokemon.energy.extend(energy_card.provides)
                    if target_pokemon.cardPosition == CardPosition.ACTIVE:
                        target_pos = (
                            player.id,
                            CardPosition.ACTIVE_ATTACHMENT,
                            target_pokemon.index,
                        )
                    else:
                        target_pos = (
                            player.id,
                            CardPosition.BENCH_ATTACHMENT,
                            target_pokemon.index,
                        )
                    move_cards(
                        energy_card,
                        (player.id, CardPosition.DISCARD),
                        target_pos,
                        state,
                    )
                    attached_count += 1

            if attached_count > 0:
                draw_count = min(3, len(player.left))
                for _ in range(draw_count):
                    move_cards(
                        player.left[0],
                        (player.id, CardPosition.LEFT),
                        (player.id, CardPosition.HAND),
                        state,
                    )
