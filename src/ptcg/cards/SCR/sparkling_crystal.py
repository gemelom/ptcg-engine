from ptcg.core.ability import PassiveAbility
from ptcg.core.action import AttackAction, UseToolAction
from ptcg.core.card import ToolCard
from ptcg.core.enums import (
    AbilityTrigger,
    AbilityType,
    CardPosition,
    CardTag,
    CardType,
    PokemonRule,
)
from ptcg.utils.utils import (
    can_attach_tool,
    check_energy,
    current_active,
    current_all_pokemon,
    current_player,
    move_cards,
    opponent_active,
)


class SCR142SparklingCrystal(ToolCard):
    def __init__(self):
        super().__init__()
        self.set_name = "SCR"
        self.number = "142"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Sparkling Crystal"
        self.cardType = CardType.NONE
        self.is_ace_spec = True
        self.cardTag = CardTag.ACE_SPEC
        self.text = (
            "When the Tera Pokémon this card is attached to uses an attack, that attack costs "
            "1 Energy less. The Energy of your choice is reduced."
        )
        self.ability = [
            PassiveAbility(
                {
                    "name": "Sparkling Crystal",
                    "abilityType": AbilityType.PASSIVE_ABILITY,
                    "abilityTrigger": AbilityTrigger.OTHER,
                    "onceUsedPerTurn": False,
                    "text": self.text,
                }
            )
        ]
        self.hasAttached = False
        self.attachedTo = None

    @staticmethod
    def _tools_suppressed(state) -> bool:
        return any(getattr(stadium, "suppresses_tools", False) for stadium in state.stadium)

    @staticmethod
    def can_use_with_discount(cost, energy) -> bool:
        if len(cost) == 0:
            return True
        for idx in range(len(cost)):
            reduced_cost = cost[:idx] + cost[idx + 1 :]
            if check_energy(list(reduced_cost), list(energy)):
                return True
        return False

    def _find_attached_active(self, state):
        for pokemon in current_active(state):
            if self in pokemon.attachment:
                return pokemon
        return None

    def get_actions(self, state):
        if not self.hasAttached:
            return [
                UseToolAction(state.turn, self, card)
                for card in current_all_pokemon(state)
                if can_attach_tool(card)
            ]

        if self._tools_suppressed(state):
            return []

        player = current_player(state)
        if player.firstTurn:
            return []

        host = self._find_attached_active(state)
        if host is None or host.pokemonRule != PokemonRule.TERA:
            return []

        if getattr(host, "useAttackLastTurn", False) or getattr(host, "attackDisabledTurns", 0) > 0:
            return []

        targets = opponent_active(state)
        if not targets:
            return []

        actions = []
        for attack in host.attacks:
            if check_energy(list(attack.cost), list(host.energy)):
                continue
            if self.can_use_with_discount(attack.cost, host.energy):
                actions.extend(
                    [AttackAction(state.turn, host, attack, target) for target in targets]
                )

        return actions

    def reduce_action(self, action, state):
        if isinstance(action, UseToolAction):
            player = current_player(state)
            target = action.target
            target_position = (
                CardPosition.ACTIVE_ATTACHMENT
                if target.cardPosition == CardPosition.ACTIVE
                else CardPosition.BENCH_ATTACHMENT
            )
            move_cards(
                self,
                (player.id, CardPosition.HAND),
                (player.id, target_position, target.index),
                state,
            )
            self.hasAttached = True
            self.attachedTo = [target]
