"""The 15-minute Vietnamese talk: one record per slide, in deck order.

The slide notes, the timed script and the two handover documents are all generated from this list, so what is
projected, what is said and what is studied cannot drift apart. Figures come from the verified database
(deliverables/presentation/deck_data.json and evidence/live_verification.json).
"""

QUAN, NAM = "Lương Minh Quân", "Phùng Quốc Khánh Nam"
TITLE = "Thiết kế và triển khai cơ sở dữ liệu quan hệ quản lý dữ liệu thị trường tài chính"

SLIDES: list[dict] = []


def slide(key, who, seconds, section, title, see, know, say, point, terms, qa, nxt):
    SLIDES.append(dict(key=key, presenter=who, seconds=seconds, section=section, title=title, see=see, know=know,
                       say=say, point=point, terms=terms, qa=qa, next=nxt))


# ---------------------------------------------------------------- 1. Mở đầu
slide("title", QUAN, 10, "Mở đầu", "MarketLab",
      "Tên đề tài, tên hai thành viên, giảng viên, môn học.",
      "Tên đề tài nói về quản lý dữ liệu, không nói về dự báo giá. Phần dự báo trong tên đăng ký ban đầu đã bỏ, cần được thầy xác nhận.",
      "Em chào thầy và các bạn. Nhóm em trình bày MarketLab, hệ thống quản lý dữ liệu thị trường tài chính trên SQL Server.",
      "Chỉ vào tên đề tài.",
      [("Cơ sở dữ liệu quan hệ", "Dữ liệu tổ chức thành các bảng có khóa và liên kết với nhau.")],
      [("Đề tài có còn phần dự báo không?", "Dạ không. Phạm vi hiện tại là thiết kế và khai thác cơ sở dữ liệu; hệ thống không dự báo giá.")],
      "Trước hết là bài toán mà hệ thống giải quyết.")

slide("problem", QUAN, 30, "Bài toán thực tế", "Dữ liệu giá rải rác rất dễ sai và khó kiểm tra",
      "Bốn dòng dữ liệu hỏng thật sự mà một bảng tính vẫn chấp nhận; bốn nhóm người dùng mục tiêu.",
      "Bốn dòng hỏng được nhóm cố ý làm hỏng từ dòng giá thật để minh họa: mã không tồn tại, ngày sai định dạng, ngày thứ Bảy, giá cao nhất thấp hơn giá thấp nhất.",
      "Khi giá cổ phiếu nằm trong nhiều tệp rời, một tệp có thể chứa mã không tồn tại, ngày sai định dạng, phiên rơi vào thứ Bảy, hay giá cao nhất thấp hơn giá thấp nhất mà không ai chặn. Người cần dữ liệu sạch là sinh viên và giảng viên môn cơ sở dữ liệu, người tự nghiên cứu cổ phiếu, và nhóm nhỏ phải tự quản lý dữ liệu.",
      "Chỉ vào từng dòng đỏ rồi sang cột người dùng.",
      [("Phiên giao dịch", "Một ngày sàn có mở cửa giao dịch."), ("OHLCV", "Giá mở, cao, thấp, đóng và khối lượng của một phiên.")],
      [("Hệ thống giải quyết vấn đề gì?", "Giữ dữ liệu giá cuối ngày tại một nơi, có nguồn gốc rõ ràng, tự từ chối dữ liệu sai và truy vấn được bằng SQL."),
       ("Ai sẽ dùng?", "Trước mắt là người học và giảng viên cơ sở dữ liệu, người tự nghiên cứu, nhóm nhỏ cần một kho dữ liệu sạch. Đây là đối tượng nhóm hướng tới, chưa có khảo sát người dùng thật.")],
      "MarketLab mang lại giá trị gì cho họ.")

slide("value", QUAN, 45, "Giá trị sản phẩm", "Một kho dữ liệu của chính mình, kiểm soát được và truy vấn được",
      "Ba giá trị chính; bảng so sánh tệp bảng tính, trang xem giá và MarketLab.",
      "MarketLab không cạnh tranh với các trang xem giá ở giá thời gian thực, tin tức hay phân tích. Khác biệt là người dùng sở hữu dữ liệu, biết nguồn từng dòng và chạy SQL trên đó. Không được nói MarketLab tốt hơn các nền tảng lớn.",
      "Giá trị của MarketLab có ba điểm: dữ liệu nằm trong kho của chính người dùng; mỗi dòng biết đến từ lần nạp nào; và truy vấn được bằng SQL. Nhóm không thay thế các trang xem giá, vốn mạnh về giá trong phiên, tin tức và công cụ phân tích. MarketLab dành cho việc khác: quản trị và kiểm soát dữ liệu cuối ngày, nhập tệp riêng, và kiểm tra được từng quy tắc.",
      "Chỉ vào ba ô giá trị, sau đó đi dọc cột MarketLab trong bảng.",
      [("Nguồn gốc dữ liệu", "Biết dòng dữ liệu lấy từ đâu, nạp lúc nào."), ("Lô nạp", "Một lần đưa dữ liệu vào, được ghi sổ trong ops.ImportBatch.")],
      [("Vì sao dùng MarketLab thay vì trang xem giá có sẵn?", "Nếu chỉ xem giá thì nên dùng trang có sẵn. MarketLab dùng khi cần tự lưu trữ, tự kiểm soát chất lượng, ghép với tệp của mình và viết truy vấn SQL."),
       ("Vậy sản phẩm có hơn các nền tảng lớn không?", "Dạ nhóm không khẳng định điều đó. Phạm vi của MarketLab hẹp hơn nhiều và phục vụ mục đích khác.")],
      "Câu hỏi tiếp theo: sao không dùng Excel.")

