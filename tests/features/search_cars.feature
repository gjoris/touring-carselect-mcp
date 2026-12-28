Feature: Search the Touring CarSelect stock
  As a buyer looking for a car
  I want to search the stock by brand, fuel, price, year, km and distance
  So that I only see cars I could go and look at

  Background:
    Given the API has the saved electric stock

  Scenario: Electric cars within 50 km of Mechelen, nearest first
    When I search with fuel "elektrisch", postcode "2800" and radius 50 km
    Then I get 8 cars
    And the first car is 1662704 at 0.0 km from "Mechelen"
    And every car has a distance of at most 50 km
    And the API was asked for fuel ids "3"

  Scenario: A budget is applied by the site and re-checked locally
    Given the site ignores the filters
    When I search with fuel "elektrisch", price at most 35000, postcode "2800" and radius 50 km
    Then I get 6 cars
    And every car costs at most 35000 euro

  Scenario: Price bounds are widened by one euro for the site's strict filter
    When I search with fuel "elektrisch" and price between 16199 and 16445
    Then I get 2 cars
    And the API was asked for "PriceFrom" "16198" and "PriceTo" "16446"

  Scenario: Brand goes to the site as an id from the search plugin
    When I search with brand "nissan"
    Then I get 2 cars
    And the API was asked for brand id "78"

  Scenario: An unknown brand lists the known ones
    When I search with brand "Trabant" expecting an error
    Then the error mentions "known brands"

  Scenario: Model is matched on the model name
    When I search with model "MG4"
    Then I get 2 cars
    And every car is a "MG"

  Scenario: Year and km are re-checked locally, also when the site ignores them
    Given the site ignores the filters
    When I search with year from 2024 to 2025 and at most 25000 km
    Then I get 3 cars

  Scenario: A car without km is left out when km is filtered
    Given the site ignores the filters
    When I search with at most 100000 km
    Then car 1656979 is not in the results

  Scenario: Other fuels are left out even when the site returns them
    Given the stock also has a diesel car
    And the site ignores the filters
    When I search with fuel "electric"
    Then I get 13 cars

  Scenario: The stock is read page by page
    Given the stock is copied to 250 cars
    When I search without filters
    Then I get 250 cars in 3 pages

  Scenario: A very large search stops at the page limit
    Given the stock is copied to 250 cars
    And the page limit is 2
    When I search without filters
    Then I get 200 cars in 2 pages
    And the result says it was truncated

  Scenario: Without a postcode the cheapest car comes first
    When I search without filters
    Then the first car is 1662211

  Scenario Outline: Wrong input is refused
    When I search with <input> expecting an error
    Then the error mentions "<message>"

    Examples:
      | input              | message           |
      | radius only        | requires postcode |
      | postcode "abcd"    | unknown Belgian   |
      | fuel "steam"       | unknown fuel      |

  Scenario: API errors are passed on
    Given the API answers HTTP 429
    When I search with fuel "elektrisch" expecting an error
    Then the error mentions "rate-limiting"

  Scenario: Brand is re-checked locally
    Given the site ignores the filters
    When I search with brand "nissan"
    Then I get 2 cars

  Scenario: A car listed twice is returned once
    Given car 2 repeats car 1
    When I search without filters
    Then I get 12 cars

  Scenario: A dealer with postcode and town swapped still gets a distance
    When I search with fuel "elektrisch", postcode "2800" and radius 50 km
    Then car 1645153 is in the results at 21.5 km

  Scenario: Battery capacity comes from the title when the dealer left the field empty
    When I search with fuel "elektrisch"
    Then car 1664726 has 82 kWh from the "title"
    And car 1662704 has 64 kWh from the "api"

  Scenario: A car listed twice with the same VIN is returned once
    Given car 1664726 is listed again as 1700001 at another branch
    When I search without filters
    Then I get 13 cars
    And car 1664726 is also listed as 1700001

  Scenario: An identical car without VIN at the same dealer is returned once
    Given car 1667052 is listed again as 1700002 without VIN
    When I search without filters
    Then I get 13 cars
    And car 1667052 is also listed as 1700002

  Scenario: Two similar cars with different km stay apart
    Given car 1667052 is listed again as 1700003 with 99 km more
    When I search without filters
    Then I get 14 cars

  Scenario: An identical car is returned once when only one listing has a VIN
    Given car 1667052 is listed again as 1700005 without VIN on the copy
    When I search without filters
    Then I get 13 cars
    And car 1667052 is also listed as 1700005

  Scenario: Identical cars with different VINs stay apart
    Given car 1667052 is listed again as 1700006 with another VIN
    When I search without filters
    Then I get 14 cars
