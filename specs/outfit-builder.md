# Spec — Outfit Builder

Owner domain: composing outfits from owned and/or shoppable items and previewing
them on the user's body, with a graceful fallback when rendering is uncertain.
Realizes "create outfits on your body" and "combine your clothing with shopping
clothes."

## Entities

- **Outfit** — `id`, `user_id`, `slots[]` (each: item ref + source
  `owned|catalog|resale` + category), `name`, `preview_ref`, `created_at`,
  `tags` (occasion/season).

## Flows

### Build from owned items

- User selects pieces from the closet; builder composes an on-body preview via
  multi-garment chaining (`virtual-tryon.md`).

### Combine owned + shopping items (the differentiator)

- From a catalog or resale item, the user adds owned pieces to complete the look.
- The full look is previewed on-body; shoppable items carry fit info
  (`fit-sizing.md`); owned items show known fit.

## On-body preview + collage fallback (invariant)

- Preferred output: a photoreal on-body render of the full outfit.
- If ANY item's render confidence is low (e.g., poor garment extraction of a worn
  item), that slot degrades to a **collage/flat-lay** representation, clearly
  labeled, with a "use a better photo" affordance — the builder NEVER shows a
  broken composite as the only result.

## Save / share

- Outfits are saved, named, optionally added to a plan/calendar.
- A look can be shared via link (web-friendly) for feedback.

## Relationship to other domains

- Consumes `virtual-tryon.md` (render + chaining) and `fit-sizing.md` (fit per
  shoppable item).
- Suggestions/auto-built outfits come from `recommendations.md` (later wave).

## Constraints / invariants

- Confidence-first: every preview communicates render confidence; fallback is
  always available.
- Mixed-source outfits (owned + catalog + resale) are first-class, not an edge
  case.
