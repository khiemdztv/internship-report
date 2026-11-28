"""Tạo file PDF đề cương thực tập chi tiết gửi GVHD (Times New Roman 13, cùng kiểu với bản mô tả đề tài)."""
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

F = r"C:\Windows\Fonts"
pdfmetrics.registerFont(TTFont("TNR", rf"{F}\times.ttf"))
pdfmetrics.registerFont(TTFont("TNR-B", rf"{F}\timesbd.ttf"))
pdfmetrics.registerFont(TTFont("TNR-I", rf"{F}\timesi.ttf"))
pdfmetrics.registerFont(TTFont("TNR-BI", rf"{F}\timesbi.ttf"))
pdfmetrics.registerFontFamily("TNR", normal="TNR", bold="TNR-B", italic="TNR-I", boldItalic="TNR-BI")

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "De_cuong_chi_tiet_DoGiaKhiem.pdf"

body = ParagraphStyle("body", fontName="TNR", fontSize=13, leading=16, alignment=TA_JUSTIFY, spaceAfter=3)
small = ParagraphStyle("small", parent=body, fontSize=11.5, leading=14.5, alignment=0, spaceAfter=0)
small_c = ParagraphStyle("small_c", parent=small, alignment=TA_CENTER)
title = ParagraphStyle("title", parent=body, fontName="TNR-B", fontSize=16, leading=21, alignment=TA_CENTER)
topic = ParagraphStyle("topic", parent=body, fontName="TNR-BI", fontSize=13, leading=17, alignment=TA_CENTER)
h2 = ParagraphStyle("h2", parent=body, fontName="TNR-B", spaceBefore=7, spaceAfter=2, alignment=0)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=14, bulletIndent=2, spaceAfter=2)
caption = ParagraphStyle("caption", parent=body, fontName="TNR-B", fontSize=12, alignment=TA_CENTER, spaceBefore=3)
source = ParagraphStyle("source", parent=body, fontName="TNR-I", fontSize=11, alignment=0, spaceAfter=4)
# Mục lục chi tiết: cấp chương / cấp 2 / cấp 3
toc1 = ParagraphStyle("toc1", parent=body, fontName="TNR-B", spaceBefore=6, spaceAfter=1, alignment=0)
toc2 = ParagraphStyle("toc2", parent=body, fontName="TNR-B", leftIndent=14, spaceBefore=2, spaceAfter=0, alignment=0)
toc3 = ParagraphStyle("toc3", parent=body, leftIndent=32, spaceAfter=0)
ref = ParagraphStyle("ref", parent=body, leftIndent=1 * cm, firstLineIndent=-1 * cm, alignment=0, spaceAfter=2)


def P(t, s=body):
    return Paragraph(t, s)


def bullets(items):
    return [Paragraph(t, bullet, bulletText="–") for t in items]


def table(rows, widths):
    data = [[P(f"<b>{c}</b>" if i == 0 else c, small_c if i == 0 else small) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E6E6E6")),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def chapter(name, pages, sections):
    """sections: [(tên mục cấp 2, [(tên tiểu mục cấp 3, mô tả), ...]), ...]"""
    out = [P(f"{name} <font name='TNR-I' size='11.5'>(~{pages} trang)</font>", toc1)]
    for sec, subs in sections:
        out.append(P(sec, toc2))
        for sub, desc in subs:
            out.append(P(f"{sub}" + (f" – <i>{desc}</i>" if desc else ""), toc3))
    return out


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("TNR", 11)
    canvas.drawCentredString((3 * cm + A4[0] - 2.5 * cm) / 2, 1.5 * cm, str(doc.page))
    canvas.restoreState()


W = A4[0] - 3 * cm - 2.5 * cm
story = [
    P("ĐỀ CƯƠNG THỰC TẬP TỐT NGHIỆP CHI TIẾT", title), Spacer(1, 6),
    P("Ứng dụng quy tắc nghiệp vụ và học máy phát hiện bất thường trong dữ liệu đơn hàng "
      "trên hệ thống DMS OneTech – nghiên cứu tại Công ty Inter-K", topic), Spacer(1, 8),
]
info = [
    ["Sinh viên:", "Đỗ Gia Khiêm – Khóa K39, Khoa Khoa học Dữ liệu trong Kinh doanh"],
    ["Giảng viên hướng dẫn:", "TS. Nguyễn Khắc Cường"],
    ["Đơn vị thực tập:", "Công ty Inter-K – Bộ phận phân tích và triển khai phần mềm DMS (dự án DMS OneTech cho Masan)"],
]
ti = Table([[P(a, small), P(b, small)] for a, b in info], colWidths=[W * 0.31, W * 0.69])
ti.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                        ("LINEABOVE", (0, 0), (-1, 0), 0.5, colors.grey), ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.grey)]))
story += [ti]

