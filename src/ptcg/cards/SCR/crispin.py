from ptcg.core.action import UseSupporterAction, choose_card_actions
from ptcg.core.card import SupporterCard
from ptcg.core.enums import CardPosition, CardType, EnergyType, SuperType
from ptcg.core.reducer import reduce_choose_card_actions
from ptcg.utils.utils import current_all_pokemon, current_player, move_cards, shuffle_cards


class SCR133Crispin(SupporterCard):
    def __init__(self):
        super().__init__()
        self.set_name = "SCR"
        self.number = "133"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Crispin"
        self.cardType = CardType.NONE
        self.text = (
            "Search your deck for up to 2 Basic Energy cards of different types, reveal them, "
            "and put 1 of them into your hand. Attach the other to 1 of your Pokémon. "
            "Then, shuffle your deck."
        )

    def get_actions(self, state):
        player = current_player(state)
        if not player.supporterPlayedTurn:
            return [UseSupporterAction(state.turn, self)]
        return []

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

            basic_energies = [
                card
                for card in player.left
                if card.superType == SuperType.ENERGY and card.energyType == EnergyType.BASIC
            ]

            if basic_energies:
                tips = (
                    "You used Crispin. Choose up to 1 Basic Energy card from your deck "
                    "to put into your hand."
                )
                hand_actions = choose_card_actions(
                    player.id, player.id, 0, 1, basic_energies, tips=tips, source=self
                )
                chosen_for_hand = yield from reduce_choose_card_actions(hand_actions, state)

                if chosen_for_hand and chosen_for_hand[0] in player.left:
                    first_energy = chosen_for_hand[0]
                    move_cards(
                        first_energy,
                        (player.id, CardPosition.LEFT),
                        (player.id, CardPosition.HAND),
                        state,
                    )

                    other_type_energies = [
                        card
                        for card in player.left
                        if card.superType == SuperType.ENERGY
                        and card.energyType == EnergyType.BASIC
                        and card.cardType != first_energy.cardType
                    ]
                    my_pokemon = current_all_pokemon(state)

                    if other_type_energies and my_pokemon:
                        tips = (
                            "You used Crispin. Choose up to 1 Basic Energy card of a different "
                            "type from your deck to attach to 1 of your Pokémon."
                        )
                        attach_actions = choose_card_actions(
                            player.id,
                            player.id,
                            0,
                            1,
                            other_type_energies,
                            tips=tips,
                            source=self,
                        )
                        chosen_for_attach = yield from reduce_choose_card_actions(
                            attach_actions, state
                        )

                        if chosen_for_attach and chosen_for_attach[0] in player.left:
                            second_energy = chosen_for_attach[0]
                            tips = (
                                f"You used Crispin. Choose 1 of your Pokémon to attach "
                                f"{second_energy.name} to."
                            )
                            target_actions = choose_card_actions(
                                player.id, player.id, 1, 1, my_pokemon, tips=tips, source=self
                            )
                            chosen_target = yield from reduce_choose_card_actions(
                                target_actions, state
                            )
                            if chosen_target:
                                target = chosen_target[0]
                                target.energy.extend(second_energy.provides)
                                target_pos = (
                                    CardPosition.ACTIVE_ATTACHMENT
                                    if target.cardPosition == CardPosition.ACTIVE
                                    else CardPosition.BENCH_ATTACHMENT
                                )
                                move_cards(
                                    second_energy,
                                    (player.id, CardPosition.LEFT),
                                    (player.id, target_pos, target.index),
                                    state,
                                )
                                player.reward.apply_energy_attached_reward(1)

            shuffle_cards(player.left)
