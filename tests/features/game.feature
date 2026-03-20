Feature: Picas y Fijas Game API

  Background:
    Given I create a solo game with player "Ana" and secret "1234"

  Scenario: A correct guess wins the solo game
    When player "Ana" guesses "1234"
    Then the response has fijas 4
    And the game is finished
    And the winner is "Ana"

  Scenario: A wrong guess gives picas and fijas feedback
    When player "Ana" guesses "1243"
    Then the response has fijas 2
    And the response has picas 2
    And the game is not finished

  Scenario: No match gives zero picas and zero fijas
    When player "Ana" guesses "5678"
    Then the response has picas 0
    And the response has fijas 0

  Scenario: A repeated digit is rejected
    When player "Ana" guesses "1123"
    Then the guess is rejected

  Scenario Outline: Duo game enforces turn order
    Given I create a duo game with player1 "Alice", player2 "Bob", secret "1234"
    When player "<first_player>" guesses "5678"
    Then player "<wrong_player>" cannot guess next

    Examples:
      | first_player | wrong_player |
      | Alice        | Alice        |
