-- a test copy cannot send money
UPDATE wompi_payout_connection
   SET enabled = false,
       api_key = NULL,
       user_principal_ref = NULL,
       events_secret = NULL;
UPDATE wompi_payout
   SET state = 'cancelled'
 WHERE state IN ('to_approve', 'approved', 'sending');
