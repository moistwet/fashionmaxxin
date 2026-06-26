# Spec — Fit & Sizing Advisor

Owner domain: turning the body profile + a garment's size data into a size
recommendation with confidence and per-point fit notes. Realizes the brief's
"mirror cut, measurements and fit." Wrong-but-confident advice is the primary
risk; the design is confidence-first.

## Inputs

- **BodyProfile** measurements + confidence (`body-profile.md`).
- **Garment size data** — a size chart (measurements per size) for a catalog item,
  or, for resale, the seller-declared brand+size mapped via the brand size-chart
  knowledge base.

## Brand size-chart knowledge base

- Maps `brand + declared_size` → measurement ranges. Built and maintained as a
  first-class data asset (it is what makes the fit profile portable/cross-brand).
- Coverage is partial by nature; missing entries yield **low confidence**, not a
  guess.

## Recommendation engine (owned logic)

`recommend(body_profile, garment_size_data) -> { recommended_size, confidence, per_point_notes[] }`

- Compares **each** body measurement to the garment's corresponding dimension —
  chest, waist, hips, shoulder width, **torso length**, **arm span / sleeve
  length**, **leg length / inseam**, thigh, rise, neck — so the result reflects
  the user's PROPORTIONS, not a single overall size number.
- Accounts for the garment's **cut / fit type** (slim / relaxed / tapered /
  oversized) and ease where the size data provides it.
- Produces a recommended size, an overall confidence, and per-point notes
  ("snug at the shoulders", "sleeves run short for your arm length", "relaxed
  through the waist").
- Honors a user's stated fit preference (e.g., prefers relaxed) when known.

## Confidence contract (invariant)

- A recommendation ALWAYS carries a confidence and the _why_ (the measurement
  comparison).
- When garment size data is missing/thin, the system shows **low confidence**
  and offers "compare to an item you own that fits" — it **never fabricates a
  size or a false-precise number** (spec-accuracy discipline).

## Learning loop

- Returns, user corrections, and "fit feedback on arrival" (resale) refine the
  body profile and the listing/brand fit data over time.

## Relationship to other domains

- Surfaced inside `virtual-tryon.md` previews and `marketplace.md` item views.
- The portable profile (USP2) is the connective asset across all items.

## Out of scope (v1)

- Full 3D physical drape/fabric-stretch simulation — a **planned later wave**
  (roadmap W6 "Advanced fit"), not a v1 capability. v1 fit/cut reasoning is
  numeric + proportion-aware (above), not physics-simulated.