slide("sqlserver", QUAN, 30, "Vì sao dùng SQL Server", "Quy tắc nằm trong hệ quản trị, không nằm ở sự cẩn thận của người nhập",
      "Bảng: nhu cầu, tệp bảng tính, SQL Server trong MarketLab.",
      "Excel vẫn tốt cho phân tích nhanh và MarketLab cho xuất XLSX. Điểm khác là SQL Server bắt buộc quy tắc với mọi đường ghi dữ liệu.",
      "Excel rất tiện để xem nhanh, và MarketLab vẫn xuất ra Excel. Nhưng ở đây cần nhiều bảng liên kết, quy tắc bắt buộc, nạp dữ liệu trọn gói hoặc không gì cả, nhiều người dùng cùng lúc và phân quyền. SQL Server làm những việc đó ngay trong hệ quản trị, nên đi đường nào dữ liệu sai cũng không vào được.",
      "Chỉ lần lượt từng dòng của bảng.",
      [("Ràng buộc", "Quy tắc mà SQL Server tự kiểm tra khi ghi dữ liệu."), ("Transaction", "Một nhóm thao tác hoặc thành công hết hoặc hủy hết."), ("Phân quyền", "Quy định ai được đọc, ai được ghi.")],
      [("Excel cũng kiểm tra được dữ liệu mà?", "Excel có kiểm tra ô, nhưng nằm trong từng tệp và dễ bị bỏ qua. SQL Server áp ràng buộc, khóa ngoại và transaction cho mọi chương trình ghi vào cơ sở dữ liệu.")],
      "Hệ thống vận hành từ đầu đến cuối như sau.")

slide("operation", QUAN, 50, "Vận hành đầu cuối", "Từ nguồn dữ liệu đến màn hình qua một đường đi duy nhất",
      "Sơ đồ: nguồn → nạp → bảng tạm và kiểm tra → bảng chính → view, hàm, thủ tục → API → web; năm phân hệ.",
      "Trình duyệt không nối thẳng SQL Server. FastAPI nhận yêu cầu, gọi SQL bằng tham số dưới vai trò đọc hoặc vận hành. Dữ liệu đồng bộ và dữ liệu tải lên đi cùng một đường kiểm tra.",
      "Dữ liệu vào từ hai đường: đồng bộ từ DNSE và VNDIRECT, hoặc người dùng tải tệp CSV, Excel. Cả hai vào bảng tạm, được hàm phân loại kiểm tra, rồi thủ tục nạp ghi vào bảng chính trong một transaction. Ứng dụng đọc qua view, hàm và thủ tục. Giao diện React chỉ gọi API FastAPI; API mới gọi SQL Server bằng tham số, với hai vai trò đọc và vận hành. Người dùng thấy năm phân hệ: Tổng quan, Dữ liệu thị trường, Quản lý dữ liệu, Khám phá cơ sở dữ liệu và Thực hành SQL.",
      "Đi theo mũi tên từ trái sang phải, rồi chỉ năm phân hệ.",
      [("API", "Cổng để giao diện web yêu cầu dữ liệu."), ("Bảng tạm (staging)", "Nơi chứa dữ liệu thô trước khi kiểm tra."), ("FastAPI / React", "Công nghệ làm phần máy chủ và phần giao diện.")],
      [("Hệ thống chạy như thế nào?", "Một lệnh PowerShell khởi động: kiểm tra SQL Server, áp script, chạy web ở 127.0.0.1:8010 và tiến trình đồng bộ."),
       ("Trình duyệt có gửi câu SQL không?", "Không. Trình duyệt chỉ gửi mã định danh và giá trị tham số; câu SQL nằm sẵn ở máy chủ.")],
      "Đầu vào quan trọng nhất là dữ liệu thật.")

slide("data", QUAN, 35, "Dữ liệu thật", "Dữ liệu cuối ngày từ DNSE, đã đối soát từng dòng",
      "Số mã, số quan sát, số giá trị chỉ số, khoảng thời gian; vài dòng FPT lấy thẳng từ bảng; nguồn từng loại dữ liệu.",
      "Giá là giá đã được nhà cung cấp điều chỉnh, đơn vị nghìn đồng. Đối soát ngày 20/12/2026: tải lại từ DNSE, không thiếu, không thừa, không lệch. 183 phiên thiếu được ghi nhận, không nội suy.",
      "Đây là dữ liệu thật, không có dữ liệu giả lập. Sáu mươi ba mã, hơn sáu mươi nghìn quan sát và gần bốn nghìn giá trị chỉ số, từ đầu 2023 đến ngày 18 tháng 12 năm 2026. Giá lấy từ DNSE, thông tin doanh nghiệp và ngành từ VNDIRECT. Nhóm đã tải lại toàn bộ để đối chiếu: không lệch giá, không lệch khối lượng.",
      "Chỉ bốn ô số liệu, rồi ba dòng FPT.",
      [("Giá điều chỉnh", "Giá đã tính lại theo các sự kiện như chia cổ tức, do nhà cung cấp thực hiện."), ("Đối soát", "So sánh dữ liệu đã lưu với nguồn.")],
      [("Dữ liệu lấy ở đâu, có thật không?", "Có thật: giá và chỉ số từ API công khai của DNSE, danh mục và ngành từ VNDIRECT, danh sách VN30 tháng 1/2026 chép từ công bố của HOSE."),
       ("Có được phép phân phối lại không?", "Chưa xác lập được quyền phân phối lại, nên nhóm chỉ dùng cục bộ cho học tập.")],
      "Bây giờ là phần trọng tâm: thiết kế cơ sở dữ liệu.")

