-- DEMO 4b - SESSION A (open a first query window in SSMS and run STEP 1; then switch to 04c_session_B.sql; then come back and run STEP 2).
SET NOCOUNT ON;
USE [MarketLabV2_Demo];
GO
-- STEP 1: A loads a price and does NOT commit. A holds a range lock on that key.
BEGIN TRAN;
EXEC dbo.usp_InsertDailyPrice 3,3,'20250107',30,31,29,30.5,800;
SELECT @@SPID AS SessionA_Spid, @@TRANCOUNT AS OpenTransactions;      -- note the SPID, then run session B
GO
--@@PAUSE@@
-- STEP 2: A commits. B (blocked until now) wakes up and sees A's row.
COMMIT;
GO
-- CLEANUP (optional, after the demo): the demo price stays in the sandbox dataset; it is synthetic and harmless.
