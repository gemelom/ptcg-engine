from ptcg.core.action import UseItemAction
from ptcg.core.card import ItemCard
from ptcg.core.enums import CardPosition, CardTag, CardType
from ptcg.utils.utils import current_player, move_cards, opponent_player, shuffle_cards


class TWM165UnfairStamp(ItemCard):
    def __init__(self):
        super().__init__()
        self.set_name = "TWM"
        self.number = "165"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Unfair Stamp"
        self.cardType = CardType.NONE
        self.is_ace_spec = True
        self.cardTag = CardTag.ACE_SPEC
        self.text = (
            "You can use this card only if any of your Pokémon were Knocked Out during your "
            "opponent's last turn. Each player shuffles their hand into their deck. "
            "Then, you draw 5 cards, and your opponent draws 2 cards."
        )

    def get_actions(self, state):
        player = current_player(state)
        if player.hasPokemonDead:
            return [UseItemAction(state.turn, self)]
        return []

    def reduce_action(self, action, state):
        if isinstance(action, UseItemAction):
            player = current_player(state)
            opponent = opponent_player(state)

            move_cards(
                self,
                (player.id, CardPosition.HAND),
                (player.id, CardPosition.DISCARD),
                state,
            )

            if player.hand:
                move_cards(
                    player.hand[:],
                    (player.id, CardPosition.HAND),
                    (player.id, CardPosition.LEFT),
                    state,
                )
            shuffle_cards(player.left)

            if opponent.hand:
                move_cards(
                    opponent.hand[:],
                    (opponent.id, CardPosition.HAND),
                    (opponent.id, CardPosition.LEFT),
                    state,
                )
            shuffle_cards(opponent.left)

            player_draw = player.left[: min(5, len(player.left))]
            if player_draw:
                move_cards(
                    player_draw,
                    (player.id, CardPosition.LEFT),
                    (player.id, CardPosition.HAND),
                    state,
                )

            opponent_draw = opponent.left[: min(2, len(opponent.left))]
            if opponent_draw:
                move_cards(
                    opponent_draw,
                    (opponent.id, CardPosition.LEFT),
                    (opponent.id, CardPosition.HAND),
                    state,
                )
