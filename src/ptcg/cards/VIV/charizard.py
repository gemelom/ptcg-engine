from ptcg.core.ability import ActiveAbility
from ptcg.core.action import (
    AttackAction,
    EvolvePokemonAction,
    RetreatAction,
    UseAbilityAction,
    choose_card_actions,
)
from ptcg.core.attack import Attack
from ptcg.core.card import PokemonCard
from ptcg.core.enums import (
    AbilityType,
    CardPosition,
    CardType,
    PokemonPosition,
    PokemonRule,
    PokemonType,
    Stage,
)
from ptcg.core.reducer import (
    reduce_attack_action,
    reduce_choose_card_actions,
    reduce_evolve_pokemon_action,
    reduce_retreat_action,
)
from ptcg.utils.utils import check_energy, current_player, move_cards, opponent_active


class VIV025Charizard(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "VIV"
        self.number = "025"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Charizard"
        self.hp = 170
        self.pokemonType = PokemonType.NORMAL
        self.pokemonRule = PokemonRule.NONE
        self.stage = Stage.STAGE_2
        self.cardType = CardType.FIRE
        self.retreat = [CardType.COLORLESS, CardType.COLORLESS, CardType.COLORLESS]
        self.weakness = [CardType.WATER]
        self.resistance = []
        self.prize = 1

        self.energy = []
        self.attachment = []

        self.evolveFrom = ["Charmeleon", "Charmander"]
        self.evolved = []

        self.attacks = [
            Attack(
                {
                    "name": "Royal Blaze",
                    "damage": 100,
                    "cost": [CardType.FIRE, CardType.FIRE],
                    "text": "This attack does 50 more damage for each Leon card in your discard pile.",
                }
            )
        ]

        self.ability = [
            ActiveAbility(
                {
                    "name": "Battle Sense",
                    "abilityType": AbilityType.ACTIVE_ABILITY,
                    "onceUsedPerTurn": True,
                    "text": "Once during your turn, you may look at the top 3 cards of your "
                    "deck and put 1 of them into your hand. Discard the other cards.",
                }
            )
        ]

        self.abilityUsed = False

    def get_actions(self, state):
        actions = []
        player = current_player(state)

        # Battle Sense: look at top 3 cards of deck, put 1 into hand, discard the rest
        if not self.abilityUsed and len(player.left) > 0:
            actions.append(UseAbilityAction(state.turn, self, self.ability[0]))

        # Royal Blaze attack when Active
        if self.position == PokemonPosition.ACTIVE:
            targets = opponent_active(state)
            for attack in self.attacks:
                if check_energy(attack.cost, self.energy):
                    actions.extend(
                        AttackAction(state.turn, self, attack, target) for target in targets
                    )

        return actions

    def reduce_action(self, action, state):
        player = current_player(state)

        if isinstance(action, EvolvePokemonAction):
            reduce_evolve_pokemon_action(action, state)

        elif isinstance(action, UseAbilityAction):
            self.abilityUsed = True
            top_cards = list(player.left[:3])
            if top_cards:
                tips = (
                    "You used Battle Sense. Choose 1 of the top cards of your deck to put "
                    "into your hand; the remaining cards will be discarded."
                )
                actions = choose_card_actions(
                    player.id,
                    player.id,
                    1,
                    1,
                    top_cards,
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
                remaining = [card for card in top_cards if card not in chosen]
                if remaining:
                    move_cards(
                        remaining,
                        (player.id, CardPosition.LEFT),
                        (player.id, CardPosition.DISCARD),
                        state,
                    )

        elif isinstance(action, AttackAction):
            leon_count = sum(
                1 for card in player.discard if getattr(card, "name", None) == "Leon"
            )
            action.attack.damage = 100 + 50 * leon_count
            yield from reduce_attack_action(action, state)

        elif isinstance(action, RetreatAction):
            yield from reduce_retreat_action(action, state)
