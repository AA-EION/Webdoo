-- a test copy has no keys and no saved payment methods to charge
UPDATE payment_provider
   SET wompi_private_key = NULL,
       wompi_refund_api = false;
UPDATE payment_token
   SET active = false,
       provider_ref = 'neutralized'
 WHERE wompi_type IS NOT NULL;
UPDATE payment_transaction
   SET wompi_token = NULL,
       wompi_source_ref = NULL,
       wompi_preauth_ref = NULL,
       wompi_contracts = NULL,
       wompi_next_step = NULL;
