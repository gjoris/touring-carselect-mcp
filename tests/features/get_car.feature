Feature: Car details
  As a buyer
  I want the equipment, battery, warranty and dealer of one car
  So that I can judge it before calling the dealer

  Background:
    Given the API has the saved electric stock

  Scenario Outline: Details by id or URL
    When I ask for car "<ref>"
    Then I get car 1664726 "Skoda" "Enyaq" for 49990 euro
    And the warranty is 12 months

    Examples:
      | ref |
      | 1664726 |
      | https://carselect.touring.be/detail/?skoda-enyaq-suv-automaat-demo-1664726&abBranchId=11697 |
      | https://carselect.touring.be/detail/?vehicleid=1664726 |

  Scenario: Equipment flags come with their evidence
    When I ask for car "1664726"
    Then the "camera_360" flag is true from an "option"
    And the "tow_hitch" flag is true from an "option"
    And the "heat_pump" flag is unknown

  Scenario: A heat pump in the title counts as evidence
    When I ask for car "1670459"
    Then the "heat_pump" flag is true from a "title"

  Scenario: The dealer address and contact are returned
    When I ask for car "1664726"
    Then the dealer is "Groupe Autosphere Huy" in "4500" "Huy" with phone "+3242680341"

  Scenario: A sold car is reported as not found
    When I ask for car "1000001" expecting an error
    Then the error mentions "probably sold or reserved"

  Scenario: The sales status comes with its code and a caveat
    When I ask for car "1664726"
    Then the sales status is "Te Koop" with code 2
    And the availability note says to call the dealer

  Scenario: Nonsense is refused
    When I ask for car "hello" expecting an error
    Then the error mentions "must be an id"

  Scenario: Other API errors are passed on
    Given the API answers HTTP 500
    When I ask for car "1664726" expecting an error
    Then the error mentions "HTTP 500"

  Scenario: A heat pump only mentioned in the dealer remarks counts
    When I ask for car "1670217"
    Then the "heat_pump" flag is true from a "remarks"
    And the remarks are returned as plain text

  Scenario: An explicit "geen" makes a flag false
    Given car 1664726 has the remark "Geen trekhaak, wel winterbanden"
    And car 1664726 has no options
    When I ask for car "1664726"
    Then the "tow_hitch" flag is false

  Scenario: The battery warranty date is read from the remarks
    When I ask for car "1670459"
    Then the battery has 77 kWh from the "title"
    And the battery warranty runs until "2032-11-29"
