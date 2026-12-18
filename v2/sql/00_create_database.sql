-- MarketLab VN30 V2 (Research-Informed RDBMS for Equity Market Data and Forecast Evaluation)
-- Student: Luong Minh Quan - B24DCKD070 - PTIT. Synthetic demonstration data only.
-- Safe to re-run: never DROPs, never resets, refuses to adopt an unrelated or V1 database.
-- Verified engine: SQL Server 2025 (17.0) Developer. Older-engine compatibility is NOT VERIFIED.
USE master;
GO
SET NOCOUNT ON;
IF DB_ID(N'MarketLabV2_Demo') IS NULL
    EXEC(N'CREATE DATABASE [MarketLabV2_Demo]');
GO
USE [MarketLabV2_Demo];
GO
-- Guard 1: a populated database that is not MarketLab 2.0 is never adopted (SET NOEXEC skips every later batch).
IF EXISTS(SELECT 1 FROM sys.tables WHERE is_ms_shipped=0)
   AND NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema' AND CONVERT(nvarchar(50),value)=N'2.0')
BEGIN
    IF EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema' AND CONVERT(nvarchar(50),value)=N'1.0')
        RAISERROR(N'Database la MarketLab 1.0. Khong trien khai de len; chay v2/migrations/V1_to_V2.sql.',16,1);
    ELSE
        RAISERROR(N'Database co san khong thuoc MarketLab 2.0. Dung trien khai, khong dung database nay.',16,1);
    SET NOEXEC ON;
END;
GO
-- Identity marker (set first) and completion marker (set last). A half-deployed database is detectable.
IF NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema')
    EXEC sys.sp_addextendedproperty @name=N'MarketLabSchema',@value=N'2.0';
IF NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabDeployState')
    EXEC sys.sp_addextendedproperty @name=N'MarketLabDeployState',@value=N'IN_PROGRESS';
ELSE
    EXEC sys.sp_updateextendedproperty @name=N'MarketLabDeployState',@value=N'IN_PROGRESS';
GO
