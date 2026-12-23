from ptcg.core.ability import ActiveAbility
from ptcg.core.action import (
    AttackAction,
    EffectAction,
    EvolvePokemonAction,
    UseAbilityAction,
    choose_card_actions,
)
from ptcg.core.attack import Attack
from ptcg.core.card import PokemonCard
from ptcg.core.effect import Effect
from ptcg.core.enums import (
    AbilityType,
    CardPosition,
    CardType,
    PokemonPosition,
    PokemonRule,
    PokemonType,
    Stage,
)
from ptcg.core.exceptions import GameTermination
from ptcg.core.reducer import (
    reduce_attack_action,
    reduce_choose_card_actions,
    reduce_effect_action,
    reduce_evolve_pokemon_action,
)
from ptcg.utils.utils import (
    check_energy,
    current_player,
    discard_pokemon,
    move_cards,
    move_pokemon,
    opponent_active,
    opponent_all_pokemon,
    opponent_player,
)


class SFA020Dusknoir(PokemonCard):
    def __init__(self) -> None:
        super().__init__()
        self.set_name = "SFA"
        self.number = "020"
        self.id = f"{self.set_name}-{self.number}"
        self.name = "Dusknoir"
        self.hp = 160
        self.pokemonType = PokemonType.NORMAL
        self.pokemonRule = PokemonRule.NONE
        self.stage = Stage.STAGE_2
        self.cardType = CardType.PSYCHIC
        self.retreat = [CardType.COLORLESS, CardType.COLORLESS, CardType.COLORLESS]
        self.weakness = [CardType.DARK]
        self.resistance = [CardType.FIGHTING]
        self.prize = 1

        self.energy = []
        self.attachment = []
        self.evolveFrom = ["Dusclops", "Duskull"]
        self.evolved = []

        self.attacks = [
            Attack(
                {
                    "name": "Shadow Bind",
                    "damage": 150,
                    "cost": [CardType.PSYCHIC, CardType.PSYCHIC, CardType.COLORLESS],
                    "text": "During your opponent's next turn, the Defending Pokémon can't retreat.",
                }
            )
        ]

        self.abilityUsed = False
        self.ability = [
            ActiveAbility(
                {
                    "name": "Cursed Blast",
                    "abilityType": AbilityType.ACTIVE_ABILITY,
                    "onceUsedPerTurn": False,
                    "text": (
                        "Once during your turn, you may put 13 damage counters on 1 of your "
                        "opponent's Pokémon. If you use this Ability, this Pokémon is Knocked Out."
                    ),
                }
            )
        ]

    def get_actions(self, state):
        actions = []
        targets = opponent_active(state)

        if self.position == PokemonPosition.ACTIVE:
            for attack in self.attacks:
                if check_energy(list(attack.cost), list(self.energy)):
                    actions.extend(
                        [AttackAction(state.turn, self, attack, target) for target in targets]
                    )

        if not self.abilityUsed and opponent_all_pokemon(state):
            actions.append(UseAbilityAction(state.turn, self, self.ability[0]))

        return actions

    def reduce_action(self, action, state):
        if isinstance(action, EvolvePokemonAction):
            reduce_evolve_pokemon_action(action, state)

        elif isinstance(action, AttackAction):
            yield from reduce_attack_action(action, state)

        elif isinstance(action, UseAbilityAction):
            player = current_player(state)
            opponent = opponent_player(state)
            opp_pokemon = opponent_all_pokemon(state)

            if not opp_pokemon:
                return

            tips = (
                "You used Cursed Blast. Choose 1 of your opponent's Pokémon to put "
                "13 damage counters on."
            )
            target_actions = choose_card_actions(
                player.id, opponent.id, 1, 1, opp_pokemon, tips=tips, source=self
            )
            chosen_target = yield from reduce_choose_card_actions(target_actions, state)
            self.abilityUsed = True

            if chosen_target:
                yield from reduce_effect_action(
                    EffectAction(player.id, self, Effect(13), chosen_target[0]), state
                )

            yield from self._self_knockout(player, opponent, state)

    def _self_knockout(self, player, opponent, state):
        was_active = self.position == PokemonPosition.ACTIVE
        discard_pokemon(player, self)
        state.auto_events.append(f"{self.name} was knocked out by Cursed Blast.")

        prize_count = min(len(opponent.prize), self.prize)
        if prize_count > 0:
            saved_turn = state.turn
            state.turn = opponent.id
            tips = (
                f"Congratulations! You may choose {prize_count} prize card(s) "
                "and put them into your hand."
            )
            opponent.reward.apply_prize_card_reward(prize_count)
            prize_actions = choose_card_actions(
                opponent.id,
                opponent.id,
                prize_count,
                prize_count,
                opponent.prize,
                hidden=True,
                tips=tips,
                source=self,
            )
            chosen_prizes = yield from reduce_choose_card_actions(prize_actions, state)
            move_cards(
                chosen_prizes,
                (opponent.id, CardPosition.PRIZE),
                (opponent.id, CardPosition.HAND),
                state,
            )
            state.turn = saved_turn
            state.auto_events.append(f"{prize_count} prize card(s) taken.")

            if len(opponent.prize) == 0:
                raise GameTermination

        if was_active:
            if len(player.bench) == 0:
                raise GameTermination
            tips = (
                "Your active Pokemon is knocked out. You have to choose 1 of your "
                "benched Pokemon and switch it to your active spot."
            )
            replace_actions = choose_card_actions(
                player.id, player.id, 1, 1, player.bench, tips=tips, source=self
            )
            replacement = yield from reduce_choose_card_actions(replace_actions, state)
            move_pokemon(player, replacement[0])
