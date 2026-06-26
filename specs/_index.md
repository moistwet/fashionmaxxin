# Specs Index — Fashionmaxxin

These are the **domain-truth specifications** for Fashionmaxxin, organized by the
product's own domain ontology (not by process stage). They are the authority on
**what the system does**. Implementation plans and sequencing live in
`workspaces/fashionmaxxin/02-plans/`; this directory describes the target
behavior of each domain.

> Status note: this is a greenfield project. These specs are the **design
> authority** created during `/analyze`. As implementation lands, each spec is
> kept current with what ships (per specs-authority discipline) — no Phase-1/
> Phase-2 split-state framing or gap-trackers inside spec content (work-tracking
> lives in plans/todos).

| File                   | Domain          | Description                                                                                    |
| ---------------------- | --------------- | ---------------------------------------------------------------------------------------------- |
| `accounts-identity.md` | Accounts        | Sign-up, auth, sessions, consent & privacy state                                               |
| `body-profile.md`      | Body & Fit data | Measurements, acquisition paths, the portable fit profile, privacy                             |
| `digital-closet.md`    | Closet          | Capture, auto-tag, categorize, store owned items                                               |
| `virtual-tryon.md`     | Try-on          | Provider-abstracted rendering, garment extraction, multi-garment chaining, confidence, caching |
| `fit-sizing.md`        | Fit advisor     | Body-vs-garment comparison, size recommendation, confidence, brand size-chart KB               |
| `outfit-builder.md`    | Outfits         | Compose owned + shopping items, on-body preview, collage fallback, save/share                  |
| `marketplace.md`       | Marketplace     | Catalog/affiliate + peer-to-peer resale; search, buy, list, sell                               |
| `recommendations.md`   | Intelligence    | Outfit suggestions, closet gaps, cost-per-wear, personalized re-ranking                        |
| `data-model.md`        | Data            | Core entities, relationships, key constraints across all domains                               |

## Brief → spec traceability

Every requirement in `workspaces/fashionmaxxin/briefs/01-product-brief.md` maps to
at least one spec section:

| Brief requirement                                                               | Spec coverage                                                     |
| ------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| "create a digital closet based on the clothes you have"                         | `digital-closet.md`                                               |
| "create outfits based on it on your body"                                       | `outfit-builder.md` + `virtual-tryon.md`                          |
| "marketplace … search for other clothing pieces"                                | `marketplace.md`                                                  |
| "combine all your clothing with the shopping clothes to see how you would look" | `outfit-builder.md` §combined + `virtual-tryon.md` §multi-garment |
| "mirror the outfits cutting, measurements and fit"                              | `fit-sizing.md` + `body-profile.md`                               |
| (implicit) accounts / privacy for body data                                     | `accounts-identity.md` + `body-profile.md` §privacy               |

## Cross-cutting invariants (hold across all specs)

1. **Provider abstraction** — render and measurement vendors are accessed only
   through internal interfaces (`virtual-tryon.md`, `fit-sizing.md`).
2. **Confidence-first** — try-on and fit both expose confidence; the UI degrades
   gracefully and never asserts false precision.
3. **Privacy-by-design** — body imagery/measurements are consented, deletable, and
   never used for model training without explicit opt-in (`body-profile.md`).
4. **`.env` is the single source of truth** for provider keys and model names.
