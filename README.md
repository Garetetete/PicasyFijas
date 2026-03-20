# Picas y Fijas

Juego de adivinar un número de 4 dígitos únicos. Una **pica** es un dígito correcto en posición incorrecta; una **fija** es un dígito correcto en posición correcta.

---

## Historias de usuario

### HU-1 — Validar número
**Como** jugador  
**Quiero** validar si un número de 4 dígitos es válido para iniciar el juego  
**Para** saber si puedo usarlo como secreto o como intento  

**Criterios de aceptación:**
- El número debe tener exactamente 4 dígitos.
- Todos los dígitos deben ser distintos entre sí.
- Solo se permiten caracteres numéricos.
- La API `GET /validate/{number}` devuelve `{"valid": true/false}`.

---

### HU-2 — Jugar en modo solo (vs máquina)
**Como** jugador solitario  
**Quiero** jugar contra la máquina con un número secreto generado automáticamente  
**Para** divertirme sin necesitar un oponente  

**Criterios de aceptación:**
- El sistema genera un número secreto de 4 dígitos únicos al crear la partida.
- El jugador tiene un máximo de **10 intentos**.
- Tras cada intento, el sistema devuelve el número de picas y fijas.
- Si el jugador acierta, la partida termina con `winner = nombre_jugador`.
- Si agota los 10 intentos sin acertar, la partida termina como `finished=true`, `winner=null`.
- El número secreto **nunca** se expone en ninguna respuesta de la API.

---

### HU-3 — Jugar en modo duo (2 jugadores)
**Como** dos jugadores en la misma sesión  
**Quiero** turnarnos para adivinar un número que el otro puso  
**Para** competir y ver quién lo adivina primero  

**Criterios de aceptación:**
- Jugador 2 introduce el número secreto al crear la partida.
- Los jugadores se alternan de turno; si un jugador intenta en turno ajeno, el servidor devuelve error 400.
- El primero en acertar gana (`winner = nombre`).
- La partida queda `finished=true` en cuanto hay ganador.
- Ambos jugadores se identifican solo con su nombre (sin autenticación).

---

### HU-4 — Ver historial de intentos
**Como** jugador  
**Quiero** ver todos mis intentos con sus picas y fijas  
**Para** razonar cuál puede ser el número secreto  

**Criterios de aceptación:**
- `GET /games/{id}/attempts` devuelve lista de intentos con `player`, `guess`, `picas`, `fijas`.
- Los intentos aparecen en orden cronológico.

---

## Arquitectura

```
FastAPI (uvicorn)  ←→  PostgreSQL (asyncpg + SQLModel)
      ↑
   Jinja2 + JS (frontend)
```

## Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/` | Interfaz web |
| GET | `/validate/{number}` | Valida un número |
| POST | `/games` | Crea partida (solo/duo) |
| GET | `/games/{id}` | Estado de partida |
| GET | `/games/{id}/attempts` | Historial de intentos |
| POST | `/games/{id}/guess` | Realizar un intento |
| GET | `/numbers` | Números almacenados (legacy) |
| POST | `/numbers` | Guardar número (legacy) |

## Correr localmente

```bash
# Levantar todo (webapp + db + tests)
docker compose up

# Solo la app
docker compose up webapp db

# Solo Unit + BDD tests
docker compose run --rm unittests

# Solo E2E
docker compose run --rm e2e
```

## Tests

```bash
# Dentro del contenedor / entorno con las dependencias instaladas
pytest               # unit + BDD + coverage (≥80% obligatorio)
pytest e2e/          # E2E Playwright (requiere webapp corriendo)
flake8 app/ tests/   # análisis estático
```

## CI/CD (GitHub Actions)

Pipeline en `.github/workflows/ci.yml`:

1. **lint** — `flake8` sobre `app/`, `tests/`, `e2e/`
2. **unit-tests** — pytest con coverage ≥ 80 % (falla el pipeline si no se alcanza)
3. **e2e** — Docker Compose levanta la app y corre los tests Playwright
4. **sonar** — SonarCloud (opcional, activar con variable `SONAR_ENABLED=true` y secret `SONAR_TOKEN`)

## Ejemplo de uso (curl)

```bash
# Crear partida solo
curl -X POST http://localhost:8000/games \
  -H "Content-Type: application/json" \
  -d '{"mode":"solo","player1":"Ana","secret":""}'

# Adivinar
curl -X POST http://localhost:8000/games/1/guess \
  -H "Content-Type: application/json" \
  -d '{"player":"Ana","guess":"1234"}'
```
