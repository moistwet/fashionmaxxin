# Spec — Marketplace (Catalog + Resale)

Owner domain: discovering and acquiring clothing — both retailer/brand **catalog**
(affiliate) and **peer-to-peer resale**. Both share a common item + search model;
resale adds listing, transaction, shipping, and trust subsystems.

## Common model

- **MarketItem** — `id`, `source` (catalog | resale), `title`, `images[]`,
  `brand`, `price`, `currency`, `size_options` / `declared_size`, `size_chart_ref`,
  `availability`, `buy_target` (affiliate URL | internal listing), `seller_id?`.
- **Search** — query across catalog + resale; filterable by category/brand/price/
  size; re-rankable by fit + closet completion (`recommendations.md`).

## Catalog / affiliate

- **Ingestion:** scheduled import from affiliate network feeds; normalize into
  MarketItem; freshness checks on price/availability/link health.
- **Buy:** affiliate redirect or in-app checkout where supported; commission is
  the monetization surface.
- Catalog is **not two-sided** — populated from feeds on day one.

## Peer-to-peer resale

- **Listing** — created from a ClosetItem in 2 taps (photos + metadata pre-fill),
  or from scratch: price, condition, brand+size, description.
- **Moderation:** listings pass content moderation (counterfeit/inappropriate
  imagery) before going public.
- **Transaction:** in-app payment → shipping/label → tracking → completion.
- **Trust:** buyer/seller ratings; dispute resolution (item-not-as-described).
- Resale **is** two-sided; supply is seeded from engaged closet users.

## Try-on & fit integration (the differentiator)

- Every MarketItem (catalog or resale) is **try-on-able** (`virtual-tryon.md`) and
  carries **fit info** (`fit-sizing.md`). Resale (worn) photos go through garment
  extraction; thin size data yields low-confidence fit, never a fabricated size.

## Monetization surfaces

- Affiliate commission (catalog), resale transaction fee (peer-to-peer),
  subscription (unlimited try-ons/analytics), and later anonymized brand
  fit-demand data. Plurality de-risks revenue.

## Constraints / invariants

- Provider/affiliate keys from `.env`; never hardcoded.
- Stale/broken catalog items are flagged and de-ranked.
- Resale payments/PII handled per security discipline; no secrets in logs.
