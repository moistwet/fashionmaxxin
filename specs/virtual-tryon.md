# Spec — Virtual Try-On

Owner domain: rendering a garment (or full outfit) photorealistically onto the
user's body. The rendering model is an external provider; the orchestration,
garment preparation, chaining, caching, and confidence handling are ours.

## Approach

AI photo try-on (diffusion-based garment-on-person rendering). Input: a person
image + a garment input + a garment category. Output: a generated image of the
person wearing the garment, plus a confidence and latency.

## RenderProvider interface (abstraction)

`render(person_image, garment_input, category) -> { image_ref, confidence, latency_ms }`

- Implementations selected via config/`.env`; ≥2 viable providers maintained.
- No vendor is invoked outside this interface.

## Garment input preparation

- **Catalog/clean items:** product photo / flat-lay used directly (reliable).
- **Owned / resale (worn) items:** a **garment-extraction** step segments and
  normalizes the garment from a worn/crumpled photo into a try-on-ready input.
  This step has its own confidence; below a quality threshold the item is marked
  **low-confidence** and the consumer (outfit builder) falls back to a collage
  slot.

## Multi-garment chaining

- A full outfit is rendered by chaining single-garment renders in occlusion order
  (e.g., bottom → top → outerwear), each step taking the prior result as the
  person image. Orchestrated as a workflow.
- Independent renders may be parallelized; results are progressively revealed.

## Caching & cost control

- Renders are cached keyed by (person_image_version, garment_id, category).
- Rendering is performed **on intent** (explicit "try on"), not for every catalog
  thumbnail.
- Unlimited try-ons may be gated behind a subscription tier (see
  `marketplace.md`/monetization).

## Confidence contract

- Every render returns a confidence; the UI shows a confidence badge.
- Low-confidence renders are never presented as the only option — a collage/
  flat-lay fallback is always available (`outfit-builder.md`).

## Observability

- Every provider call logs: provider, mode (real/fake), latency, confidence,
  correlation id. No body imagery in logs.

## Constraints / invariants

- The renderer is bought, not built; differentiation is the orchestration above it.
- A poor base photo triggers a guided re-shoot, never a silent bad result.