# ---------------------------------------------------------------- 2. Thiết kế
slide("erd_concept", QUAN, 25, "Thiết kế cơ sở dữ liệu", "Mô hình khái niệm xoay quanh giá theo ngày",
      "ERD mức khái niệm với quan hệ một–nhiều và nhiều–nhiều.",
      "Giá theo ngày thuộc một mã, một tập dữ liệu và một lô nạp. Quan hệ nhiều–nhiều giữa mã và đợt công bố chỉ số được tách bằng bảng liên kết.",
      "Trung tâm là giá theo ngày: mỗi dòng thuộc một mã, một tập dữ liệu và được ghi bởi một lô nạp. Mã niêm yết ở một sàn và thuộc một ngành. Chỉ số có các đợt công bố thành phần, đó là quan hệ nhiều–nhiều với mã.",
      "Chỉ ô Giá theo ngày, rồi đi ra ba nhánh.",
      [("Thực thể", "Một loại đối tượng cần lưu, ví dụ mã chứng khoán."), ("Quan hệ 1–N", "Một sàn có nhiều mã, mỗi mã thuộc một sàn."), ("Quan hệ M–N", "Một mã thuộc nhiều đợt công bố, một đợt có nhiều mã.")],
      [("Chỉ ra một quan hệ nhiều–nhiều.", "IndexSnapshot và Instrument, được giải bằng bảng IndexSnapshotMember.")],
      "Đây là thiết kế vật lý của cụm giá.")

slide("erd_market", QUAN, 30, "Thiết kế cơ sở dữ liệu", "Thiết kế vật lý: khóa chính ghép chống trùng ngay từ cấu trúc",
      "ERD vật lý cụm giá với tên cột, kiểu dữ liệu, PK và FK.",
      "Khóa chính của DailyPrice là (DatasetId, InstrumentId, TradeDate). Khóa ngoại ghép (DatasetId, BatchId) bảo đảm lô nạp thuộc đúng tập dữ liệu. Giá dùng decimal(18,4), khối lượng bigint.",
      "Khóa chính của bảng giá gồm tập dữ liệu, mã và ngày, nên mỗi ngày chỉ có đúng một quan sát cho mỗi mã trong một tập. Khóa ngoại ghép tới lô nạp bảo đảm dòng giá và lô nạp cùng tập dữ liệu. Giá dùng kiểu decimal để không sai số làm tròn.",
      "Chỉ ba cột PK của DailyPrice, rồi đường nối tới ImportBatch.",
      [("PK", "Khóa chính: xác định duy nhất một dòng."), ("FK", "Khóa ngoại: trỏ sang khóa của bảng khác."), ("decimal(18,4)", "Số thập phân chính xác, 4 chữ số sau dấu phẩy.")],
      [("Vì sao khóa chính ghép ba cột?", "Vì một giá chỉ xác định khi biết tập dữ liệu nào, mã nào, ngày nào.")],
      "Cụm danh mục, lịch và chỉ số.")

slide("erd_reference", QUAN, 20, "Thiết kế cơ sở dữ liệu", "Danh mục, lịch giao dịch và chỉ số được tách riêng",
      "ERD vật lý cụm sàn, ngành, lịch, chỉ số và đợt công bố.",
      "Ngành tự tham chiếu (phân ngành trỏ tới lĩnh vực). Lịch giao dịch thuộc sàn, không thuộc tập dữ liệu.",
      "Ngành tự tham chiếu để một phân ngành trỏ tới lĩnh vực cha. Lịch giao dịch là bảng riêng của từng sàn. Thành phần chỉ số lưu theo từng đợt công bố, không sửa đè.",
      "Chỉ mũi tên tự tham chiếu của Industry, rồi IndexSnapshotMember.",
      [("Tự tham chiếu", "Khóa ngoại trỏ về chính bảng đó."), ("Đợt công bố (snapshot)", "Danh sách thành phần tại một ngày.")],
      [("Vì sao không lưu VN30 thành một cột trong Instrument?", "Vì thành phần thay đổi theo thời gian; một cột chỉ giữ được trạng thái hiện tại.")],
      "Tổng hợp mười một bảng nghiệp vụ.")

slide("tables", QUAN, 15, "Thiết kế cơ sở dữ liệu", "Mười một bảng nghiệp vụ, mỗi bảng một loại sự việc",
      "Danh sách 11 bảng, khóa và mục đích, số dòng thật.",
      "22 bảng tất cả: 11 nghiệp vụ, còn lại phục vụ vận hành, bảng tạm và ứng dụng; chỉ 11 bảng nghiệp vụ được tính cho yêu cầu tối thiểu 6 bảng.",
      "Cơ sở dữ liệu có hai mươi hai bảng, trong đó mười một bảng nghiệp vụ. Bảng ghi nhật ký, bảng tạm và bảng ứng dụng không tính vào yêu cầu tối thiểu sáu bảng.",
      "Lướt dọc cột tên bảng.",
      [("Bảng nghiệp vụ", "Bảng lưu đối tượng và sự việc của bài toán, không phải nhật ký kỹ thuật.")],
      [("Đề yêu cầu ít nhất 6 bảng, nhóm có bao nhiêu?", "Mười một bảng nghiệp vụ, chưa tính các bảng vận hành.")],
      "Vì sao tách như vậy: chuẩn hóa.")

