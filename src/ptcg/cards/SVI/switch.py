from ptcg.core.action import UseItemAction, choose_card_actions
from ptcg.core.card import ItemCard
from ptcg.core.enums import CardPosition, CardType
from ptcg.core.reducer import reduce_choose_card_actions
from ptcg.utils.utils import current_player, move_cards, switch_pokemon


class SVI194Switch(ItemCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "SVI"
        self.number = "194"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Switch"
        self.cardType = CardType.NONE
        self.text = "Switch your Active Pokémon with 1 of your Benched Pokémon."

    def get_actions(self, state):
        player = current_player(state)
        if player.active and len(player.bench) >= 1:
            return [UseItemAction(state.turn, self)]
        return []

    def reduce_action(self, action, state):
        if isinstance(action, UseItemAction):
            player = current_player(state)

            move_cards(
                self,
                (player.id, CardPosition.HAND),
                (player.id, CardPosition.DISCARD),
                state,
            )

            if not player.active or not player.bench:
                return

            tips = (
                "You used Switch. Choose 1 of your Benched Pokémon to switch with your "
                "Active Pokémon."
            )
            actions = choose_card_actions(
                player.id, player.id, 1, 1, player.bench, tips=tips, source=self
            )
            chosen = yield from reduce_choose_card_actions(actions, state)
            switch_pokemon(player.active[0], chosen[0], player)
