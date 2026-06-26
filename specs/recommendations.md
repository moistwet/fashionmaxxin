# Spec — Recommendations & Insights

Owner domain: turning the user's closet, body profile, and behavior into useful
guidance — what to wear, what to buy, what to sell — and personalizing discovery.
This is the engagement/retention and personalization layer (network behaviors
2–3).

## Capabilities

- **Outfit suggestions** — build wearable outfits from owned items (optionally
  weather/calendar aware); each suggestion is previewable on-body.
- **Closet-gap analysis** — identify missing pieces that would complete more
  outfits → "what to buy" (linked to marketplace, fit-aware).
- **Cost-per-wear & wardrobe value** — per-item economics; resale-value estimates.
- **What-to-sell** — surface rarely-worn items as resale candidates.
- **Personalized re-ranking** — re-rank catalog + resale search by what FITS the
  user and what COMPLETES looks they already own.

## Inputs

- Closet (`digital-closet.md`), body/fit profile (`body-profile.md`,
  `fit-sizing.md`), outfit history (`outfit-builder.md`), purchase/wear/sell
  behavior.

## Personalization contract

- Recommendations are conditioned on the individual's body, closet, and stated
  preferences (e.g., relaxed fits) — the portable fit profile is the connective
  signal that makes every connected source personalized.

## AI usage

- Styling/suggestion assistance may use the AI-agent layer (Kaizen); models are
  read from `.env`, never hardcoded; outputs are suggestions, not authority.

## Constraints / invariants

- Suggestions never assert fit/size beyond the confidence the fit engine provides.
- Insights derived from user data respect the privacy contract
  (`body-profile.md`).