slide("normal_forms", QUAN, 45, "Chuẩn hóa", "Từ một bảng phẳng đến dạng chuẩn 3",
      "Bảng phẳng gây dị thường; ba bước 1NF, 2NF, 3NF với ví dụ FPT.",
      "1NF: mỗi ô một giá trị. 2NF: thuộc tính không khóa phụ thuộc toàn bộ khóa. 3NF: không có phụ thuộc bắc cầu. DailyPrice đạt 3NF nhưng không đạt BCNF vì BatchId quyết định DatasetId.",
      "Nếu để một bảng phẳng, tên công ty FPT lặp lại gần một nghìn lần, sửa thiếu một dòng là mâu thuẫn; chưa có phiên thì không thêm được doanh nghiệp; xóa hết giá thì mất luôn doanh nghiệp. Một NF tách danh sách thành từng dòng. Hai NF đưa thông tin chỉ phụ thuộc mã sang bảng Instrument. Ba NF bỏ phụ thuộc bắc cầu: mã quyết định ngành, ngành quyết định lĩnh vực, nên tên ngành chỉ nằm ở bảng Industry.",
      "Chỉ bảng phẳng trước, rồi ba ô 1NF, 2NF, 3NF.",
      [("Phụ thuộc hàm", "Biết A thì xác định được B, viết A → B."), ("Dị thường", "Lỗi khi thêm, sửa, xóa do dữ liệu lặp."), ("Phụ thuộc bắc cầu", "A → B → C, nên C không nên nằm cùng bảng với A.")],
      [("Vì sao gọi là 3NF?", "Mọi bảng đạt 1NF, 2NF và không có thuộc tính không khóa nào xác định thuộc tính không khóa khác."),
       ("Có đạt BCNF không?", "DailyPrice không đạt BCNF vì BatchId → DatasetId, mà BatchId không phải siêu khóa. Vẫn đạt 3NF vì DatasetId là thuộc tính khóa.")],
      "Thiết kế được hiện thực bằng SQL.")

# ---------------------------------------------------------------- 3. Cài đặt SQL
slide("create", QUAN, 30, "Cài đặt SQL Server", "CREATE TABLE giữ quy tắc ngay trong cấu trúc",
      "Câu CREATE TABLE dbo.DailyPrice thật trong repo, chú thích PK, FK, NOT NULL, CHECK.",
      "UNIQUE nằm ở Instrument (ExchangeId, Ticker); DEFAULT ở IsTracked, CurrencyCode. CHECK_OHLC: giá cao nhất không nhỏ hơn giá mở, đóng, thấp.",
      "Đây là mã thật tạo bảng giá. Mọi cột đều NOT NULL. Khóa chính ba cột, ba khóa ngoại, và các CHECK: giá phải dương, giá cao nhất không thấp hơn giá mở, đóng và thấp, khối lượng không âm. UNIQUE và DEFAULT dùng ở các bảng khác, ví dụ mã là duy nhất trong một sàn.",
      "Chỉ dòng CONSTRAINT PK, FK_DailyPrice_Batch, CK_DailyPrice_OHLC.",
      [("NOT NULL", "Cột bắt buộc có giá trị."), ("CHECK", "Điều kiện mỗi dòng phải thỏa."), ("UNIQUE", "Không cho hai dòng trùng giá trị."), ("DEFAULT", "Giá trị tự điền khi không cung cấp.")],
      [("PK khác UNIQUE thế nào?", "Mỗi bảng chỉ có một PK và PK không chứa NULL; có thể có nhiều UNIQUE để giữ các khóa tự nhiên.")],
      "Trên dữ liệu đó, nhóm viết thư viện truy vấn.")

slide("query_lib", QUAN, 15, "Truy vấn", "Mười sáu truy vấn nghiệp vụ, mỗi truy vấn một câu hỏi",
      "Bảng W01–W16: câu hỏi, cấu trúc SQL, số dòng kết quả thật.",
      "Ứng dụng chạy đúng câu lệnh lưu trong app.QueryCatalog. Đủ SELECT, các loại JOIN, GROUP BY, HAVING, truy vấn lồng, UNION, INTERSECT, EXCEPT.",
      "Thư viện có mười sáu truy vấn, phủ các loại JOIN, GROUP BY, HAVING, truy vấn lồng và phép toán tập hợp. Ứng dụng chạy đúng câu lệnh được lưu, nên cái thầy thấy là cái đang chạy.",
      "Chỉ cột cấu trúc SQL.",
      [("Truy vấn lồng", "Câu SELECT nằm trong câu SELECT khác."), ("EXCEPT", "Lấy dòng có ở tập thứ nhất mà không có ở tập thứ hai.")],
      [("Đề yêu cầu bao nhiêu truy vấn?", "Ít nhất 10; nhóm có 16.")],
      "Hai ví dụ tiêu biểu, đầu tiên là JOIN.")