# ---------------------------------------------------------------- 1. Tóm tắt
story += [P("1. Tóm tắt đề tài", h2),
          P("Dữ liệu đơn hàng trên DMS OneTech đi qua nhiều khâu (tạo đơn, xác nhận, ghép chuyến xe, xuất kho, giao "
            "hàng, đóng đơn) và giữa hai phân hệ. Sai lệch ở một khâu kéo theo sai lệch tồn kho, công nợ và doanh số, "
            "trong khi việc phát hiện hiện dựa chủ yếu vào đối chiếu thủ công giữa các báo cáo Excel. Đề tài xây dựng "
            "và so sánh bốn nhóm phương pháp phát hiện sai lệch – quy tắc nghiệp vụ, thống kê, học máy không giám sát "
            "và mô hình kết hợp – trên dữ liệu xuất từ hệ thống. Do dữ liệu không có nhãn lỗi, hiệu quả được đánh giá "
            "bằng phương pháp chèn lỗi có kiểm soát theo các loại sai lệch đã thực sự xảy ra khi triển khai, và kiểm "
            "chứng thêm trên 33 sai lệch có sẵn trong dữ liệu. Kết quả được quy đổi thành khối lượng công việc kiểm "
            "tra tiết kiệm được và đề xuất quy trình kiểm tra dữ liệu cho đội triển khai.")]

# ---------------------------------------------------------------- 2. Mục tiêu, câu hỏi
story += [P("2. Mục tiêu và câu hỏi nghiên cứu", h2),
          P("<b>Mục tiêu chung:</b> xây dựng cách tiếp cận có hệ thống để tự động phát hiện và xếp hạng ưu tiên các "
            "sai lệch dữ liệu đơn hàng trên DMS OneTech. <b>Câu hỏi nghiên cứu:</b>")]
story += bullets([
    "(Q1) Trong quy trình bán hàng – giao hàng trên DMS, những loại sai lệch dữ liệu nào thường gặp và phát sinh ở khâu nào?",
    "(Q2) Mỗi phương pháp (quy tắc, thống kê, học máy, kết hợp) phát hiện tốt và kém những loại sai lệch nào?",
    "(Q3) Hiệu quả phát hiện thay đổi thế nào theo tỷ lệ sai lệch và mức độ khó phát hiện?",
    "(Q4) Đội triển khai tiết kiệm được bao nhiêu công kiểm tra và nên tổ chức quy trình kiểm tra như thế nào?",
])

# ---------------------------------------------------------------- 3. Đối tượng, phạm vi
story += [P("3. Đối tượng và phạm vi nghiên cứu", h2)]
story += bullets([
    "<b>Đối tượng:</b> chất lượng dữ liệu đơn hàng bán và dữ liệu xuất hàng theo chuyến xe trên DMS OneTech.",
    "<b>Phạm vi dữ liệu:</b> dữ liệu xuất từ hệ thống giai đoạn 02/2026 – 09/2026 gồm 2.164 đơn, 5.354 dòng chi tiết "
    "(230 SKU, 37 cửa hàng), 5.358 dòng bảng kê chuyến xe; báo cáo đối chiếu trạng thái 273 kho với 44.115 đơn; "
    "danh sách 10 sự cố tại 7 NPP. Toàn bộ thông tin định danh cửa hàng, nhân viên, NPP đã được mã hóa.",
    "<b>Phạm vi nghiệp vụ:</b> từ khi tạo đơn đến khi đóng đơn; không bao gồm công nợ, kế toán và tồn kho chi tiết.",
    "<b>Lưu ý về dữ liệu:</b> dữ liệu nền là dữ liệu thật xuất từ hệ thống; các sai lệch dùng để đánh giá là sai lệch "
    "mô phỏng có căn cứ, được trình bày tách biệt với 33 sai lệch tự nhiên.",
])

