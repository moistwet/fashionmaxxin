# Spec — Data Model (Cross-Domain)

The core entities and relationships across all domains. Persistence is via the
DataFlow layer (no raw SQL/ORM); this spec is the conceptual model, not DDL.

## Entities & key relationships

```
User 1──1 BodyProfile 1──* Measurement
User 1──* BodyPhoto
User 1──* ClosetItem
User 1──* Outfit *──* (ClosetItem | MarketItem)   [via OutfitSlot]
User 1──* Listing (resale)        Listing *──1 ClosetItem (optional origin)
User 1──* Order                   Order   *──1 MarketItem
MarketItem *──0..1 SizeChart      Brand   1──* SizeChart   (size-chart KB)
RenderResult *──1 (person photo version, garment, category)   [cache]
FitRecommendation *──1 (BodyProfile version, MarketItem|ClosetItem)
ConsentState 1──1 User
```

## Entity notes

- **User / Session / ConsentState** — `accounts-identity.md`.
- **BodyProfile / Measurement / BodyPhoto** — `body-profile.md`. Body imagery
  encrypted; references only; cascade-deleted on request.
- **ClosetItem** — `digital-closet.md`. May become a resale Listing.
- **Outfit / OutfitSlot** — `outfit-builder.md`. A slot references either a
  ClosetItem (owned) or a MarketItem (catalog/resale) + source tag.
- **MarketItem / SizeChart / Brand** — `marketplace.md` + `fit-sizing.md`. The
  Brand→SizeChart relationship is the portable-fit knowledge base.
- **Listing / Order** — `marketplace.md` resale + purchase records.
- **RenderResult** — `virtual-tryon.md` cache, keyed for reuse + cost control.
- **FitRecommendation** — `fit-sizing.md`, versioned against the body profile.

## Cross-cutting constraints

- Every entity carrying user content supports deletion that cascades to derived
  artifacts (render cache, fit recommendations).
- Multi-tenancy/white-label (later) implies a tenant scope on shared entities —
  designed for, enforced by the access-control layer when introduced.
- Confidence is a first-class field on Measurement, RenderResult, and
  FitRecommendation — never dropped on the way to the UI.
- No secrets/PII in logs; provider keys/model names from `.env`.