slide("join", QUAN, 30, "Truy vấn tiêu biểu", "FULL OUTER JOIN: rổ VN30 thay đổi thế nào giữa hai đợt",
      "Yêu cầu, mã SQL W04 và ảnh kết quả trên web.",
      "FULL OUTER JOIN giữ cả mã chỉ có ở đợt trước và chỉ có ở đợt sau. 33 dòng: 27 giữ nguyên, 3 mới vào, 3 bị loại.",
      "Câu hỏi: rổ VN30 đã thay đổi gì giữa hai đợt công bố? FULL OUTER JOIN giữ lại cả mã chỉ có ở một phía, rồi CASE gắn nhãn mới vào, bị loại hay giữ nguyên. Kết quả ba mã mới, ba mã bị loại, hai mươi bảy mã giữ nguyên, chạy được ngay trên web.",
      "Chỉ dòng FULL OUTER JOIN, rồi bảng kết quả và nút Chạy.",
      [("FULL OUTER JOIN", "Giữ mọi dòng của cả hai phía, phía thiếu nhận NULL."), ("CTE (WITH)", "Đặt tên cho một kết quả trung gian.")],
      [("Nếu dùng INNER JOIN thì sao?", "Chỉ còn các mã có ở cả hai đợt, mất mã mới vào và bị loại.")],
      "Ví dụ thứ hai là gom nhóm.")

slide("having", QUAN, 30, "Truy vấn tiêu biểu", "GROUP BY và HAVING: mã nào đủ lịch sử và thanh khoản",
      "Mã SQL W05 và ảnh kết quả; truy vấn lồng của W14.",
      "WHERE lọc dòng trước khi gom; HAVING lọc nhóm sau khi gom. W05: ít nhất 500 phiên và khối lượng trung bình ít nhất 5 triệu, ra 20 mã.",
      "Muốn tìm mã đủ lịch sử và thanh khoản, ta gom các phiên theo mã rồi dùng HAVING giữ lại nhóm có ít nhất năm trăm phiên và khối lượng trung bình từ năm triệu. WHERE lọc dòng, HAVING lọc nhóm. Kết quả hai mươi mã. Truy vấn W14 dùng truy vấn lồng để so với mức trung bình thị trường.",
      "Chỉ GROUP BY, HAVING rồi kết quả.",
      [("GROUP BY", "Gom các dòng cùng giá trị thành một nhóm."), ("HAVING", "Điều kiện áp dụng cho nhóm."), ("AVG / COUNT", "Trung bình / đếm trong nhóm.")],
      [("Khác nhau giữa WHERE và HAVING?", "WHERE lọc từng dòng trước khi gom; HAVING lọc từng nhóm sau khi tính hàm tổng hợp.")],
      "Logic dùng lại nhiều được đóng gói.")

slide("objects", QUAN, 30, "View, thủ tục, hàm", "Đóng gói logic: 9 view, 11 thủ tục, 5 hàm",
      "Danh sách theo vai trò và nơi ứng dụng dùng.",
      "View: câu SELECT đặt tên. Thủ tục: chạy nhiều bước, có thể ghi dữ liệu. Hàm: trả giá trị hoặc bảng, dùng trong SELECT.",
      "View là câu truy vấn được đặt tên, ví dụ giá mới nhất. Thủ tục làm được nhiều bước và ghi dữ liệu, ví dụ thủ tục nạp. Hàm trả về giá trị hay bảng để dùng trong SELECT, ví dụ tỷ suất và lịch sử giá. Màn hình web gọi đúng các đối tượng này.",
      "Chỉ ba cột View, Thủ tục, Hàm.",
      [("View", "Bảng ảo định nghĩa bằng SELECT."), ("Thủ tục lưu trữ", "Chương trình SQL lưu sẵn, gọi bằng EXEC."), ("Hàm người dùng", "Đoạn SQL trả về giá trị hoặc bảng.")],
      [("View, thủ tục và hàm khác nhau ở đâu?", "View chỉ đọc và dùng như bảng; hàm nhận tham số, dùng trong câu SELECT; thủ tục chạy bằng EXEC, được ghi dữ liệu và quản lý transaction.")],
      "Quan trọng nhất là giao dịch khi nạp dữ liệu.")

slide("txn", QUAN, 45, "Giao dịch", "COMMIT hoặc ROLLBACK: nạp trọn vẹn hoặc không nạp gì",
      "Trích usp_ImportDailyPrices; ảnh web: ROLLBACK hai dòng và CHECK bị chặn.",
      "Thủ tục khóa theo tập dữ liệu (sp_getapplock), BEGIN TRANSACTION, phân loại, ghi lô, ghi giá, COMMIT; lỗi thì CATCH ROLLBACK rồi THROW.",
      "Thủ tục nạp giữ một khóa ứng dụng cho tập dữ liệu, mở transaction, phân loại dòng, ghi sổ lô, ghi giá rồi COMMIT. Gặp lỗi, khối CATCH ROLLBACK toàn bộ. Trên web, thử chèn hai dòng rồi ROLLBACK: trước không dòng, trong transaction hai dòng, sau lại không dòng. Thử đặt giá cao nhất thấp hơn giá thấp nhất, SQL Server trả lỗi năm trăm bốn mươi bảy và dữ liệu không đổi.",
      "Chỉ BEGIN, COMMIT, ROLLBACK trong mã, rồi bảng RowsBefore, RowsInside, RowsAfter.",
      [("COMMIT", "Xác nhận, thay đổi thành vĩnh viễn."), ("ROLLBACK", "Hủy mọi thay đổi trong transaction."), ("sp_getapplock", "Khóa để hai lần nạp cùng tập không chạy chồng nhau.")],
      [("Vì sao cần transaction?", "Để không bao giờ có lô nạp dở dang: nhật ký và giá phải cùng thành công hoặc cùng hủy."),
       ("Hai người nạp cùng lúc thì sao?", "Khóa ứng dụng xếp hàng hai lần nạp, khóa chính chặn dòng trùng; đã có kiểm thử cho trường hợp này.")],
      "Cuối phần của em là hiệu năng và phân quyền.")