# ---------------------------------------------------------------- 4. Phương pháp
story += [P("4. Dữ liệu và phương pháp nghiên cứu", h2),
          P("Danh mục sai lệch được xây dựng từ tài liệu hướng dẫn sử dụng, danh sách sự cố và báo cáo đối chiếu "
            "trạng thái (Bảng 2). Mỗi loại có biến thể <i>dễ</i> và <i>khó</i> phát hiện.")]
story += [KeepTogether([P("Bảng 2. Danh mục sai lệch dữ liệu", caption), table([
    ["Mã", "Loại sai lệch", "Căn cứ thực tế"],
    ["E1", "Lệch số lượng đơn – chuyến xe", "Danh sách sự cố; 11 ca trong dữ liệu nền"],
    ["E2", "Sai quy đổi chẵn/lẻ", "1 ca trong dữ liệu nền"],
    ["E3", "Sai số học tiền (trước/sau chiết khấu, tổng đơn)", "Logic báo cáo doanh số"],
    ["E4", "Đơn giá bất thường", "Lỗi nhập liệu phổ biến"],
    ["E5", "Số lượng bất thường so với thói quen mua", "Phân bố số lượng trong dữ liệu nền"],
    ["E6", "Trạng thái – thời gian mâu thuẫn", "7 ca trong dữ liệu nền"],
    ["E7", "Lệch trạng thái đồng bộ giữa hai phân hệ", "Báo cáo đối chiếu: 1.113/44.115 đơn"],
    ["E8", "Đơn trùng", "Gửi lặp khi mạng chậm"],
    ["E9", "Khuyến mãi sai", "Hướng dẫn xử lý từ chối khuyến mãi"],
    ["E10", "Địa chỉ giao không thống nhất (một cửa hàng, nhiều cách viết)", "14 cửa hàng trong dữ liệu nền"],
], [W * 0.09, W * 0.49, W * 0.42]), P("Nguồn: Sinh viên tổng hợp từ dữ liệu và tài liệu DMS OneTech", source)])]

story += [KeepTogether([P("Bảng 3. Các phương pháp phát hiện", caption), table([
    ["Mã", "Phương pháp", "Loại sai lệch kỳ vọng"],
    ["M1", "Bộ 15–20 quy tắc nghiệp vụ, mỗi quy tắc dẫn chiếu tài liệu hướng dẫn", "E1, E2, E3, E6, E7, E9"],
    ["M2", "Robust z-score (median/MAD) theo SKU và theo cửa hàng – SKU", "E4, E5"],
    ["M3", "Isolation Forest, LOF trên đặc trưng cấp dòng và cấp đơn", "E4, E5, một phần E8"],
    ["M4", "Kết hợp: quy tắc cho cảnh báo chắc chắn, điểm M2/M3 xếp hạng phần còn lại", "Tổng thể"],
    ["M5", "So khớp gần đúng: địa chỉ (chuẩn hóa tiếng Việt, rapidfuzz) và giỏ hàng trong khung thời gian ngắn",
     "E8, E10"],
], [W * 0.09, W * 0.6, W * 0.31]), P("Nguồn: Sinh viên đề xuất", source)])]

