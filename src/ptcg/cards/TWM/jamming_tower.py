from ptcg.core.action import DiscardStadiumAction, PutStadiumAction
from ptcg.core.card import StadiumCard
from ptcg.core.enums import CardPosition, CardType, PlayerId
from ptcg.utils.utils import current_player, discard_card, move_cards


class TWM153JammingTower(StadiumCard):
    def __init__(self):
        super().__init__()
        self.set_name = "TWM"
        self.number = "153"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Jamming Tower"
        self.cardType = CardType.NONE
        self.text = (
            "Pokémon Tools attached to each Pokémon (both yours and your opponent's) "
            "have no effect."
        )
        self.playedFrom = None
        self.suppresses_tools = True

    def get_actions(self, state):
        player = current_player(state)
        if (
            not player.stadiumPlayedTurn
            and self in player.hand
            and not any(stadium.name == self.name for stadium in state.stadium)
        ):
            return [PutStadiumAction(player.id, self)]
        return []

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

        elif isinstance(action, DiscardStadiumAction):
            if self in state.stadium:
                state.stadium.remove(self)
            owner = state.player1 if self.playedFrom == PlayerId.PLAYER1 else state.player2
            discard_card(owner, self)
