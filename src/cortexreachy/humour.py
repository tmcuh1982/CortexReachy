"""Confirmed feedback on simulated introductions."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

SOURCE = "jarvis.humour.v1"
Style = Literal["mixed", "belgian", "british", "none"]
Reaction = Literal["like", "dislike", "stop"]


class Learning(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    style: Style
    rejected: tuple[Style, ...] = ()

    def react(self, reaction: Reaction) -> "Learning":
        if reaction == "stop":
            return Learning(style="none")
        if self.style == "none":
            raise ValueError("No joke to rate")
        if reaction == "like":
            return self
        if reaction != "dislike":
            raise ValueError("Invalid reaction")
        rejected = (*self.rejected, self.style)
        choices: tuple[Style, ...] = ("belgian", "british", "mixed")
        return Learning(
            style=next((s for s in choices if s not in rejected), "none"),
            rejected=rejected,
        )
