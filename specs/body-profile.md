# Spec — Body Profile (Measurements & Portable Fit Profile)

Owner domain: the user's body measurements, how they are acquired, the portable
fit profile, and the privacy contract around body data. This is the platform's
most sensitive data and one of its two moat assets (the portable profile).

## Entities

- **BodyProfile** — `user_id`, `measurements[]`, `overall_confidence`,
  `source` (self_report | photo_estimated | manual), `updated_at`.
- **Measurement** — `name` (the full proportion set: chest, waist, hips,
  shoulder width, torso length, arm span / sleeve length, leg length / inseam,
  thigh, rise, neck, height), `value`, `unit`, `confidence`, `source`. The
  profile captures PROPORTIONS, not just height/weight — this is what lets the
  fit engine reason about cut.
- **BodyPhoto** — `user_id`, `image_ref`, `purpose` (tryon_base | measurement),
  `created_at`. Stored encrypted; reference only.

## Acquisition paths (multi-path by design)

1. **Self-report (instant):** height, weight, and a known good-fitting brand+size
   → derive an initial measurement set. Confidence: low–medium.
2. **Photo-estimated:** front + side photos → MeasurementProvider returns
   measurements with per-measurement confidence. Confidence: medium–high.
3. **Manual:** user enters/corrects any measurement; correcting raises that
   measurement's confidence and is authoritative over estimates.

## Portable fit profile

- One profile travels across **every** catalog item and resale listing — it is
  not retailer-scoped. This portability is the differentiator (USP2).
- The profile feeds `fit-sizing.md` for all size recommendations.

## Confidence contract

- Every measurement and the overall profile expose a confidence.
- Recommendations downstream MUST surface confidence and never present a
  fabricated/false-precise value (see `fit-sizing.md`).

## Privacy contract (invariant)

- Body imagery + measurements stored encrypted; access requires active consent.
- **Model-training opt-in defaults OFF**; body data is never used to train/improve
  models without explicit per-user opt-in.
- User can view all stored body data and **delete any photo or all body data**
  immediately and irreversibly.
- Self-report path exists specifically so privacy-averse users can use the app
  without uploading photos.

## MeasurementProvider interface (abstraction)

`estimate(input: photos | self_report) -> { measurements[], confidence_per }`

- Implementations selected via config/`.env`; ≥2 viable providers maintained.
- No vendor is called outside this interface.
