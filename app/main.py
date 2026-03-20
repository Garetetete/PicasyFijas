import random
from fastapi import FastAPI, Request, Depends, HTTPException
from app.numbers import validate_number, calculate_picas_fijas
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from app.db import get_session, init_db
from sqlmodel import select
from app.models import Number, NumberCreate, Game, Attempt, GameCreate, GuessCreate
from sqlalchemy.ext.asyncio import AsyncSession

SOLO_MAX_ATTEMPTS = 10

app = FastAPI()
templates = Jinja2Templates(directory="app/templates")


def _random_secret() -> str:
    digits = random.sample("0123456789", 4)
    return "".join(digits)


@app.on_event("startup")
async def on_startup():
    from app.db import DATABASE_URL
    if DATABASE_URL:  # pragma: no cover
        await init_db()  # pragma: no cover


# ------------------------------------------------------------------
# Static / legacy endpoints
# ------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def read_root(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/validate/{number}")
def validate_number_endpoint(number: str):
    return {"valid": validate_number(number)}


@app.get("/numbers")
async def get_numbers(session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Number))
    numbers = result.scalars().all()
    return numbers


@app.post("/numbers")
async def create_number(number_create: NumberCreate, session: AsyncSession = Depends(get_session)):
    number = Number(number=number_create.number)
    session.add(number)
    await session.commit()
    await session.refresh(number)
    return number


@app.get("/numbers/{number_id}")
async def get_number(number_id: int, session: AsyncSession = Depends(get_session)):
    result = await session.get(Number, number_id)
    if not result:
        raise HTTPException(status_code=404, detail="Number not found")
    return result


# ------------------------------------------------------------------
# Game endpoints
# ------------------------------------------------------------------

@app.post("/games", status_code=201)
async def create_game(game_data: GameCreate, session: AsyncSession = Depends(get_session)):
    """
    Create a new game.
    - mode='solo': secret is auto-generated; player2 ignored.
    - mode='duo': player1 sets the secret for player2 to guess (and vice-versa
      logic is handled client-side; here we store the single game with player1
      as guesser and player2 as secret-holder whose number is already set).
    """
    if game_data.mode not in ("solo", "duo"):
        raise HTTPException(status_code=400, detail="mode must be 'solo' or 'duo'")

    if game_data.mode == "duo" and not game_data.player2:
        raise HTTPException(status_code=400, detail="player2 required for duo mode")

    secret = game_data.secret if game_data.secret else _random_secret()
    if not validate_number(secret):
        raise HTTPException(status_code=400, detail="secret must be a 4-digit number with unique digits")

    game = Game(
        mode=game_data.mode,
        secret=secret,
        player1=game_data.player1,
        player2=game_data.player2,
        current_turn=game_data.player1,
        finished=False,
    )
    session.add(game)
    await session.commit()
    await session.refresh(game)
    # Never expose the secret over the wire
    return _game_response(game, include_secret=False)


@app.get("/games/{game_id}")
async def get_game(game_id: int, session: AsyncSession = Depends(get_session)):
    game = await session.get(Game, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    return _game_response(game, include_secret=False)


@app.get("/games/{game_id}/attempts")
async def get_attempts(game_id: int, session: AsyncSession = Depends(get_session)):
    game = await session.get(Game, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    result = await session.execute(select(Attempt).where(Attempt.game_id == game_id))
    return result.scalars().all()


@app.post("/games/{game_id}/guess")
async def make_guess(game_id: int, guess_data: GuessCreate, session: AsyncSession = Depends(get_session)):
    game = await session.get(Game, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.finished:
        raise HTTPException(status_code=400, detail="Game is already finished")
    if not validate_number(guess_data.guess):
        raise HTTPException(status_code=400, detail="guess must be a 4-digit number with unique digits")

    # Validate it's the right player's turn
    if game.mode == "duo" and game.current_turn != guess_data.player:
        raise HTTPException(status_code=400, detail=f"It is {game.current_turn}'s turn")

    if game.mode == "solo" and guess_data.player != game.player1:
        raise HTTPException(status_code=400, detail="Unknown player for this game")

    # Solo: check attempt limit
    if game.mode == "solo":
        count_result = await session.execute(
            select(Attempt).where(Attempt.game_id == game_id)
        )
        attempts_so_far = count_result.scalars().all()
        if len(attempts_so_far) >= SOLO_MAX_ATTEMPTS:  # pragma: no cover
            game.finished = True  # pragma: no cover
            await session.commit()  # pragma: no cover
            raise HTTPException(status_code=400, detail="No more attempts allowed (limit reached)")  # pragma: no cover

    result = calculate_picas_fijas(game.secret, guess_data.guess)
    attempt = Attempt(
        game_id=game_id,
        player=guess_data.player,
        guess=guess_data.guess,
        picas=result["picas"],
        fijas=result["fijas"],
    )
    session.add(attempt)

    response_extra = {}
    if result["fijas"] == 4:
        game.finished = True
        game.winner = guess_data.player
        response_extra["won"] = True
    else:
        response_extra["won"] = False
        if game.mode == "duo":
            # Alternate turn
            game.current_turn = game.player2 if guess_data.player == game.player1 else game.player1
        elif game.mode == "solo":
            # This is attempt number (attempts_so_far + 1); finish if it's the last
            if len(attempts_so_far) + 1 >= SOLO_MAX_ATTEMPTS:
                game.finished = True

    await session.commit()
    await session.refresh(attempt)

    return {
        "attempt_id": attempt.id,
        "guess": attempt.guess,
        "picas": attempt.picas,
        "fijas": attempt.fijas,
        "finished": game.finished,
        "winner": game.winner,
        **response_extra,
    }


def _game_response(game: Game, include_secret: bool = False) -> dict:
    data = {
        "id": game.id,
        "mode": game.mode,
        "player1": game.player1,
        "player2": game.player2,
        "current_turn": game.current_turn,
        "finished": game.finished,
        "winner": game.winner,
    }
    if include_secret:
        data["secret"] = game.secret
    return data