story += [P("<b>Thiết kế thực nghiệm.</b> Vì quy mô dữ liệu nhỏ, đề tài dùng hai kịch bản:")]
story += bullets([
    "<b>Kịch bản A (hỗn hợp):</b> chèn đủ 10 loại sai lệch với tỷ lệ 1%, 3%, 5% số đơn; lặp lại 20 lần với hạt giống "
    "ngẫu nhiên khác nhau; đánh giá hiệu quả tổng thể.",
    "<b>Kịch bản B (từng loại):</b> mỗi lần chỉ chèn một loại sai lệch (khoảng 50 trường hợp, một nửa dễ, một nửa khó); "
    "lặp lại 10 lần; đánh giá hiệu quả theo loại và theo mức độ khó.",
    "Bổ sung các <b>bất thường hợp lệ</b> (đơn lớn dịp khuyến mãi, giao một phần đã xác nhận, đơn hủy hợp lệ) "
    "để đo tỷ lệ báo động giả.",
    "<b>Chỉ số:</b> Precision, Recall, F1 theo loại và tổng thể; PR-AUC; Precision@k (k là số cảnh báo một nhân viên "
    "kiểm tra được mỗi ngày); thời gian chạy; số sai lệch tự nhiên phát hiện được trên 33 ca.",
    "<b>Công cụ:</b> Python (pandas, scikit-learn, rapidfuzz); Streamlit cho bảng cảnh báo.",
])

# ---------------------------------------------------------------- 5. Bố cục chi tiết
story += [P("5. Bố cục chi tiết của báo cáo", h2),
          P("Báo cáo dự kiến 25–30 trang nội dung, gồm 4 chương, trình bày theo hướng dẫn của Trường.")]
story += chapter("LỜI MỞ ĐẦU", 2, [])
story += bullets(["Lý do chọn đề tài; mục tiêu và câu hỏi nghiên cứu; đối tượng, phạm vi; phương pháp; "
                  "lưu ý về dữ liệu mô phỏng; bố cục báo cáo."])
