from ptcg.core.action import UseSupporterAction, choose_card_actions
from ptcg.core.card import SupporterCard
from ptcg.core.enums import CardPosition, CardType, SuperType, TrainerType
from ptcg.core.reducer import reduce_choose_card_actions
from ptcg.utils.utils import current_player, move_cards, shuffle_cards


class ASR147Irida(SupporterCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "ASR"
        self.number = "147"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Irida"
        self.cardType = CardType.NONE
        self.text = (
            "Search your deck for a {W} Pokémon and an Item card, reveal them, and put them "
            "into your hand. Then, shuffle your deck."
        )

    def get_actions(self, state):
        if not current_player(state).supporterPlayedTurn:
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

            water_pokemon = [
                card
                for card in player.left
                if card.superType == SuperType.POKEMON and card.cardType == CardType.WATER
            ]
            item_cards = [
                card
                for card in player.left
                if card.superType == SuperType.TRAINER and card.trainerType == TrainerType.ITEM
            ]

            tips_pokemon = (
                "You used Irida. You may choose up to 1 Water Pokémon from your deck to "
                "put into your hand."
            )
            pokemon_actions = choose_card_actions(
                player.id, player.id, 0, 1, water_pokemon, tips=tips_pokemon, source=self
            )
            chosen_pokemon = yield from reduce_choose_card_actions(pokemon_actions, state)
            if chosen_pokemon:
                move_cards(
                    chosen_pokemon,
                    (player.id, CardPosition.LEFT),
                    (player.id, CardPosition.HAND),
                    state,
                )

            tips_item = (
                "You used Irida. You may choose up to 1 Item card from your deck to put "
                "into your hand."
            )
            item_actions = choose_card_actions(
                player.id, player.id, 0, 1, item_cards, tips=tips_item, source=self
            )
            chosen_item = yield from reduce_choose_card_actions(item_actions, state)
            if chosen_item:
                move_cards(
                    chosen_item,
                    (player.id, CardPosition.LEFT),
                    (player.id, CardPosition.HAND),
                    state,
                )

            shuffle_cards(player.left)
