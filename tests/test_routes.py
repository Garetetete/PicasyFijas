"""
Direct async endpoint tests — call route handler functions without the HTTP/ASGI
layer so coverage.py traces every line (Starlette's TaskGroup otherwise runs
handlers in new asyncio Tasks that don't inherit the coverage tracer).
"""
import asyncio
import os
import pytest
from fastapi import HTTPException
from sqlmodel import SQLModel
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.main import (
    create_game, get_game, get_attempts, make_guess, _game_response,
    get_numbers, create_number, get_number,
)
from app.models import Game, Attempt, GameCreate, GuessCreate, NumberCreate

TEST_DB_URL = "sqlite+aiosqlite:///./test_routes.db"
_engine = create_async_engine(TEST_DB_URL, echo=False, poolclass=NullPool)


async def _make_session() -> AsyncSession:
    factory = sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)
    return factory()


async def _setup():
    async with _engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


@pytest.fixture(autouse=True, scope="module")
def setup_db():
    asyncio.run(_setup())
    yield
    if os.path.exists("test_routes.db"):
        os.remove("test_routes.db")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _new_solo_game(secret="1234", player="Alice") -> tuple:
    """Returns (game_id, session). Caller must close session."""
    session = await _make_session()
    game_data = GameCreate(mode="solo", player1=player, secret=secret)
    result = await create_game(game_data, session)
    game_id = result["id"]
    await session.close()
    return game_id


async def _new_duo_game(secret="1234", p1="Alice", p2="Bob") -> int:
    session = await _make_session()
    game_data = GameCreate(mode="duo", player1=p1, player2=p2, secret=secret)
    result = await create_game(game_data, session)
    game_id = result["id"]
    await session.close()
    return game_id


# ---------------------------------------------------------------------------
# create_game
# ---------------------------------------------------------------------------

async def test_create_game_invalid_mode_direct():
    session = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await create_game(GameCreate(mode="bad", player1="Alice", secret="1234"), session)
        assert exc.value.status_code == 400
    finally:
        await session.close()


async def test_create_game_duo_missing_player2_direct():
    session = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await create_game(GameCreate(mode="duo", player1="Alice", secret="1234"), session)
        assert exc.value.status_code == 400
    finally:
        await session.close()


async def test_create_game_invalid_secret_direct():
    session = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await create_game(GameCreate(mode="solo", player1="Alice", secret="1123"), session)
        assert exc.value.status_code == 400
    finally:
        await session.close()


# ---------------------------------------------------------------------------
# get_game
# ---------------------------------------------------------------------------

async def test_get_game_found():
    game_id = await _new_solo_game()
    session = await _make_session()
    try:
        result = await get_game(game_id, session)
        assert result["id"] == game_id
        assert result["mode"] == "solo"
        assert "secret" not in result
    finally:
        await session.close()


async def test_get_game_not_found():
    session = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await get_game(99999, session)
        assert exc.value.status_code == 404
    finally:
        await session.close()


# ---------------------------------------------------------------------------
# get_attempts
# ---------------------------------------------------------------------------

async def test_get_attempts_empty():
    game_id = await _new_solo_game()
    session = await _make_session()
    try:
        attempts = await get_attempts(game_id, session)
        assert attempts == []
    finally:
        await session.close()


async def test_get_attempts_not_found():
    session = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await get_attempts(99999, session)
        assert exc.value.status_code == 404
    finally:
        await session.close()


async def test_get_attempts_after_guess():
    game_id = await _new_solo_game(secret="1234")
    # Make a guess
    session = await _make_session()
    await make_guess(game_id, GuessCreate(player="Alice", guess="5678"), session)
    await session.close()
    # Now fetch attempts
    session2 = await _make_session()
    try:
        attempts = await get_attempts(game_id, session2)
        assert len(attempts) == 1
        assert attempts[0].guess == "5678"
    finally:
        await session2.close()


# ---------------------------------------------------------------------------
# make_guess — solo
# ---------------------------------------------------------------------------

async def test_make_guess_wrong():
    game_id = await _new_solo_game(secret="1234")
    session = await _make_session()
    try:
        result = await make_guess(game_id, GuessCreate(player="Alice", guess="5678"), session)
        assert result["picas"] == 0
        assert result["fijas"] == 0
        assert result["won"] is False
        assert result["finished"] is False
    finally:
        await session.close()


async def test_make_guess_correct():
    game_id = await _new_solo_game(secret="1234")
    session = await _make_session()
    try:
        result = await make_guess(game_id, GuessCreate(player="Alice", guess="1234"), session)
        assert result["fijas"] == 4
        assert result["won"] is True
        assert result["finished"] is True
        assert result["winner"] == "Alice"
    finally:
        await session.close()


