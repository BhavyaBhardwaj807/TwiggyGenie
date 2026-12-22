# multilingual hinglish

## Feature overview

Detect script and common Romanized words, optionally call Mayura for an English interpretation, and render localized text around the original catalogue values.

## User stories

As a customer I want to use Hindi, English and Romanized Hinglish without losing my restrictions.

## Functional requirements

Detect script and common Romanized words, optionally call Mayura for an English interpretation, and render localized text around the original catalogue values.

## Business rules

Keep the original message. Compare recognized exclusions, negation, budget, count, ETA and diet. Only the original can authorize checkout.

## API contracts

Use the authenticated conversation routes and event envelope in [README](../../README.md). Each turn belongs to the signed bearer subject.

## Data model

The conversations row holds a typed State, ordered Turn records and lease fields. A separate encrypted vault holds the pending handle. Commerce records remain authoritative.

## Edge cases

A conflicting translation asks for clarification. A timeout uses original input and marks the turn as fallback. Code-mixing detection and lexical checks are heuristic.

## Acceptance criteria

Exercise the normal flow and the edge cases above against the local MCP server. Verify that other users cannot affect the conversation and that no bearer or confirmation secrets appear in events.

## Test cases

Run test_language, test_conflict_and_fallback, test_adversarial in backend/tests/test_agent.py.

## Implementation status

Implemented in Phase 3. Provider-dependent behavior has deterministic test coverage. Live model capabilities require configured keys.

### Phase 4 browser acceptance

The composer and history render UTF-8 directly. Browser tests cover Hindi after reload, Hinglish quantity changes and approval. The optional live test checks translation, reasoning usage and catalogue results.

### Phase 5 regression coverage

Preserve Devanagari combining marks in allergen matches. Resolve explicit Hindi and Romanized first or second references using current options only. Ask for clarification on ambiguous allergy spellings and translation conflicts.

### Phase 5.1

Resolve literal quantity changes against one authoritative line. For ordinal operations use current recommendations for selection and current cart order for removal. Ask for clarification if a referent is absent or ambiguous. Preserve explicit approval as a separate turn. Regression cases include Do kar do, Ek aur add karo and Doosra wala hata do.
