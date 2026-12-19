/* MarketLab - object descriptions stored as MS_Description extended properties, so SSMS, the Database
   Explorer and SQL Lab all read the same text. */
SET NOCOUNT ON;
GO
CREATE OR ALTER PROCEDURE #Describe @Schema sysname, @Type varchar(10), @Name sysname, @Text nvarchar(1000)
AS
BEGIN
  SET NOCOUNT ON;
  IF @Type = 'TRIGGER' RETURN;
  IF EXISTS (SELECT 1 FROM sys.extended_properties WHERE name = N'MS_Description' AND class = 1
             AND major_id = OBJECT_ID(QUOTENAME(@Schema) + N'.' + QUOTENAME(@Name)) AND minor_id = 0)
    EXEC sys.sp_updateextendedproperty N'MS_Description', @Text, N'SCHEMA', @Schema, @Type, @Name;
  ELSE
    EXEC sys.sp_addextendedproperty N'MS_Description', @Text, N'SCHEMA', @Schema, @Type, @Name;
END;
GO
EXEC #Describe 'dbo', 'TABLE', 'Exchange', N'Sàn niêm yết mã chứng khoán, kèm đơn vị tiền tệ và biên độ giá theo ngày.';
EXEC #Describe 'dbo', 'TABLE', 'Industry', N'Phân ngành theo chuẩn ICB. Mỗi phân ngành trỏ tới ngành lớn chứa nó (cấu trúc tự tham chiếu).';
EXEC #Describe 'dbo', 'TABLE', 'Instrument', N'Cổ phiếu niêm yết. Mã chứng khoán là duy nhất trong từng sàn.';
EXEC #Describe 'dbo', 'TABLE', 'DataSource', N'Nguồn của dữ liệu, kèm ghi chú trung thực về phạm vi được phép sử dụng.';
EXEC #Describe 'dbo', 'TABLE', 'Dataset', N'Một tập quan sát có tên, từ một nguồn, với một đơn vị giá và một cơ sở điều chỉnh.';
EXEC #Describe 'dbo', 'TABLE', 'MarketIndex', N'Chỉ số thị trường của một sàn.';
EXEC #Describe 'dbo', 'TABLE', 'IndexSnapshot', N'Danh sách thành phần của chỉ số như được công bố vào một ngày bởi một nguồn. Không sửa lại về sau.';
EXEC #Describe 'dbo', 'TABLE', 'IndexSnapshotMember', N'Bảng trung gian: mã nào thuộc một đợt công bố (quan hệ nhiều–nhiều).';
EXEC #Describe 'dbo', 'TABLE', 'TradingSession', N'Lịch giao dịch: một ngày mà sàn được quan sát là có giao dịch.';
EXEC #Describe 'dbo', 'TABLE', 'IndexPrice', N'Giá mở, cao, thấp, đóng và khối lượng theo ngày của chỉ số thị trường, tính bằng điểm chỉ số.';
EXEC #Describe 'dbo', 'TABLE', 'DailyPrice', N'Bảng sự kiện: một quan sát cuối ngày cho mỗi tập dữ liệu, mã và ngày.';
EXEC #Describe 'ops', 'TABLE', 'ImportBatch', N'Sổ vận hành: một dòng cho mỗi lần nạp, kèm số dòng đã đối chiếu và mã băm nội dung.';
EXEC #Describe 'ops', 'TABLE', 'ImportReject', N'Vận hành: từng dòng đầu vào bị từ chối kèm lý do.';
EXEC #Describe 'ops', 'TABLE', 'PriceRevision', N'Kiểm toán: nhà cung cấp điều chỉnh một giá đã lưu; giá trị cũ và mới chờ xem xét.';
EXEC #Describe 'ops', 'TABLE', 'SyncSchedule', N'Thiết lập đồng bộ tự động của một tập dữ liệu.';
EXEC #Describe 'ops', 'TABLE', 'SyncJob', N'Nhật ký vận hành: một dòng cho mỗi lượt đồng bộ.';
EXEC #Describe 'ops', 'TABLE', 'SyncJobItem', N'Nhật ký vận hành: kết quả của một lượt đồng bộ cho từng mã.';
EXEC #Describe 'ops', 'TABLE', 'WorkerHeartbeat', N'Vận hành: trạng thái sống của tiến trình đồng bộ chạy nền.';
EXEC #Describe 'ops', 'TABLE', 'SchemaVersion', N'Những script theo phiên bản nào đã được áp dụng, kèm mã kiểm tra.';
EXEC #Describe 'stg', 'TABLE', 'PriceImport', N'Bảng tạm: các dòng tải lên chưa định kiểu, đang chờ kiểm tra. Không phải dữ liệu nghiệp vụ.';
EXEC #Describe 'app', 'TABLE', 'QueryCatalog', N'Siêu dữ liệu ứng dụng: câu lệnh SQL của thư viện truy vấn nghiệp vụ.';
EXEC #Describe 'app', 'TABLE', 'TransactionDemo', N'Các dòng riêng chỉ do phần minh họa giao dịch ghi vào.';

