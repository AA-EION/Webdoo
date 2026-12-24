-- a test copy does not share the real links
UPDATE wompi_payment_link
   SET state = 'closed',
       url = NULL,
       wompi_ref = NULL;