async def test_make_guess_game_not_found():
    session = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await make_guess(99999, GuessCreate(player="Alice", guess="1234"), session)
        assert exc.value.status_code == 404
    finally:
        await session.close()


async def test_make_guess_already_finished():
    game_id = await _new_solo_game(secret="1234")
    # Win the game
    session = await _make_session()
    await make_guess(game_id, GuessCreate(player="Alice", guess="1234"), session)
    await session.close()
    # Try again
    session2 = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await make_guess(game_id, GuessCreate(player="Alice", guess="5678"), session2)
        assert exc.value.status_code == 400
    finally:
        await session2.close()


async def test_make_guess_invalid_format():
    game_id = await _new_solo_game()
    session = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await make_guess(game_id, GuessCreate(player="Alice", guess="11ab"), session)
        assert exc.value.status_code == 400
    finally:
        await session.close()


async def test_make_guess_wrong_solo_player():
    game_id = await _new_solo_game(player="Alice")
    session = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await make_guess(game_id, GuessCreate(player="Bob", guess="5678"), session)
        assert exc.value.status_code == 400
    finally:
        await session.close()


async def test_make_guess_solo_max_attempts():
    game_id = await _new_solo_game(secret="1234")
    for _ in range(10):
        session = await _make_session()
        await make_guess(game_id, GuessCreate(player="Alice", guess="5678"), session)
        await session.close()
    session = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await make_guess(game_id, GuessCreate(player="Alice", guess="5678"), session)
        assert exc.value.status_code == 400
    finally:
        await session.close()


# ---------------------------------------------------------------------------
# make_guess — duo
# ---------------------------------------------------------------------------

async def test_make_guess_duo_wrong_turn():
    game_id = await _new_duo_game(secret="1234")
    # Bob tries first (Alice should go first)
    session = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await make_guess(game_id, GuessCreate(player="Bob", guess="5678"), session)
        assert exc.value.status_code == 400
    finally:
        await session.close()


async def test_make_guess_duo_winner():
    game_id = await _new_duo_game(secret="5678")
    # Alice guesses wrong
    session = await _make_session()
    await make_guess(game_id, GuessCreate(player="Alice", guess="1234"), session)
    await session.close()
    # Bob guesses correctly
    session2 = await _make_session()
    try:
        result = await make_guess(game_id, GuessCreate(player="Bob", guess="5678"), session2)
        assert result["won"] is True
        assert result["winner"] == "Bob"
    finally:
        await session2.close()


async def test_make_guess_duo_turn_alternates():
    game_id = await _new_duo_game(secret="1234")
    session = await _make_session()
    await make_guess(game_id, GuessCreate(player="Alice", guess="5678"), session)
    await session.close()
    # Now it's Bob's turn — Alice can't go again
    session2 = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await make_guess(game_id, GuessCreate(player="Alice", guess="9012"), session2)
        assert exc.value.status_code == 400
    finally:
        await session2.close()


# ---------------------------------------------------------------------------
# _game_response helper
# ---------------------------------------------------------------------------

def test_game_response_with_secret():
    game = Game(
        id=1, mode="solo", secret="1234", player1="Alice",
        player2=None, current_turn="Alice", winner=None, finished=False
    )
    data = _game_response(game, include_secret=True)
    assert data["secret"] == "1234"


def test_game_response_without_secret():
    game = Game(
        id=1, mode="solo", secret="1234", player1="Alice",
        player2=None, current_turn="Alice", winner=None, finished=False
    )
    data = _game_response(game, include_secret=False)
    assert "secret" not in data


# ---------------------------------------------------------------------------
# Legacy /numbers endpoints (direct calls to cover Starlette-bypassed lines)
# ---------------------------------------------------------------------------

async def test_get_numbers_empty():
    session = await _make_session()
    try:
        result = await get_numbers(session)
        assert isinstance(result, list)
    finally:
        await session.close()


async def test_create_and_get_number_direct():
    session = await _make_session()
    try:
        created = await create_number(NumberCreate(number="1234"), session)
        assert created.number == 1234
    finally:
        await session.close()


async def test_get_number_found():
    # Create a number first
    session = await _make_session()
    created = await create_number(NumberCreate(number="5678"), session)
    num_id = created.id
    await session.close()
    # Now fetch it
    session2 = await _make_session()
    try:
        result = await get_number(num_id, session2)
        assert result.number == 5678
    finally:
        await session2.close()


async def test_get_number_not_found_direct():
    session = await _make_session()
    try:
        with pytest.raises(HTTPException) as exc:
            await get_number(99999, session)
        assert exc.value.status_code == 404
    finally:
        await session.close()