story += chapter("CHƯƠNG 1. GIỚI THIỆU CÔNG TY INTER-K VÀ CÔNG VIỆC THỰC TẬP", "4–5", [
    ("1.1. Tổng quan về Công ty Inter-K", [
        ("1.1.1. Quá trình hình thành và phát triển", ""),
        ("1.1.2. Lĩnh vực hoạt động và sản phẩm", "giải pháp DMS/SFA, quản lý tài sản"),
        ("1.1.3. Cơ cấu tổ chức", "sơ đồ tổ chức, chức năng các bộ phận"),
    ]),
    ("1.2. Dự án triển khai DMS OneTech cho Masan", [
        ("1.2.1. Mục tiêu và phạm vi dự án", "mạng lưới NPP, các phân hệ chính"),
        ("1.2.2. Vai trò của bộ phận phân tích và triển khai", "đào tạo NPP, hỗ trợ, đối soát dữ liệu"),
    ]),
    ("1.3. Vị trí và công việc thực tập", [
        ("1.3.1. Nhiệm vụ được giao", "hỗ trợ NPP, rà soát tài liệu hướng dẫn, đối chiếu báo cáo"),
        ("1.3.2. Kiến thức, kỹ năng vận dụng và bài học kinh nghiệm", ""),
    ]),
])
story += chapter("CHƯƠNG 2. THỰC TRẠNG QUY TRÌNH BÁN HÀNG – GIAO HÀNG VÀ CHẤT LƯỢNG DỮ LIỆU TRÊN DMS ONETECH",
                 "6–7", [
    ("2.1. Quy trình bán hàng – giao hàng trên DMS OneTech", [
        ("2.1.1. Các bước và các vai trò tham gia", "sơ đồ quy trình từ tạo đơn đến đóng đơn"),
        ("2.1.2. Luồng trạng thái đơn hàng và đồng bộ giữa hai phân hệ", "bảng ánh xạ trạng thái"),
    ]),
    ("2.2. Nguồn dữ liệu và hệ thống báo cáo", [
        ("2.2.1. Các báo cáo đơn hàng, chi tiết đơn và bảng kê chuyến xe", "cấu trúc, khóa liên kết"),
        ("2.2.2. Hồ sơ dữ liệu nền", "thống kê mô tả: trạng thái, giá trị đơn, cơ cấu ngành hàng, thời gian xử lý"),
    ]),
    ("2.3. Thực trạng sai lệch dữ liệu", [
        ("2.3.1. Sai lệch ghi nhận trong quá trình triển khai", "danh sách sự cố, báo cáo đối chiếu 273 kho"),
        ("2.3.2. Sai lệch phát hiện trong dữ liệu nền", "33 trường hợp, phân theo loại"),
        ("2.3.3. Khó khăn của NPP khi chuyển đổi hệ thống", "tổng hợp câu hỏi của NPP"),
    ]),
    ("2.4. Đánh giá chung", [
        ("2.4.1. Hạn chế của cách kiểm tra thủ công hiện nay", ""),
        ("2.4.2. Nhu cầu phát hiện sai lệch tự động", ""),
    ]),
])
story += chapter("CHƯƠNG 3. DỮ LIỆU VÀ PHƯƠNG PHÁP NGHIÊN CỨU", "6–7", [
    ("3.1. Cơ sở lý thuyết", [
        ("3.1.1. Chất lượng dữ liệu và các chiều đánh giá", "Wang & Strong, DAMA-DMBOK"),
        ("3.1.2. Các phương pháp phát hiện bất thường", "thống kê bền vững, Isolation Forest, LOF"),
        ("3.1.3. Đánh giá bằng chèn lỗi có kiểm soát", "lý do dùng khi dữ liệu không có nhãn"),
    ]),
    ("3.2. Chuẩn bị dữ liệu", [
        ("3.2.1. Làm sạch, chuẩn hóa và ẩn danh", ""),
        ("3.2.2. Danh mục sai lệch và căn cứ", "E1–E10, biến thể dễ/khó"),
    ]),
    ("3.3. Các phương pháp phát hiện", [
        ("3.3.1. Bộ quy tắc nghiệp vụ", "nhóm quy tắc, dẫn chiếu tài liệu"),
        ("3.3.2. Phương pháp thống kê và học máy không giám sát", "đặc trưng, tham số"),
        ("3.3.3. So khớp gần đúng và mô hình kết hợp", "cách xếp hạng cảnh báo"),
    ]),
    ("3.4. Thiết kế thực nghiệm", [
        ("3.4.1. Kịch bản chèn sai lệch", "kịch bản A, B và bất thường hợp lệ"),
        ("3.4.2. Chỉ số đánh giá", "Precision, Recall, F1, PR-AUC, Precision@k"),
    ]),
])
story += chapter("CHƯƠNG 4. KẾT QUẢ VÀ ĐỀ XUẤT GIẢI PHÁP", "6–7", [
    ("4.1. Kết quả phát hiện sai lệch", [
        ("4.1.1. So sánh hiệu quả tổng thể các phương pháp", ""),
        ("4.1.2. Hiệu quả theo loại sai lệch và mức độ khó", ""),
        ("4.1.3. Phân tích độ nhạy", "theo tỷ lệ sai lệch và tham số mô hình"),
        ("4.1.4. Kết quả trên sai lệch tự nhiên", ""),
    ]),
    ("4.2. Đánh giá hiệu quả kinh doanh", [
        ("4.2.1. Khối lượng công việc kiểm tra tiết kiệm được", "ba kịch bản thấp – trung bình – cao, quy mô 273 kho"),
        ("4.2.2. Hạn chế của kết quả", ""),
    ]),
    ("4.3. Đề xuất giải pháp", [
        ("4.3.1. Quy trình kiểm tra dữ liệu cho đội triển khai", "tần suất, phân công, ngưỡng cảnh báo"),
        ("4.3.2. Bảng cảnh báo sai lệch", "giao diện, cách sử dụng"),
    ]),
])
story += chapter("KẾT LUẬN", "1–2", [])
story += bullets(["Đóng góp của đề tài; hạn chế (sai lệch mô phỏng, giả định về thời gian kiểm tra); "
                  "hướng phát triển (áp dụng trên dữ liệu vận hành thực tế, mở rộng sang tồn kho và công nợ)."])
story += [P("<b>Phụ lục:</b> từ điển dữ liệu; bảng quy tắc nghiệp vụ; tham số chèn sai lệch; hình ảnh bảng cảnh báo.")]

