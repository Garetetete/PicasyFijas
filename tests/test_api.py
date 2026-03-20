"""
Integration tests for FastAPI endpoints.

Uses httpx.AsyncClient with ASGI transport so all async code runs in the same
event loop as the test — this ensures coverage.py traces every FastAPI route handler line.
"""
import asyncio
import os
import pytest
import httpx
from sqlmodel import SQLModel
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, AsyncEngine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.main import app
from app.db import get_session

# ---------------------------------------------------------------------------
# In-memory SQLite setup (async)
# ---------------------------------------------------------------------------

TEST_DB_URL = "sqlite+aiosqlite:///./test_game.db"

# NullPool avoids binding connections to a specific event loop,
# which is required when pytest-asyncio creates a new loop per test.
test_engine: AsyncEngine = create_async_engine(TEST_DB_URL, echo=False, poolclass=NullPool)


async def override_get_session():
    async_session = sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session


async def _setup_db():
    async with test_engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


@pytest.fixture(autouse=True, scope="module")
def setup_db():
    asyncio.run(_setup_db())
    yield
    if os.path.exists("test_game.db"):
        os.remove("test_game.db")


@pytest.fixture
async def client():
    app.dependency_overrides[get_session] = override_get_session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# /validate
# ---------------------------------------------------------------------------

async def test_validate_valid(client):
    r = await client.get("/validate/1234")
    assert r.status_code == 200
    assert r.json() == {"valid": True}


async def test_validate_invalid_repeated(client):
    r = await client.get("/validate/1123")
    assert r.status_code == 200
    assert r.json() == {"valid": False}


async def test_validate_too_short(client):
    r = await client.get("/validate/123")
    assert r.status_code == 200
    assert r.json() == {"valid": False}


# ---------------------------------------------------------------------------
# /games — create
# ---------------------------------------------------------------------------

async def test_create_solo_game(client):
    r = await client.post("/games", json={"mode": "solo", "player1": "Alice", "secret": "1234"})
    assert r.status_code == 201
    body = r.json()
    assert body["mode"] == "solo"
    assert body["player1"] == "Alice"
    assert "secret" not in body  # secret must never be exposed


async def test_create_solo_game_auto_secret(client):
    r = await client.post("/games", json={"mode": "solo", "player1": "Alice", "secret": ""})
    assert r.status_code == 201


async def test_create_duo_game(client):
    r = await client.post("/games", json={"mode": "duo", "player1": "Alice", "player2": "Bob", "secret": "5678"})
    assert r.status_code == 201
    body = r.json()
    assert body["mode"] == "duo"
    assert body["player2"] == "Bob"


async def test_create_game_invalid_mode(client):
    r = await client.post("/games", json={"mode": "triple", "player1": "Alice", "secret": "1234"})
    assert r.status_code == 400


async def test_create_duo_missing_player2(client):
    r = await client.post("/games", json={"mode": "duo", "player1": "Alice", "secret": "1234"})
    assert r.status_code == 400


async def test_create_game_invalid_secret(client):
    r = await client.post("/games", json={"mode": "solo", "player1": "Alice", "secret": "1123"})
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# /games/{id}/guess — solo
# ---------------------------------------------------------------------------

async def _create_solo(client, secret="1234", player="Alice"):
    r = await client.post("/games", json={"mode": "solo", "player1": player, "secret": secret})
    return r.json()["id"]


async def test_solo_wrong_guess(client):
    gid = await _create_solo(client)
    r = await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "5678"})
    assert r.status_code == 200
    body = r.json()
    assert body["picas"] == 0
    assert body["fijas"] == 0
    assert body["won"] is False
    assert body["finished"] is False


async def test_solo_correct_guess(client):
    gid = await _create_solo(client, secret="1234")
    r = await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "1234"})
    body = r.json()
    assert body["fijas"] == 4
    assert body["won"] is True
    assert body["finished"] is True


async def test_solo_game_over_after_win(client):
    gid = await _create_solo(client, secret="1234")
    await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "1234"})
    r = await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "5678"})
    assert r.status_code == 400


async def test_solo_max_attempts(client):
    gid = await _create_solo(client, secret="1234")
    for _ in range(10):
        await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "5678"})
    r = await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "5678"})
    assert r.status_code == 400


