# Spec — Accounts & Identity

Owner domain: account lifecycle, authentication, sessions, consent & privacy
state. Authentication is owned by the API layer (Nexus); authorization/roles by
the access-control layer.

## Entities

- **User** — `id`, `email`, `auth_provider`, `created_at`, `status`.
- **Session** — issued on login; expiry; device binding.
- **ConsentState** — per-user record of three opt-ins, each default **false**:
  body-data storage consent, model-training opt-in, marketing opt-in. A coarse
  last-changed timestamp is recorded per record.

## Flows

### Sign-up / login

1. Email or social provider auth. On success, issue a session token (HttpOnly
   where applicable) with a bounded expiry.
2. First login presents the **consent screen** describing body-data use and
   storage, with explicit accept; model-training opt-in is OFF by default.

### Session

- Token validated on every protected request; expired/invalid → re-auth.
- Logout invalidates the session.

### Account deletion

- User can delete their account → cascades deletion of body imagery,
  measurements, closet, listings (or anonymizes completed transactions per legal
  retention), per `body-profile.md` §privacy.

## Roles (forward-looking)

- **Consumer** (default) — full app.
- **Seller** — a consumer with active resale listings (capability, not a separate
  account).
- **Partner/brand** (later) — catalog/white-label; governed by the access-control
  layer.

## Constraints / invariants

- No credential or token is ever logged (security discipline).
- Body-data access requires an active consent record; absence = no storage.
- All secrets/keys from `.env`; never hardcoded.
