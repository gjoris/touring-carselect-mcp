Feature: Dealers near a postcode
  As a buyer
  I want to see which dealers have matching cars near me
  So that I can plan a visit

  Background:
    Given the API has the saved electric stock

  Scenario: Electric dealers within 40 km of Mechelen, nearest first
    When I list dealers with fuel "elektrisch", postcode "2800" and radius 40 km
    Then I get 7 dealers
    And the first dealer is "Van Mossel MG Mechelen" with 1 car at 0.0 km
    And the dealer in "Lokeren" has 2 cars from 14645 euro

  Scenario: Without a postcode the dealers with most cars come first
    When I list dealers with fuel "elektrisch"
    Then the first dealer is in "Lokeren"

  Scenario: Wrong input is refused
    When I list dealers with radius only expecting an error
    Then the error mentions "requires postcode"

  Scenario: A dealer's brands are listed once
    Given car 1656549 is listed again as 1700004 with 99 km more
    When I list dealers with fuel "elektrisch"
    Then the dealer in "Lokeren" has 3 cars of "Nissan, Opel"
