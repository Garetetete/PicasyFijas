"""
BDD steps for game.feature
"""
import asyncio
import os
import pytest
from pytest_bdd import scenarios, given, when, then, parsers
from fastapi.testclient import TestClient
from sqlmodel import SQLModel
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, AsyncEngine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.main import app
from app.db import get_session

scenarios("features/game.feature")

# ---------------------------------------------------------------------------
# In-memory SQLite for BDD tests
# ---------------------------------------------------------------------------
TEST_DB_URL = "sqlite+aiosqlite:///./test_bdd_game.db"
_engine: AsyncEngine = create_async_engine(TEST_DB_URL, echo=False, poolclass=NullPool)


async def override_get_session():
    _session_factory = sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)
    async with _session_factory() as session:
        yield session


async def _init_db():
    async with _engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


@pytest.fixture(autouse=True, scope="module")
def setup_db():
    asyncio.run(_init_db())
    yield
    if os.path.exists("test_bdd_game.db"):
        os.remove("test_bdd_game.db")


@pytest.fixture
def client():
    app.dependency_overrides[get_session] = override_get_session
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def context():
    return {}


# ---------------------------------------------------------------------------
# Given
# ---------------------------------------------------------------------------

@given(parsers.parse('I create a solo game with player "{player}" and secret "{secret}"'))
def create_solo_game(context, client, player, secret):
    r = client.post("/games", json={"mode": "solo", "player1": player, "secret": secret})
    assert r.status_code == 201
    context["game_id"] = r.json()["id"]
    context["player1"] = player
    context["client"] = client


@given(parsers.parse('I create a duo game with player1 "{p1}", player2 "{p2}", secret "{secret}"'))
def create_duo_game(context, client, p1, p2, secret):
    r = client.post("/games", json={"mode": "duo", "player1": p1, "player2": p2, "secret": secret})
    assert r.status_code == 201
    context["game_id"] = r.json()["id"]
    context["player1"] = p1
    context["player2"] = p2
    context["client"] = client


# ---------------------------------------------------------------------------
# When
# ---------------------------------------------------------------------------

@when(parsers.parse('player "{player}" guesses "{guess}"'))
def player_guesses(context, player, guess):
    r = context["client"].post(
        f"/games/{context['game_id']}/guess",
        json={"player": player, "guess": guess}
    )
    context["response"] = r
    context["response_json"] = r.json() if r.status_code == 200 else {}


# ---------------------------------------------------------------------------
# Then
# ---------------------------------------------------------------------------

@then(parsers.parse("the response has fijas {fijas:d}"))
def check_fijas(context, fijas):
    assert context["response_json"]["fijas"] == fijas


@then(parsers.parse("the response has picas {picas:d}"))
def check_picas(context, picas):
    assert context["response_json"]["picas"] == picas


@then("the game is finished")
def game_is_finished(context):
    assert context["response_json"]["finished"] == True


@then("the game is not finished")
def game_is_not_finished(context):
    assert context["response_json"]["finished"] == False


@then(parsers.parse('the winner is "{winner}"'))
def check_winner(context, winner):
    assert context["response_json"]["winner"] == winner


@then("the guess is rejected")
def guess_is_rejected(context):
    assert context["response"].status_code == 400


@then(parsers.parse('player "{player}" cannot guess next'))
def player_cannot_guess(context, player):
    r = context["client"].post(
        f"/games/{context['game_id']}/guess",
        json={"player": player, "guess": "9012"}
    )
    assert r.status_code == 400