slide("index_security", QUAN, 25, "Chỉ mục và phân quyền", "Đúng chỉ mục thì đọc ít hơn hàng trăm lần",
      "Số trang đọc trước và sau chỉ mục; hai vai trò ml_reader, ml_operator.",
      "Đo trên cùng câu lệnh: 631 trang còn 2 trang (một phiên) và còn 9 trang (một mã). Số trang đọc ổn định, thời gian phụ thuộc máy.",
      "Cùng một câu lệnh, lấy toàn bộ mã trong một phiên chỉ đọc hai trang thay vì sáu trăm ba mươi mốt nhờ chỉ mục theo ngày. Ứng dụng chạy dưới hai người dùng quyền tối thiểu: một chỉ đọc, một được gọi thủ tục ghi; không ai được xóa bảng. Sau đây bạn Nam trình bày sản phẩm.",
      "Chỉ hai con số 631 → 2 và 631 → 9, rồi bảng quyền.",
      [("Chỉ mục", "Cấu trúc giúp tìm dòng mà không quét cả bảng."), ("Logical reads", "Số trang 8 KB SQL Server phải đọc.")],
      [("Vì sao không tạo chỉ mục cho mọi cột?", "Mỗi chỉ mục tốn dung lượng và làm ghi chậm hơn, nên chỉ tạo cho đường truy cập thật sự dùng."),
       ("Ứng dụng có chạy bằng sysadmin không?", "Không. Mỗi yêu cầu chuyển sang người dùng ml_reader hoặc ml_operator không có đăng nhập.")],
      "Nam tiếp tục với giao diện.")

# ---------------------------------------------------------------- 4. Sản phẩm
slide("app_overview", NAM, 30, "Sản phẩm", "Tổng quan: biết ngay dữ liệu đến đâu và thị trường ra sao",
      "Ảnh trang Tổng quan có đánh số: chỉ tiêu, biểu đồ chỉ số, trạng thái kết nối.",
      "Mọi số tính từ cơ sở dữ liệu mỗi lần tải. Dữ liệu cuối ngày, không phải thời gian thực.",
      "Cảm ơn Quân. Trang tổng quan cho biết ngay có bao nhiêu mã, dữ liệu đến phiên nào, độ phủ lịch giao dịch chín mươi chín phẩy bảy phần trăm, và diễn biến chỉ số. Mọi con số được tính từ cơ sở dữ liệu khi mở trang.",
      "Chỉ số 1 (chỉ tiêu), số 2 (biểu đồ), số 3 (ngày dữ liệu).",
      [("Độ phủ", "Tỷ lệ phiên có dữ liệu trên phiên phải có."), ("VN-Index", "Chỉ số của sàn HOSE.")],
      [("Dữ liệu có phải thời gian thực không?", "Không, là dữ liệu cuối ngày; phiên hiện tại chỉ được lưu sau 15:15.")],
      "Đi vào dữ liệu từng mã.")

slide("app_history", NAM, 40, "Sản phẩm", "Dữ liệu thị trường: tìm mã, xem lịch sử giá và biểu đồ",
      "Ảnh danh mục chứng khoán và ảnh biểu đồ nến, bảng OHLCV của FPT.",
      "Danh mục đọc vw_InstrumentProfile và vw_LatestPrice; biểu đồ và bảng đọc fn_PriceHistory; thống kê từ usp_GetInstrumentSummary.",
      "Ở Danh mục chứng khoán, người dùng tìm theo mã hoặc tên, lọc theo sàn, ngành, chỉ số và xuất đúng tập đang lọc. Bấm vào FPT sẽ có hồ sơ doanh nghiệp, biểu đồ nến kèm khối lượng và bảng giá từng phiên. Bảng này đến từ hàm lịch sử giá trong SQL Server, không phải tính trên trình duyệt.",
      "Chỉ ô tìm kiếm, nút xuất, rồi biểu đồ và bảng giá.",
      [("Biểu đồ nến", "Mỗi cột thể hiện giá mở, đóng, cao, thấp của một phiên."), ("Trung bình 20 phiên", "Trung bình giá đóng cửa của 20 phiên gần nhất.")],
      [("Muốn thêm mã mới thì sao?", "Nhập mã ở mục Thêm mã; thông tin lấy từ VNDIRECT, lịch sử giá được tải ở lần đồng bộ sau.")],
      "Ngoài từng mã còn so sánh được.")

slide("app_compare", NAM, 25, "Sản phẩm", "So sánh cổ phiếu và lịch giao dịch",
      "Ảnh so sánh FPT, VCB, HPG quy về 100 và ảnh lịch tháng 12/2026.",
      "So sánh chỉ dùng phiên chung, quy về 100 ở phiên đầu. Lịch lấy từ bảng TradingSession.",
      "Màn hình so sánh quy ba mã về mốc một trăm tại phiên chung đầu tiên, nên so được tăng giảm dù giá khác nhau xa. Lịch giao dịch cho thấy ngày nào sàn có phiên, lấy từ bảng lịch, cuối tuần không có phiên.",
      "Chỉ ba đường giá, rồi các ô ngày có phiên.",
      [("Quy về 100", "Chia mọi giá cho giá phiên đầu rồi nhân 100.")],
      [("Vì sao không so trực tiếp giá?", "Giá tuyệt đối của các mã khác nhau nhiều; quy về 100 mới so được tỷ lệ thay đổi.")],
      "Người học có thể xem chính cơ sở dữ liệu.")

