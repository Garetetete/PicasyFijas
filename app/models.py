from typing import Optional
from sqlmodel import SQLModel, Field


class NumberBase(SQLModel):
    number: int

class Number(NumberBase, table=True):
    id: int = Field(default=None, nullable=False, primary_key=True)


class NumberCreate(NumberBase):
    pass


# ---------------------------------------------------------------------------
# Game models
# ---------------------------------------------------------------------------

class Game(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    mode: str                        # "solo" | "duo"
    secret: str                      # 4-digit string, hidden from players
    player1: str
    player2: Optional[str] = None    # only for duo mode
    current_turn: Optional[str] = None  # player whose turn it is (duo)
    winner: Optional[str] = None
    finished: bool = Field(default=False)


class Attempt(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    game_id: int = Field(foreign_key="game.id")
    player: str
    guess: str
    picas: int
    fijas: int


class GameCreate(SQLModel):
    mode: str        # "solo" | "duo"
    player1: str
    player2: Optional[str] = None
    secret: str      # provided by opponent or auto-generated for solo


class GuessCreate(SQLModel):
    player: str
    guess: str