EXEC #Describe 'dbo', 'VIEW', 'vw_InstrumentProfile', N'Danh mục mã kèm tên sàn, lĩnh vực và phân ngành đã được tra cứu.';
EXEC #Describe 'dbo', 'VIEW', 'vw_LatestPrice', N'Phiên mới nhất theo tập dữ liệu và mã, kèm mức thay đổi so với phiên trước.';
EXEC #Describe 'dbo', 'VIEW', 'vw_InstrumentCoverage', N'So sánh số quan sát đã lưu với lịch giao dịch của sàn, theo từng mã.';
EXEC #Describe 'dbo', 'VIEW', 'vw_IndexConstituents', N'Thành viên của mọi đợt công bố chỉ số đã ghi.';
EXEC #Describe 'dbo', 'VIEW', 'vw_IndustryPerformance', N'Độ rộng và tỷ suất trung bình của phiên mới nhất theo từng lĩnh vực.';
EXEC #Describe 'dbo', 'VIEW', 'vw_ImportLedger', N'Các lô nhập kèm số dòng mà mỗi lô đang sở hữu.';
EXEC #Describe 'dbo', 'VIEW', 'vw_SyncJobSummary', N'Các lượt đồng bộ kèm tổng hợp trên toàn bộ mã.';
EXEC #Describe 'dbo', 'VIEW', 'vw_DataQuality', N'Các phát hiện về chất lượng dữ liệu tính từ những dòng đã lưu.';
EXEC #Describe 'dbo', 'VIEW', 'vw_DatasetSummary', N'Các tập dữ liệu kèm nguồn, độ phủ và thời điểm nạp gần nhất.';

EXEC #Describe 'dbo', 'FUNCTION', 'fn_ReturnPct', N'Hàm vô hướng: phần trăm thay đổi từ giá đầu đến giá cuối; NULL khi không xác định.';
EXEC #Describe 'dbo', 'FUNCTION', 'fn_PriceHistory', N'Hàm bảng: lịch sử một mã kèm thay đổi theo ngày và trung bình động 20 phiên.';
EXEC #Describe 'dbo', 'FUNCTION', 'fn_PeriodStatistics', N'Hàm bảng: tỷ suất, biên độ, khối lượng, giá trị giao dịch và độ biến động từng mã trong một kỳ.';
EXEC #Describe 'dbo', 'FUNCTION', 'fn_IndexMembers', N'Hàm bảng: thành phần chỉ số theo đợt công bố mới nhất vào hoặc trước một ngày.';
EXEC #Describe 'dbo', 'FUNCTION', 'fn_ClassifyImport', N'Hàm bảng: áp mọi quy tắc nhập lên các dòng chờ và cho biết điều gì sẽ xảy ra với từng dòng.';

EXEC #Describe 'dbo', 'PROCEDURE', 'usp_ImportDailyPrices', N'Nạp các dòng chờ trong một giao dịch, xếp hàng theo tập dữ liệu. ABORT không ghi gì nếu có dòng bị từ chối; SKIP nạp các dòng hợp lệ.';
EXEC #Describe 'dbo', 'PROCEDURE', 'usp_GetInstrumentSummary', N'Hồ sơ, thống kê theo kỳ và thành phần chỉ số của một mã (ba tập kết quả). Chỉ đọc.';
EXEC #Describe 'dbo', 'PROCEDURE', 'usp_CompareInstruments', N'So sánh 2 đến 5 mã trên các phiên chung (bảng tóm tắt và chuỗi giá có chỉ mục). Chỉ đọc.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_StartSyncJob', N'Đóng các lượt bị ngắt rồi mở một lượt đang chạy cho mỗi tập dữ liệu, trong một giao dịch.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_FinishSyncJob', N'Suy ra trạng thái cuối của lượt đồng bộ từ kết quả từng mã.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_ResolvePriceRevision', N'Áp dụng hoặc bỏ qua một lần điều chỉnh của nhà cung cấp; giá và bản ghi kiểm toán thay đổi nguyên tử.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_LoadReferenceData', N'Thêm hoặc cập nhật ngành, mã và đợt công bố chỉ số từ một tài liệu JSON trong một giao dịch.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_SetInstrumentTracking', N'Bật hoặc tắt đồng bộ cho một mã; lịch sử của mã vẫn được giữ.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_LoadMarketSeries', N'Thêm phiên giao dịch và giá chỉ số từ một tài liệu JSON trong một giao dịch.';
EXEC #Describe 'app', 'PROCEDURE', 'usp_RunTransactionDemo', N'Minh họa COMMIT, ROLLBACK và xử lý lỗi trên một bảng riêng.';
GO
EXEC #Describe 'app', 'PROCEDURE', 'usp_IntegrityDemo', N'Thử một thay đổi bị cấm rồi luôn hoàn tác, báo ràng buộc nào đã chặn.';
GO
DROP PROCEDURE #Describe;
GO
