# Wompi

Payment provider for [Wompi](https://wompi.com) (Colombia): cards, PSE, Nequi
and Bancolombia transfers, in COP, through Wompi's Web Checkout.

- The checkout carries an integrity signature (SHA-256 of reference, amount in
  cents, currency and the integrity secret), so the amount cannot be changed.
- Payments are confirmed by Wompi events (`transaction.updated`) at
  `/payment/wompi/webhook`, checked with the events secret, and on return from
  the checkout by asking Wompi's API for the transaction.
- Test keys (`pub_test_…`) only work in test mode and production keys
  (`pub_prod_…`) only when enabled.

Refunds, saved methods, payment links and payouts are optional modules: see
`doc/webdoo/wompi.md`.
