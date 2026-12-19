-- DEMO 5a - SESSION A (open a first query window in SSMS and run STEP 1; then switch to 04c_session_B.sql; then come back and run STEP 2).
-- Leaves NO data behind: A rolls back and B (04c) rolls back too. (The import ledger is append-only, so a COMMIT here would leave a permanent OPEN batch in the sandbox.)
SET NOCOUNT ON;
USE [MarketLabV2_Demo];
GO
-- STEP 1: A loads a price and does NOT commit. A now holds locks on the sandbox's open manual batch and on the price key.
BEGIN TRAN;
EXEC dbo.usp_InsertDailyPrice 3,3,'20250107',30,31,29,30.5,800;
SELECT @@SPID AS SessionA_Spid, @@TRANCOUNT AS OpenTransactions;      -- note the SPID, then run session B
GO
--@@PAUSE@@
-- STEP 2: A ends its transaction. B (blocked until now) wakes up and continues.
ROLLBACK;
-- Alternative ending (NOT needed for the demo): COMMIT instead. Then B would fail with error 51012 and A's close 30.5 would stay (no lost update; proved by CONC-02) -
-- but the row and the open batch would remain in the sandbox permanently.
GO
