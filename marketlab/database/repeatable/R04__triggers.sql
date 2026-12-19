/* MarketLab - one trigger. A price must fall on a session of its instrument's exchange. A foreign key cannot
   express this without copying ExchangeId into DailyPrice, which would break third normal form. */
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
CREATE OR ALTER TRIGGER dbo.trg_DailyPrice_TradingSession ON dbo.DailyPrice
AFTER INSERT, UPDATE
AS
BEGIN
  SET NOCOUNT ON;
  IF EXISTS (SELECT 1
             FROM inserted p
             JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId
             WHERE NOT EXISTS (SELECT 1 FROM dbo.TradingSession t WHERE t.ExchangeId = i.ExchangeId AND t.TradeDate = p.TradeDate))
    THROW 51060, 'Chỉ được lưu giá cho phiên giao dịch thuộc sàn của mã chứng khoán.', 1;
END;
GO
