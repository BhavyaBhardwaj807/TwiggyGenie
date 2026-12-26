# Semantic food discovery

## Behaviour

Broad cravings use a taste category when the user has not named a dish. A named
dish remains a dish search. English, Hindi and Hinglish requests are interpreted
by the configured model, with local grounding for common expressions.

## Product category and temperature

The plan separates `product_category` (food or beverage), `category_source`
(explicit or inferred), `temperature`, `temperature_required`, `meal_type`,
`taste` and `dish`. Explicit product categories are hard MCP filters. Inferred
categories are not filters. Temperature is distinct from refreshing taste.
Only a required temperature is filtered. A soft temperature preference is
disclosed as unverified when the catalogue lacks serving-temperature data.

The source catalogue has no beverage or serving-temperature field. Reviewed
name classifications in `app/menus/semantics.py` identify food and limited meal
groups. Unknown names remain unclassified. The source dataset is unchanged.
There are currently no verified beverages or serving-temperature annotations.
An explicit beverage request returns no food cards and offers food only as an
option. A clear affirmative to that offer starts a read-only food search with
the existing safety and budget constraints. It cannot authorize checkout.

Evaluation reports intent recognition, category, taste, specific dish, dietary
and allergy, budget, no-result, text/card consistency and overall constraints
separately. Card-only dimensions are inapplicable for empty results. A correct
empty result passes no-result and overall constraint checks.

## Search and safety

The agent passes taste to the authenticated MCP search. The catalogue service
filters using reviewed dish-name categories in `app/menus/tastes.py`. Unknown
names have no taste tags. Categories describe relevance and do not establish
ingredients, dietary suitability or allergen safety. Existing profile, cart and
current-turn safety filters continue to apply. Spiciness uses the catalogue's
numeric spice level.

Search does not remove a requested dish or taste to fill cards. Diagnostic
searches can explain a possible change to spice, cuisine or restaurant limits.
Changing a constraint requires user consent. Results and prices in the reply
come from the same records as the cards.

## Context

Carry safety restrictions and applicable budgets across turns. Carry taste for
short follow-ups such as “more”; fresh requests replace the previous taste.
Historical preferences can rank eligible records and cannot authorize actions.

## Verification

The parametrized agent/MCP tests use mocked model extraction and the seeded
catalogue. They cover multilingual cravings, safety filters, missing results and
new intent. Live model interpretation requires separate provider evaluation.
