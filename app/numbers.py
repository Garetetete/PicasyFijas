
def validate_number(number):
    if len(number) != 4:
        return False
    if not number.isdigit():
        return False
    for i in range(4):
        for j in range(i + 1, 4):
            if number[i] == number[j]:
                return False
    return True


def calculate_picas_fijas(secret: str, guess: str) -> dict:
    """
    Given a secret number and a guess (both 4-digit strings with unique digits),
    return the number of 'fijas' (correct digit + position) and
    'picas' (correct digit, wrong position).
    """
    fijas = sum(s == g for s, g in zip(secret, guess))
    picas = sum(g in secret for g in guess) - fijas
    return {"picas": picas, "fijas": fijas}
