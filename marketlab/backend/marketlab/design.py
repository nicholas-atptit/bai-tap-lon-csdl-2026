"""The design facts about each table that cannot be read from the catalogue: its role, candidate keys and
functional dependencies. Database Explorer, the report and the slides all read this one description, and
tests/test_database.py checks every candidate key listed here against a real unique index."""
from __future__ import annotations

BUSINESS = "Business"
OPERATIONAL = "Operational"
SUPPORT = "Staging and application"

# table: (category, candidate keys, functional dependencies, normalization note)
TABLES: dict[str, tuple[str, list[str], list[str], str]] = {
    "dbo.Exchange": (BUSINESS, ["ExchangeId", "ExchangeCode"],
        ["ExchangeId -> ExchangeCode, ExchangeName, CurrencyCode, DailyPriceLimitPct",
         "ExchangeCode -> ExchangeId, ExchangeName, CurrencyCode, DailyPriceLimitPct"],
        "Tiền tệ và biên độ giá chỉ phụ thuộc vào sàn, nên được lưu một lần ở đây và không lặp lại trên mã hay giá."),
    "dbo.Industry": (BUSINESS, ["IndustryId", "IcbCode"],
        ["IndustryId -> IcbCode, NameEn, NameVi, ParentIndustryId", "IcbCode -> IndustryId, NameEn, NameVi, ParentIndustryId"],
        "Ngành lớn của một phân ngành là tham chiếu tự thân. Lưu tên ngành trên từng mã sẽ tạo phụ thuộc bắc cầu Ticker -> ngành -> lĩnh vực."),
    "dbo.Instrument": (BUSINESS, ["InstrumentId", "(ExchangeId, Ticker)", "Isin (nếu có)"],
        ["InstrumentId -> ExchangeId, Ticker, CompanyNameVi, CompanyNameEn, ShortName, Isin, ListedDate, IndustryId, IsTracked",
         "(ExchangeId, Ticker) -> InstrumentId", "Isin -> InstrumentId"],
        "Chỉ lưu mã phân ngành; tên ngành được lấy bằng cách nối với dbo.Industry."),
    "dbo.DataSource": (BUSINESS, ["SourceId", "SourceCode"],
        ["SourceId -> SourceCode, SourceName, SourceKind, Url, UsageNote", "SourceCode -> SourceId"],
        "Nguồn gốc và điều kiện sử dụng là thông tin về nhà cung cấp, không phải về từng quan sát."),
    "dbo.Dataset": (BUSINESS, ["DatasetId", "DatasetCode"],
        ["DatasetId -> DatasetCode, SourceId, AdjustmentBasis, PriceUnit, Description, CreatedAt", "DatasetCode -> DatasetId"],
        "Đơn vị giá và cơ sở điều chỉnh áp dụng cho cả tập dữ liệu, nên DailyPrice không lặp lại."),
    "dbo.MarketIndex": (BUSINESS, ["IndexId", "IndexCode"],
        ["IndexId -> ExchangeId, IndexCode, IndexName, SourceId", "IndexCode -> IndexId"],
        "Mỗi chỉ số thuộc một sàn và do một nguồn công bố."),
    "dbo.IndexSnapshot": (BUSINESS, ["SnapshotId", "(IndexId, AsOfDate, SourceId)"],
        ["SnapshotId -> IndexId, AsOfDate, SourceId, EvidenceNote, RecordedAt", "(IndexId, AsOfDate, SourceId) -> SnapshotId"],
        "Thông tin của một lần công bố được tách khỏi danh sách thành phần; lặp lại theo từng thành viên sẽ gây dị thường cập nhật."),
    "dbo.IndexSnapshotMember": (BUSINESS, ["(SnapshotId, InstrumentId)"],
        ["(SnapshotId, InstrumentId) là khóa; bảng không có thuộc tính không khóa"],
        "Bảng trung gian giải quyết quan hệ nhiều–nhiều giữa đợt công bố và mã chứng khoán."),
    "dbo.TradingSession": (BUSINESS, ["(ExchangeId, TradeDate)"],
        ["(ExchangeId, TradeDate) -> SourceId"],
        "Lịch giao dịch thuộc về sàn chứ không thuộc tập dữ liệu, nên một ngày không bao giờ bị ghi hai lần."),
    "dbo.IndexPrice": (BUSINESS, ["(IndexId, TradeDate)"],
        ["(IndexId, TradeDate) -> OpenValue, HighValue, LowValue, CloseValue, Volume"],
        "Mọi cột không khóa đều phụ thuộc vào toàn bộ khóa."),
    "dbo.DailyPrice": (BUSINESS, ["(DatasetId, InstrumentId, TradeDate)"],
        ["(DatasetId, InstrumentId, TradeDate) -> OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, BatchId",
         "BatchId -> DatasetId (BatchId xác định một phần của khóa, là thuộc tính khóa)"],
        "Tỷ suất, trung bình động và tên doanh nghiệp không được lưu; chúng được tính bằng hàm và phép nối. "
        "BatchId -> DatasetId vẫn đạt 3NF vì DatasetId là thuộc tính khóa (bảng đạt 3NF nhưng chưa đạt BCNF)."),
    "ops.ImportBatch": (OPERATIONAL, ["BatchId"],
        ["BatchId -> DatasetId, Channel, SourceLabel, ContentSha256, row counts, Status, FailureReason, CreatedAt, CreatedBy"],
        "Số dòng là ảnh chụp có chủ đích về những gì lượt nạp đã làm lúc đó (phục vụ kiểm toán), không phải giá trị suy ra từ dữ liệu hiện tại."),
    "ops.ImportReject": (OPERATIONAL, ["(BatchId, RowNumber)"],
        ["(BatchId, RowNumber) -> ReasonCode, ReasonDetail, RawRecord"],
        "Dòng gốc được giữ nguyên như khi nhận để có thể kiểm tra lại lý do từ chối."),
    "ops.PriceRevision": (OPERATIONAL, ["RevisionId"],
        ["RevisionId -> DatasetId, InstrumentId, TradeDate, old values, new values, Status, DetectedAt, ResolvedAt, ResolvedBy"],
        "Giá trị cũ là ảnh chụp lịch sử và không được thay đổi theo dòng giá về sau."),
    "ops.SyncSchedule": (OPERATIONAL, ["DatasetId"],
        ["DatasetId -> IsEnabled, IntervalMinutes, HistoryStartDate, UpdatedAt"],
        "Thiết lập của mỗi tập dữ liệu; mỗi tập một dòng."),
    "ops.SyncJob": (OPERATIONAL, ["JobId"],
        ["JobId -> DatasetId, Mode, Status, RequestedFrom, RequestedTo, BatchId, StartedAt, FinishedAt, ErrorMessage"],
        "Không lưu tổng; vw_SyncJobSummary cộng dồn từ các dòng chi tiết."),
    "ops.SyncJobItem": (OPERATIONAL, ["(JobId, InstrumentId)"],
        ["(JobId, InstrumentId) -> Status, RowsFetched, RowsInserted, RowsFlagged, RowsRejected, LastBarDate, ErrorMessage"],
        "Kết quả của một mã trong một lượt đồng bộ."),
    "ops.WorkerHeartbeat": (OPERATIONAL, ["WorkerName"],
        ["WorkerName -> Status, LastSeenAt, Note"], "Trạng thái hiện tại của tiến trình chạy nền."),
    "ops.SchemaVersion": (OPERATIONAL, ["ScriptName"],
        ["ScriptName -> Checksum, AppliedAt"], "Bản ghi triển khai."),
    "stg.PriceImport": (SUPPORT, ["(StageKey, RowNumber)"],
        ["(StageKey, RowNumber) -> the uploaded text fields, StagedAt"],
        "Bảng tạm cố ý giữ dữ liệu dạng văn bản để báo cáo giá trị sai thay vì làm hỏng cả lần tải lên."),
    "app.QueryCatalog": (SUPPORT, ["QueryId"],
        ["QueryId -> Title, Objective, Concepts, SqlText, ParamsJson"], "Siêu dữ liệu của ứng dụng, không phải dữ liệu nghiệp vụ."),
    "app.TransactionDemo": (SUPPORT, ["DemoId"],
        ["DemoId -> Note, CreatedAt"], "Chỉ tồn tại để minh họa COMMIT và ROLLBACK mà không đụng tới dữ liệu nghiệp vụ."),
}

# Tables counted toward the coursework requirement of at least six business tables (logging tables excluded).
BUSINESS_TABLES = [name for name, spec in TABLES.items() if spec[0] == BUSINESS]
