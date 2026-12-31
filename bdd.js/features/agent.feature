@ai @needs_key
Feature: AI shopping agent

  Background:
    Given the shopper is on the home page
    And the shopper is logged in

  Scenario: The agent adds a product
    When the shopper asks the agent "Add one Ceramic Mug to my cart"
    Then the cart contains the product "Ceramic Mug"
