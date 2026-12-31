@catalogue
Feature: Product catalogue
  A shopper can find products in the store.

  Background:
    Given the shopper is on the home page

  Scenario: Search for a product by name
    When the shopper searches for "rice"
    Then only the product "Basmati Rice 5 kg" is shown

  Scenario Outline: Browse a category
    When the shopper opens the "<category>" category
    Then <count> products are shown

    Examples:
      | category    | count |
      | Home        | 4     |
      | Electronics | 2     |

  Scenario: Sort products by price
    When the shopper sorts by price from low to high
    Then the prices are in rising order