async def test_solo_invalid_guess_format(client):
    gid = await _create_solo(client)
    r = await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "11ab"})
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# /games/{id}/guess — duo
# ---------------------------------------------------------------------------

async def _create_duo(client, secret="1234", p1="Alice", p2="Bob"):
    r = await client.post("/games", json={"mode": "duo", "player1": p1, "player2": p2, "secret": secret})
    return r.json()["id"]


async def test_duo_turn_order(client):
    gid = await _create_duo(client)
    r1 = await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "5678"})
    assert r1.status_code == 200
    r2 = await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "9012"})
    assert r2.status_code == 400


async def test_duo_bob_wins(client):
    gid = await _create_duo(client, secret="5678")
    await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "1234"})
    r = await client.post(f"/games/{gid}/guess", json={"player": "Bob", "guess": "5678"})
    body = r.json()
    assert body["won"] is True
    assert body["winner"] == "Bob"
    assert body["finished"] is True


async def test_duo_unknown_player(client):
    gid = await _create_duo(client)
    r = await client.post(f"/games/{gid}/guess", json={"player": "Charlie", "guess": "5678"})
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# /games/{id}
# ---------------------------------------------------------------------------

async def test_get_game(client):
    gid = await _create_solo(client, secret="1234")
    r = await client.get(f"/games/{gid}")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == gid
    assert "secret" not in body


async def test_get_nonexistent_game(client):
    r = await client.get("/games/99999")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# /games/{id}/attempts
# ---------------------------------------------------------------------------

async def test_get_attempts(client):
    gid = await _create_solo(client, secret="1234")
    await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "5678"})
    r = await client.get(f"/games/{gid}/attempts")
    assert r.status_code == 200
    attempts = r.json()
    assert len(attempts) == 1
    assert attempts[0]["guess"] == "5678"


async def test_attempts_nonexistent_game(client):
    r = await client.get("/games/99999/attempts")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Root HTML endpoint
# ---------------------------------------------------------------------------

async def test_root_returns_html(client):
    r = await client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


# ---------------------------------------------------------------------------
# /numbers legacy endpoints
# ---------------------------------------------------------------------------

async def test_create_and_get_number(client):
    r = await client.post("/numbers", json={"number": 1234})
    assert r.status_code == 200
    body = r.json()
    assert body["number"] == 1234
    nid = body["id"]
    r2 = await client.get(f"/numbers/{nid}")
    assert r2.status_code == 200
    assert r2.json()["number"] == 1234


async def test_get_number_not_found(client):
    r = await client.get("/numbers/99999")
    assert r.status_code == 404


async def test_get_all_numbers(client):
    r = await client.get("/numbers")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


# ---------------------------------------------------------------------------
# Solo near-limit (9 attempts, game not finished)
# ---------------------------------------------------------------------------

async def test_solo_nine_attempts_not_finished(client):
    gid = await _create_solo(client, secret="1234")
    for _ in range(9):
        r = await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "5678"})
        assert r.status_code == 200
    r9 = await client.get(f"/games/{gid}")
    assert r9.json()["finished"] is False


# ---------------------------------------------------------------------------
# Guess on nonexistent game
# ---------------------------------------------------------------------------

async def test_guess_nonexistent_game(client):
    r = await client.post("/games/99999/guess", json={"player": "Alice", "guess": "1234"})
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Solo: wrong player
# ---------------------------------------------------------------------------

async def test_duo_solo_player_wrong(client):
    """In solo mode, a player other than player1 cannot guess."""
    gid = await _create_solo(client, player="Alice")
    r = await client.post(f"/games/{gid}/guess", json={"player": "Bob", "guess": "5678"})
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# Solo: 10th attempt finishes game (no win)
# ---------------------------------------------------------------------------

async def test_solo_10th_attempt_finishes_game(client):
    """After the 10th failed attempt game.finished = True."""
    gid = await _create_solo(client, secret="1234")
    resp = None
    for _ in range(10):
        resp = await client.post(f"/games/{gid}/guess", json={"player": "Alice", "guess": "5678"})
        assert resp.status_code == 200
    assert resp.json()["finished"] is True
    assert resp.json()["winner"] is None
