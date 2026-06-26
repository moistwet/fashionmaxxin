# Spec — Digital Closet

Owner domain: capturing, tagging, categorizing, and storing the clothes a user
already owns. Low-friction intake is the adoption hook for this domain.

## Entities

- **ClosetItem** — `id`, `user_id`, `image_refs[]`, `category` (top/bottom/dress/
  outerwear/shoes/accessory), `attributes` (colour, brand, fabric, pattern),
  `size_label` (brand+size if known), `tag_confidence`, `wear_count`,
  `acquired_at`, `cost` (optional), `status` (active/archived/listed_for_resale).

## Flows

### Add item(s)

1. Capture via camera or import from photo library (bulk supported).
2. **Auto-tag** runs per item: predict category + attributes (colour, brand,
   fabric) with a confidence; low-confidence fields are pre-filled but flagged for
   one-tap confirmation.
3. Item saved with image(s) + metadata.
4. Optional: receipt/email forwarding auto-logs newly purchased items.

### Browse / manage

- Filter and search by category, colour, brand, fabric.
- Per-item: edit attributes, view cost-per-wear (once wear data accrues), archive,
  or list for resale (`marketplace.md`).

## Auto-tag contract

- Auto-tag is an assist, not an authority: user confirmation is always available;
  low confidence is shown, never silently committed as fact.

## Relationship to other domains

- ClosetItem images feed `virtual-tryon.md` (garment extraction → try-on input).
- ClosetItem metadata (brand+size) feeds `fit-sizing.md` (a known-fitting
  reference) and `marketplace.md` (2-tap resale listing).

## Constraints / invariants

- Large closets remain searchable/filterable with low latency (indexed access).
- Item images are user-owned content; deletion removes them and any derived
  try-on cache entries.
