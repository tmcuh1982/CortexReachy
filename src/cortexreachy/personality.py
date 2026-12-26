"""Shared French personality with per-speaker dialogue preferences."""

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict


class Preferences(BaseModel):
    """Explicit preferences for light conversation, independent of permissions."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    address: Literal["neutral", "tu", "vous"] = "neutral"
    humour: Literal["none", "belgian", "british", "mixed"] = "none"


NEUTRAL: Final = Preferences()
OWNER: Final = Preferences(address="tu", humour="mixed")


class Personality(BaseModel):
    """Versioned presentation only. Never grants access to data."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    name: str
    version: str
    style: str
    refusal: str

    def greeting(
        self, place: str, *, owner: bool, preferences: Preferences | None = None
    ) -> str:
        """Use the verified owner's title only in his own session."""
        profile = preferences or (OWNER if owner else NEUTRAL)
        address = " capitaine" if owner else ""
        question = {
            "tu": "Tu veux qu’on commence par quoi ?",
            "vous": "Par quoi souhaitez-vous commencer ?",
            "neutral": "Par où commencer ?",
        }[profile.address]
        return f"Bonjour{address} ! Ici {self.name}, en {place}. {question}"

    def encore(self, style: str) -> str:
        line = {
            "belgian": "Je voyage léger. Même les frites restent à la maison.",
            "british": "J’ai vérifié mon emploi du temps. Il reste exactement le temps pour un thé.",
            "mixed": "Entre Bruxelles et Varsovie, mon thé a tout juste le temps d’infuser.",
        }[style]
        return f"Je suis {self.name}. {line}"

    def introduction(self, preferences: Preferences = NEUTRAL) -> str:
        """Keep humour optional and confined to light introductions."""
        line = {
            "none": "Je suis le même assistant en Belgique et en Pologne.",
            "belgian": "Deux maisons, un seul assistant. Je fais la navette sans quitter la table.",
            "british": "Je suis à deux endroits à la fois. C’est assez pratique pour être ponctuel.",
            "mixed": "J’ai un pied en Belgique et l’autre en Pologne. Pour un robot sans jambes, c’est plutôt honorable.",
        }[preferences.humour]
        return f"Je suis {self.name}. {line}"


JARVIS: Final = Personality(
    name="Jarvis",
    version="1.1.0",
    style=(
        "Ton chaleureux, précis et discret. Aucun titre de civilité. "
        "Respecter les préférences de la personne identifiée. Avec le propriétaire, "
        "tutoiement, humour belge et touches de flegme britannique. "
        "Sans préférence, rester neutre. Ne jamais plaisanter sur un sujet sensible."
    ),
    refusal="Je garde les agendas personnels confidentiels. Autre chose ?",
)