slide("app_explorer", NAM, 25, "Sản phẩm", "Khám phá cơ sở dữ liệu ngay trên web",
      "Ảnh bảng DailyPrice: cột, PK, FK, khóa dự tuyển, ràng buộc, nội dung bảng.",
      "Đọc từ catalog sys.tables, sys.columns, sys.foreign_keys; khóa dự tuyển và phụ thuộc hàm do nhóm mô tả và được kiểm thử đối chiếu với chỉ mục duy nhất.",
      "Phân hệ Khám phá cơ sở dữ liệu cho xem từng bảng: cột, kiểu dữ liệu, khóa, ràng buộc, chỉ mục, giải thích ba NF và chính các bản ghi. Có cả sơ đồ ERD. Thông tin đọc trực tiếp từ danh mục của SQL Server.",
      "Chỉ nhãn PK, FK, khung khóa và chuẩn hóa, rồi bảng ràng buộc.",
      [("Catalog", "Các view hệ thống mô tả cấu trúc cơ sở dữ liệu.")],
      [("Người dùng có sửa được dữ liệu ở đây không?", "Không. Phân hệ này chỉ đọc.")],
      "Tiếp theo là đưa dữ liệu của người dùng vào.")

slide("app_import", NAM, 50, "Sản phẩm", "Nhập tệp: xem trước, từ chối, rồi mới ghi",
      "Ba ảnh trước–sau: xem trước 13 dòng, chế độ Hủy (không ghi), chế độ Bỏ qua (ghi 9 dòng).",
      "Tệp demo: 9 dòng giá thật và 4 dòng cố ý làm hỏng. Ảnh chụp trên bản sao tạm của cơ sở dữ liệu nên không ghi vào dữ liệu chính.",
      "Đây là thao tác trước và sau. Tệp có mười ba dòng: chín dòng thật, bốn dòng cố ý làm hỏng. Xem trước báo chín dòng mới, bốn dòng bị từ chối kèm lý do, và chưa ghi gì. Nếu chọn Hủy, lô được ghi nhận thất bại, không dòng nào vào bảng giá. Nếu chọn Bỏ qua, đúng chín dòng được nạp trong một transaction, còn bốn dòng hỏng được lưu lý do để tra lại. Cùng một tệp không nạp được lần hai.",
      "Chỉ số 1 (xem trước), số 2 (bị hủy), số 3 (đã nạp 9 dòng).",
      [("Xem trước", "Kết quả dự kiến, chưa ghi vào cơ sở dữ liệu."), ("SHA-256", "Mã băm nhận diện đúng một tệp.")],
      [("Nhập lỗi thì sao?", "Chế độ Hủy không ghi dòng nào; chế độ Bỏ qua chỉ ghi dòng hợp lệ; lỗi giữa chừng thì ROLLBACK toàn bộ."),
       ("Chống trùng thế nào?", "Khóa chính của giá, hàm phân loại đánh dấu dòng trùng, và chỉ mục duy nhất từ chối cùng một tệp.")],
      "Dữ liệu từ nhà cung cấp thì đồng bộ.")

slide("app_sync", NAM, 40, "Sản phẩm", "Đồng bộ, lịch sử và xuất dữ liệu",
      "Ảnh trước đồng bộ (đến 17/12), sau đồng bộ (đến 18/12, thêm 62 dòng), ảnh xuất dữ liệu.",
      "Minh họa trên bản sao tạm: xóa phiên 18/12 rồi bấm Đồng bộ ngay, DNSE trả lại đúng dữ liệu thật. Có đồng bộ tay và tự động theo chu kỳ.",
      "Để thấy rõ, trên một bản sao tạm nhóm bỏ phiên ngày mười tám rồi bấm Đồng bộ ngay: hệ thống tải lại từ DNSE, thêm sáu mươi hai dòng, ngày dữ liệu trở về mười tám tháng mười hai. Chạy lại lần nữa không tạo dòng trùng. Giá bị nhà cung cấp điều chỉnh thì chờ duyệt, không ghi đè. Dữ liệu xuất được ra CSV, Excel hoặc JSON.",
      "Chỉ ngày 17/12 ở ảnh trái, 18/12 và Thành công ở ảnh phải, rồi nút xuất.",
      [("Đồng bộ", "Tải phần dữ liệu còn thiếu từ nhà cung cấp."), ("Tiến trình nền (worker)", "Chương trình tự chạy đồng bộ theo chu kỳ.")],
      [("Nếu DNSE không phản hồi?", "Lần chạy ghi Thất bại hoặc Một phần, dữ liệu đã lưu giữ nguyên, lần sau tải tiếp.")],
      "Cuối cùng là kiểm chứng và giá trị thực tế.")