# ---------------------------------------------------------------- 6. Kế hoạch
story += [P("6. Kế hoạch thực hiện", h2)]
story += [KeepTogether([P("Bảng 4. Kế hoạch thực hiện", caption), table([
    ["Tuần", "Thời gian", "Công việc", "Kết quả"],
    ["1", "04/11 – 10/11", "Hoàn thiện đề cương; xây dựng công cụ chèn sai lệch", "Đề cương; dữ liệu thực nghiệm"],
    ["2", "11/11 – 17/11", "Bộ quy tắc nghiệp vụ; viết Chương 1", "Bảng quy tắc; Chương 1"],
    ["3", "18/11 – 24/11", "Phương pháp thống kê, học máy, so khớp; đánh giá; viết Chương 2", "Kết quả sơ bộ; Chương 2"],
    ["4", "25/11 – 01/12", "Mô hình kết hợp; phân tích độ nhạy; viết Chương 3", "Bản nháp Chương 1–3 gửi GVHD"],
    ["5", "02/12 – 08/12", "Bảng cảnh báo; viết Chương 4, Kết luận, Lời mở đầu", "Bản thảo đầy đủ"],
    ["6", "09/12 – 15/12", "Chỉnh sửa theo góp ý; định dạng; hoàn thiện hồ sơ", "Báo cáo hoàn chỉnh"],
], [W * 0.09, W * 0.2, W * 0.43, W * 0.28]), P("Nguồn: Sinh viên lập", source)])]

# ---------------------------------------------------------------- 7. Tài liệu tham khảo
story += [P("7. Tài liệu tham khảo dự kiến", h2), P("<b>Tiếng Anh</b>")]
story += [P(t, ref) for t in [
    "Abedjan, Z., Chu, X., Deng, D., Fernandez, R.C., Ilyas, I.F., Ouzzani, M., Papotti, P., Stonebraker, M. and "
    "Tang, N. (2016), “Detecting data errors: Where are we and what needs to be done?”, <i>Proceedings of the VLDB "
    "Endowment</i>, 9(12), pp. 993-1004.",
    "Arocena, P.C., Glavic, B., Mecca, G., Miller, R.J., Papotti, P. and Santoro, D. (2015), “Messing up with BART: "
    "Error generation for evaluating data-cleaning algorithms”, <i>Proceedings of the VLDB Endowment</i>, 9(2), pp. 36-47.",
    "Breunig, M.M., Kriegel, H.-P., Ng, R.T. and Sander, J. (2000), “LOF: Identifying density-based local outliers”, "
    "<i>Proceedings of the 2000 ACM SIGMOD International Conference on Management of Data</i>, pp. 93-104.",
    "Chandola, V., Banerjee, A. and Kumar, V. (2009), “Anomaly detection: A survey”, <i>ACM Computing Surveys</i>, "
    "41(3), Article 15.",
    "DAMA International (2017), <i>DAMA-DMBOK: Data Management Body of Knowledge</i>, 2nd ed., Technics Publications, "
    "Basking Ridge, NJ.",
    "Iglewicz, B. and Hoaglin, D.C. (1993), <i>How to Detect and Handle Outliers</i>, ASQC Quality Press, Milwaukee.",
    "Liu, F.T., Ting, K.M. and Zhou, Z.-H. (2008), “Isolation Forest”, <i>Proceedings of the 8th IEEE International "
    "Conference on Data Mining</i>, pp. 413-422.",
    "Wang, R.Y. and Strong, D.M. (1996), “Beyond accuracy: What data quality means to data consumers”, "
    "<i>Journal of Management Information Systems</i>, 12(4), pp. 5-33.",
]]
story += [P("<b>Tài liệu nội bộ</b>"),
          P("Inter-K (2025–2026), <i>Bộ tài liệu hướng dẫn sử dụng hệ thống DMS OneTech</i> (quản lý bán hàng, quản lý "
            "giao hàng, xử lý từ chối khuyến mãi, báo cáo RPT049), tài liệu nội bộ dự án.", ref)]

doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=3 * cm, rightMargin=2.5 * cm, topMargin=2.5 * cm,
                        bottomMargin=2.5 * cm, title="Đề cương thực tập chi tiết – Đỗ Gia Khiêm", author="Đỗ Gia Khiêm")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print(OUT)
