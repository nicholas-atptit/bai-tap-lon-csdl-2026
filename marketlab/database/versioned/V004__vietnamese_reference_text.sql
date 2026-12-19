/* MarketLab - V004: Vietnamese wording for the descriptive text of the fixed reference rows seeded by V003.
   Only display text changes. Codes, keys, figures and relationships are untouched. */
SET NOCOUNT ON; SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
BEGIN TRANSACTION;

UPDATE dbo.Exchange SET ExchangeName = N'Sở Giao dịch Chứng khoán Thành phố Hồ Chí Minh' WHERE ExchangeCode = 'HOSE';
UPDATE dbo.Exchange SET ExchangeName = N'Sở Giao dịch Chứng khoán Hà Nội' WHERE ExchangeCode = 'HNX';

UPDATE dbo.DataSource SET SourceName = N'API biểu đồ DNSE (Entrade)',
  UsageNote = N'API công khai, không cần khóa. Giá theo ngày do nhà cung cấp điều chỉnh. Chỉ lưu để học tập trên máy cục bộ; quyền phân phối lại chưa được xác lập.'
WHERE SourceCode = 'DNSE';
UPDATE dbo.DataSource SET SourceName = N'API finfo VNDIRECT',
  UsageNote = N'API công khai, không cần khóa. Thông tin doanh nghiệp, phân ngành ICB và thành phần chỉ số hiện hành. Chỉ dùng cục bộ cho học tập.'
WHERE SourceCode = 'VNDIRECT';
UPDATE dbo.DataSource SET SourceName = N'Công bố thành phần chỉ số của HOSE',
  UsageNote = N'Danh sách thành phần đã công bố, do nhóm thực hiện chép lại.'
WHERE SourceCode = 'HOSE_DISCLOSURE';
UPDATE dbo.DataSource SET SourceName = N'Tệp do người dùng tải lên',
  UsageNote = N'Do người dùng cung cấp, chưa được kiểm chứng với bất kỳ nhà cung cấp nào.'
WHERE SourceCode = 'USER_UPLOAD';

UPDATE dbo.Dataset SET PriceUnit = N'nghìn đồng/cổ phiếu',
  Description = N'Giá mở cửa, cao nhất, thấp nhất, đóng cửa và khối lượng cuối ngày của các mã HOSE, HNX đang theo dõi.'
WHERE DatasetCode = 'DNSE_EOD';
UPDATE dbo.Dataset SET PriceUnit = N'như trong tệp (chưa kiểm chứng)',
  Description = N'Các dòng nhập từ tệp do người dùng chọn. Lưu tách biệt với dữ liệu nhà cung cấp.'
WHERE DatasetCode = 'USER_UPLOADS';

UPDATE dbo.MarketIndex SET IndexName = N'Chỉ số VN30' WHERE IndexCode = 'VN30';
UPDATE dbo.MarketIndex SET IndexName = N'Chỉ số HNX30' WHERE IndexCode = 'HNX30';

UPDATE ops.WorkerHeartbeat SET Note = N'Chưa khởi động.' WHERE Note = N'Not started yet.';

COMMIT;
GO
