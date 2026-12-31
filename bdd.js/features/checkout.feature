@checkout @payment
Feature: Checkout and dummy payment

  Background:
    Given the shopper is on the home page
    And the shopper is logged in
    And the cart contains "Wireless Earbuds"

  Scenario: Pay cash on delivery
    When the shopper checks out with cash on delivery
    Then the message contains "Pay ₹1,799 on delivery"

  Scenario: A failed online payment keeps the cart
    When the shopper pays by UPI and the payment fails
    Then the payment error contains "Payment failed"
    And the cart count is 1

  Scenario: A successful online payment
    When the shopper pays by card and the payment succeeds
    Then the message contains "demo ref DEMO-"
    And the cart count is 0

  @coupon @scripted_only
  Scenario: Apply a qualifying coupon
    When the shopper applies the coupon "SAVE10"
    Then the cart total is "₹1,619"
