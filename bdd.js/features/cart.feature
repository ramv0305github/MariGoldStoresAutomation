@cart
Feature: Shopping cart

  Background:
    Given the shopper is on the home page
    And the shopper is logged in

  Scenario Outline: Cart total includes the delivery fee
    When the shopper adds "<product>" to the cart
    Then the cart count is 1
    And the cart total is "<total>"

    Examples:
      | product          | total  |
      | Wireless Earbuds | ₹1,799 |
      | Ceramic Mug      | ₹298   |

  Scenario: Remove a product
    Given the cart contains "Ceramic Mug"
    When the shopper removes one item from the cart
    Then the cart count is 0
