# profile onboarding

## Feature overview

Collect identity, food safety and delivery details.

## User stories

I can set a budget, edit my address and distinguish allergies from dislikes.

## Functional requirements

Register using a supported city and diet. Edit the name, medical allergens, address and coordinates in settings.

## Business rules

Use server enums and city centres. Treat ordinary dislikes as preferences.

## API contracts

POST /api/auth/register, GET and PUT /api/me, PUT /api/me/address, GET /api/catalogue.

## Data model

Migration f06_name adds an optional display name. One address per user.

## Edge cases

Existing users may have no name. Profile and address are separate writes, so recheck both after interruption.

## Acceptance criteria

A newly registered customer can save an address and see restrictions in chat.

## Test cases

Journey A registers and onboards. Journey D checks diet, allergy and spending limits.

## Implementation status

Implemented in Phase 4.