slide("verification", NAM, 30, "Kiểm thử", "Đã kiểm chứng những gì và bằng cách nào",
      "Số kiểm thử theo nhóm, 24 phép kiểm trực tiếp, đối chiếu yêu cầu học phần.",
      "157 kiểm thử tự động: 76 cơ sở dữ liệu và đơn vị, 44 nạp và API, 30 trình duyệt, 7 giao diện. Chạy trên cơ sở dữ liệu tạm. Kiểm thử chứng minh các trường hợp đã nêu chạy đúng, không chứng minh hệ thống hết lỗi.",
      "Nhóm có một trăm năm mươi bảy kiểm thử tự động, từ ràng buộc, transaction, đồng thời đến thao tác trên trình duyệt, cùng hai mươi tư phép kiểm trực tiếp trên dữ liệu thật; tất cả đều đạt. Các yêu cầu học phần đều có minh chứng: ba NF, ràng buộc, mười sáu truy vấn, view, thủ tục, hàm và giao dịch.",
      "Chỉ cột kiểm thử, rồi bảng yêu cầu.",
      [("Kiểm thử tự động", "Chương trình tự chạy và so kết quả với mong đợi."), ("Hồi quy", "Chạy lại toàn bộ sau khi sửa để chắc không hỏng phần cũ.")],
      [("Kiểm thử có làm bẩn dữ liệu thật không?", "Không, kiểm thử tạo cơ sở dữ liệu tạm và xóa sau khi chạy.")],
      "Sản phẩm này dùng được vào việc gì, và còn thiếu gì.")

slide("product", NAM, 60, "Ứng dụng thực tế", "Dùng được hôm nay, và cần gì để thành sản phẩm thương mại",
      "Ba cột: dùng được hiện tại, hướng phát triển thương mại (chưa có), điều kiện bắt buộc trước khi triển khai.",
      "Phân biệt rõ cái đã có với tiềm năng. Hiện là ứng dụng cục bộ, không đăng nhập, chưa được cấp phép dữ liệu, không được mô tả là sẵn sàng thương mại.",
      "Hôm nay MarketLab dùng được cho ba việc: dạy và học cơ sở dữ liệu trên dữ liệu thật; cá nhân hay nhóm nhỏ giữ một kho giá sạch để nghiên cứu; và kiểm soát chất lượng tệp dữ liệu trước khi dùng. Về thương mại, đây mới là tiềm năng: ví dụ công cụ quản trị dữ liệu nội bộ cho một nhóm phân tích đã có nguồn dữ liệu được cấp phép. Muốn vậy còn thiếu đăng nhập và phân quyền người dùng, hạ tầng máy chủ có sao lưu và giám sát, giấy phép dữ liệu, và dữ liệu sự kiện doanh nghiệp. Bản hiện tại chỉ chạy cục bộ và chưa thể triển khai thương mại.",
      "Đi lần lượt ba cột, dừng ở cột điều kiện.",
      [("Giấy phép dữ liệu", "Quyền hợp pháp để lưu, hiển thị, phân phối dữ liệu."), ("Xác thực", "Kiểm tra người dùng là ai trước khi cho phép.")],
      [("Sản phẩm có thương mại hóa được không?", "Có tiềm năng ở mảng quản trị dữ liệu nội bộ và đào tạo, nhưng chưa phải bây giờ: thiếu xác thực, hạ tầng và giấy phép dữ liệu. Nhóm cũng chưa nghiên cứu thị trường."),
       ("Điểm yếu lớn nhất là gì?", "Chạy cục bộ, không đăng nhập, phụ thuộc API công khai không cam kết, và chỉ có dữ liệu cuối ngày.")],
      "Em xin tổng kết.")

slide("conclusion", NAM, 20, "Kết luận", "Kết luận và hỏi đáp",
      "Bốn kết quả chính, hạn chế, lời cảm ơn.",
      "Nhắc lại: 3NF, toàn vẹn trong SQL Server, dữ liệu thật đối soát, ứng dụng dùng trực tiếp các đối tượng SQL.",
      "Tóm lại, nhóm đã thiết kế cơ sở dữ liệu đạt ba NF, giữ toàn vẹn ngay trong SQL Server, nạp dữ liệu thật đã đối soát và xây ứng dụng khai thác trực tiếp. Nhóm em cảm ơn thầy và các bạn, mời thầy đặt câu hỏi.",
      "Đứng cạnh Quân, mời câu hỏi.",
      [],
      [("Nếu làm tiếp, nhóm ưu tiên gì?", "Đăng nhập và phân quyền, lưu sự kiện doanh nghiệp, sao lưu định kỳ.")],
      "Hết phần trình bày.")


def clock(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def timeline() -> list[tuple[str, str]]:
    """(start, end) of every slide."""
    out, t = [], 0
    for s in SLIDES:
        out.append((clock(t), clock(t + s["seconds"])))
        t += s["seconds"]
    return out


TOTAL = sum(s["seconds"] for s in SLIDES)
assert TOTAL <= 15 * 60, clock(TOTAL)

if __name__ == "__main__":
    by = {who: sum(s["seconds"] for s in SLIDES if s["presenter"] == who) for who in (QUAN, NAM)}
    print(f"{len(SLIDES)} slides, {clock(TOTAL)}; " + ", ".join(f"{w} {clock(v)} ({v * 100 // TOTAL}%)" for w, v in by.items()))
    for s in SLIDES:
        rate = len(s["say"].split()) / s["seconds"]
        if rate > 3.6:
            print(f"  fast: {s['key']} {len(s['say'].split())} syllables in {s['seconds']} s = {rate:.1f}/s")
