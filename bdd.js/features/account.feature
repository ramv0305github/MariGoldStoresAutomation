@account @security
Feature: Accounts and access
  Only registered shoppers can buy, and only admins can manage the store.

  Background:
    Given the shopper is on the home page

  Scenario: Register a new account
    When the shopper registers a new account
    Then the header shows the shopper's email

  Scenario: A guest is asked to log in
    When the shopper adds "Ceramic Mug" to the cart
    Then the login dialog is shown

  Scenario: A shopper cannot use admin functions
    Given the shopper is logged in
    Then the admin orders API answers with status 403
