from ptcg.core.action import DiscardStadiumAction, PutStadiumAction, UseStadiumAction
from ptcg.core.card import StadiumCard
from ptcg.core.enums import CardPosition, CardType, SuperType, TrainerType
from ptcg.utils.utils import current_player, discard_card, move_cards, opponent_player


class PGO068PokeStop(StadiumCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "PGO"
        self.number = "068"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "PokéStop"
        self.cardType = CardType.NONE
        self.text = (
            "Once during each player's turn, that player may discard 3 cards from the top of "
            "their deck. If a player discarded any Item cards in this way, they put those "
            "Item cards into their hand."
        )
        self.playedFrom = None

    def get_actions(self, state):
        actions = []
        player = current_player(state)

        if not player.stadiumPlayedTurn and self in player.hand:
            actions.append(PutStadiumAction(player.id, self))

        if (
            state.stadium
            and self in state.stadium
            and not player.stadiumUsedTurn
            and len(player.left) > 0
        ):
            actions.append(UseStadiumAction(player.id, self))

        return actions

    def reduce_action(self, action, state):
        player = current_player(state)

        if isinstance(action, PutStadiumAction):
            if state.stadium:
                old_stadium = state.stadium[0]
                try:
                    result = old_stadium.reduce_action(
                        DiscardStadiumAction(old_stadium.playedFrom, old_stadium), state
                    )
                    if result is not None:
                        yield from result
                except StopIteration:
                    pass

            self.playedFrom = player.id
            player.stadiumPlayedTurn = True
            move_cards(
                action.source,
                (player.id, CardPosition.HAND),
                (None, CardPosition.STADIUM),
                state,
            )

        elif isinstance(action, UseStadiumAction):
            top_cards = list(player.left[:3])
            for card in top_cards:
                move_cards(
                    card,
                    (player.id, CardPosition.LEFT),
                    (player.id, CardPosition.DISCARD),
                    state,
                )
                if card.superType == SuperType.TRAINER and card.trainerType == TrainerType.ITEM:
                    move_cards(
                        card,
                        (player.id, CardPosition.DISCARD),
                        (player.id, CardPosition.HAND),
                        state,
                    )
            player.stadiumUsedTurn = True

        elif isinstance(action, DiscardStadiumAction):
            state.stadium.remove(self)
            owner = player if self.playedFrom == player.id else opponent_player(state)
            discard_card(owner, self)
