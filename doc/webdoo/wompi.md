# Wompi (Colombia)

`payment_wompi` takes payments on Wompi's page and needs only the public key and the two secrets. Three optional modules
cover the rest of Wompi's API, for any module:

| Module | What it adds |
| --- | --- |
| `payment_wompi_advanced` | Voids and refunds, saved methods and charges, reserve and capture, 3D Secure, taxes and expiry, payments without Wompi's page, search of lost payments. Needs the private key |
| `payment_wompi_link` | Payment links that need no order |
| `wompi_payouts` | Payouts to bank accounts and Bre-B keys, prepared by one person and approved by another. Another contract and other keys |

They are separate so that a site that only charges on Wompi's page changes nothing and gains no weight. They go through
Webdoo's payments (`payment.transaction`, `payment.token`), so a module that already uses them needs nothing special.

**Not tried against Wompi yet.** They follow Wompi's documents and are tested with recorded answers. Without the private
key, the check on return from Wompi's page probably finds nothing, and the payment is confirmed by Wompi's notice.

## For other modules

`tx` is a `payment.transaction` and `provider` a `payment.provider`, in `sudo`. Methods that start with `_` do not check
who is asking: the caller does.

| Need | Use |
| --- | --- |
| Charge a saved method | Create `tx` with your own `reference`, `operation='offline'`, `token_id`, and call `tx._charge_with_token()`. Commit the new transaction **before** charging: the reference is the only protection against charging twice |
| Know how it ended | `tx.state`, and `tx.wompi_error_code`: `declined`, `refused`, `no_answer`, `stopped`, `refund_unavailable`, `never_arrived`, `error` |
| No answer | It stays `pending`. Do not charge again with another reference: it is looked for every 30 minutes and ends as paid, declined, or `never_arrived` after 25 hours |
| Look for a payment | `provider._wompi_find_payment(reference)` gives `result`: `found`, `not_found` or `unknown`. `unknown` never means "there is none". Several: `_wompi_find_payments(references)` |
| Ask about one transaction now | `tx._wompi_check()`, with the same three results. The new state is set by Webdoo's processing cron, a moment later |
| Refund | `tx._refund(amount)`. Before: `tx._can_refund_online(amount)` (any provider) and `tx._wompi_refund_way(amount)`: `void`, `api` or `manual`. Neither calls Wompi |
| Refund made by hand in Wompi's panel | `tx._wompi_record_refund(amount, note=None)`. A refund that never got an answer: `refund._wompi_settle_refund(returned)` |
| React to a payment voided in Wompi's panel | Extend `tx._wompi_on_reversal(refund)`. The refund already exists and is done; `_refund()` is not called |
| Expiry and taxes | `wompi_expiration` and `wompi_taxes` when creating the transaction. More fields of the page: extend `_wompi_checkout_extra()` |
| Save a method | Webdoo's own pages (*My account > Payment methods*, or the check box when paying). The page with both contracts, Wompi's card window, Nequi, DaviPlata's code and Bancolombia is in the module. Card data never reaches the site |
| Reserve and capture | *Capture Amount Manually* on the provider, or `wompi_capture_later` on the transaction; then `tx._capture(amount)` or `tx._void()` |
| Pay without Wompi's page | `tx._wompi_start_payment('PSE', details, provider._wompi_contracts(), customer=..., three_ds=...)` returns the next step: `redirect`, `qr`, `cash`, `three_ds` or `wait`; later, `tx._wompi_get_next_step(refresh=True)`. Banks: `provider._wompi_banks()` |
| Anything else of the API | `provider._wompi_request(method, path, payload)`. It raises `WompiStopped` (not sent), `WompiRefused` (nothing done) or `WompiNoAnswer` (it may have been done), from `errors.py`; all are `ValidationError` |
| Other notices | Extend `provider._wompi_handle_event(name, data)`. The signature was already checked |
| Stop everything | Extend `provider._wompi_check_can_move_money()` and raise `WompiStopped`. Test copies already do |

## Refunds

Wompi took its refund service out of its documents, and merchants report that it does not answer them. So by default:

- a card payment of the last 24 hours can be voided, whole, from the site;
- the rest is returned in Wompi's panel and recorded on the payment (*Refund > Record Only*).

*Refund through Wompi's API* is an option of the provider, off until Wompi confirms it for the account.

## Payment links: `payment_wompi_link`

*Website > Site > Content > Payment links.* A link for one payment or many, with a fixed amount or the one the customer
writes, expiry, taxes, delivery address, legal ID and up to two questions. Its payments are listed on it and only inform:
they create no order and no invoice. From another module: create a `wompi.payment.link`, call `action_create_link()` and
read `url`.

Closing a link uses a call that Wompi's current documents do not describe; if Wompi refuses it, the site says so and the
link stays open.

## Payouts and Bre-B: `wompi_payouts`

*Website > Payouts.* A separate product of Wompi, with its own contract, keys and notices address
(`/wompi/payouts/webhook`). It pays bank accounts and Bre-B keys, now, on a date or repeated.

- Nobody has the permissions at first, administrators included: *Prepare*, and *Prepare and approve*. Whoever prepared a
  payout cannot approve it, unless the administrator turns on *One Person Can Do Both*.
- A payout is saved as being sent before Wompi is asked. Without an answer it is never sent again: it is looked for by its
  reference, and after 25 hours without a trace it ends as rejected, with nothing paid.
- A notice from Wompi changes nothing by itself: it only makes the site ask Wompi.
- Test copies send nothing.

From another module, with a user who has the permission: create a `wompi.payout` with its `line_ids` and call
`action_request()`. To react to the result, extend `write` or follow `state`. `connection._check_breb_key(key, ...)` says
who has a Bre-B key without paying.

To confirm in Wompi's test environment: the names of the fields of a bank file, what the daily limits say, and the answers
for Bre-B.
