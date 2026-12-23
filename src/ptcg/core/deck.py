from __future__ import annotations

from collections import Counter

from ptcg.core.card import EnergyCard, PokemonCard, get_card_info
from ptcg.core.enums import CardTag, EnergyType, PokemonRule, Stage, SuperType
from ptcg.core.exceptions import InvalidDeckError


def _is_basic_energy(card) -> bool:
    return (
        isinstance(card, EnergyCard)
        and card.energyType == EnergyType.BASIC
        or (
            getattr(card, "superType", None) == SuperType.ENERGY
            and getattr(card, "energyType", None) == EnergyType.BASIC
        )
    )


def _is_ace_spec(card) -> bool:
    if getattr(card, "is_ace_spec", False):
        return True
    tag = getattr(card, "cardTag", None)
    if tag == CardTag.ACE_SPEC:
        return True
    return isinstance(tag, (list, tuple, set)) and CardTag.ACE_SPEC in tag


def _is_radiant(card) -> bool:
    return getattr(card, "pokemonRule", None) == PokemonRule.RADIANT


class Deck:
    def __init__(self, cards) -> None:
        self.cards = cards

    def validation_errors(self) -> list[str]:
        """Return violations of the standard 60-card deck construction rules.

        Source: Pokemon TCG Rulebook, Deck Building.
        https://www.pokemon.com/static-assets/content-assets/cms2/pdf/trading-card-game/rulebook/par_rulebook_en.pdf
        """
        errors: list[str] = []

        if len(self.cards) != 60:
            errors.append(f"A standard deck must contain exactly 60 cards; found {len(self.cards)}")

        if not any(
            isinstance(card, PokemonCard) and card.stage == Stage.BASIC for card in self.cards
        ):
            errors.append("A standard deck must contain at least one Basic Pokemon")

        limited_names = Counter(card.name for card in self.cards if not _is_basic_energy(card))
        for name, count in sorted(limited_names.items()):
            if count > 4:
                errors.append(
                    f"{name} has {count} copies; at most 4 cards with one name are allowed"
                )

        ace_specs = [card for card in self.cards if _is_ace_spec(card)]
        if len(ace_specs) > 1:
            names = ", ".join(card.name for card in ace_specs)
            errors.append(
                f"Deck may contain at most 1 ACE SPEC card (found {len(ace_specs)}: {names})"
            )

        radiants = [card for card in self.cards if _is_radiant(card)]
        if len(radiants) > 1:
            names = ", ".join(card.name for card in radiants)
            errors.append(
                f"Deck may contain at most 1 Radiant Pokemon (found {len(radiants)}: {names})"
            )

        return errors

    def validate(self) -> None:
        """Raise ``InvalidDeckError`` when standard construction rules are violated."""
        errors = self.validation_errors()
        if errors:
            raise InvalidDeckError(errors)

    def is_valid(self) -> bool:
        return not self.validation_errors()

    def get_deck_description(self) -> str:
        """Generate a description of all cards in the deck."""
        card_counts: dict[str, int] = {}
        for card in self.cards:
            card_info = get_card_info(card)
            card_counts[card_info] = card_counts.get(card_info, 0) + 1

        description = []
        for card_info, count in card_counts.items():
            description.append(f"{count}x {card_info}")

        return "\n".join(description)
