"""Tạo file PDF trình bày sơ bộ đề tài gửi GVHD (Times New Roman 13)."""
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

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "Mo_ta_de_tai_DoGiaKhiem.pdf"

body = ParagraphStyle("body", fontName="TNR", fontSize=13, leading=16, alignment=TA_JUSTIFY, spaceAfter=3)
small = ParagraphStyle("small", parent=body, fontSize=11.5, leading=14.5, alignment=0, spaceAfter=0)
small_c = ParagraphStyle("small_c", parent=small, alignment=TA_CENTER)
title = ParagraphStyle("title", parent=body, fontName="TNR-B", fontSize=16, leading=21, alignment=TA_CENTER)
topic = ParagraphStyle("topic", parent=body, fontName="TNR-BI", fontSize=13, leading=17, alignment=TA_CENTER)
h2 = ParagraphStyle("h2", parent=body, fontName="TNR-B", spaceBefore=7, spaceAfter=2, alignment=0)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=14, bulletIndent=2, spaceAfter=2)
caption = ParagraphStyle("caption", parent=body, fontName="TNR-B", fontSize=12, alignment=TA_CENTER, spaceBefore=3)
source = ParagraphStyle("source", parent=body, fontName="TNR-I", fontSize=11, alignment=0, spaceAfter=4)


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


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("TNR", 11)
    canvas.drawCentredString((3 * cm + A4[0] - 2.5 * cm) / 2, 1.5 * cm, str(doc.page))
    canvas.restoreState()


W = A4[0] - 3 * cm - 2.5 * cm
story = [
    P("ĐỀ XUẤT ĐỀ TÀI THỰC TẬP TỐT NGHIỆP", title), Spacer(1, 6),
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

story += [P("1. Bối cảnh và lý do chọn đề tài", h2),
          P("Trong quá trình triển khai hệ thống quản lý phân phối (DMS) OneTech cho mạng lưới nhà phân phối (NPP) "
            "của Masan, dữ liệu đơn hàng đi qua nhiều khâu: nhân viên bán hàng tạo đơn, NPP xác nhận, ghép chuyến xe, "
            "xuất kho, giao hàng và đóng đơn. Sai lệch ở một khâu sẽ kéo theo sai lệch về tồn kho, công nợ và doanh số. "
            "Dự án đã ghi nhận các trường hợp số lượng trên đơn khác số lượng trên chuyến xe, và 1.113/44.115 đơn có "
            "trạng thái giữa hai phân hệ chưa đồng bộ tại thời điểm lập một báo cáo đối chiếu. Việc phát hiện sai lệch "
            "hiện chủ yếu dựa vào đối chiếu thủ công giữa các báo cáo Excel, tốn công và dễ bỏ sót khi số NPP tăng. "
            "Đề tài đề xuất cách tiếp cận có hệ thống, kết hợp quy tắc nghiệp vụ với thống kê và học máy để tự động "
            "phát hiện và xếp hạng ưu tiên các sai lệch.")]

story += [P("2. Mục tiêu nghiên cứu", h2)]
story += bullets([
    "Hệ thống hóa các loại sai lệch dữ liệu trong quy trình bán hàng – giao hàng trên DMS OneTech.",
    "Xây dựng và so sánh các phương pháp phát hiện: quy tắc nghiệp vụ, thống kê, học máy không giám sát "
    "và mô hình kết hợp.",
    "Đánh giá hiệu quả phát hiện theo từng loại sai lệch và mức độ khó phát hiện.",
    "Lượng hóa khối lượng công việc kiểm tra tiết kiệm được và đề xuất quy trình kiểm tra dữ liệu cho đội triển khai.",
])

story += [P("3. Dữ liệu nghiên cứu", h2),
          P("Dữ liệu được xuất từ các báo cáo của hệ thống DMS OneTech trong giai đoạn triển khai (01/2026 – 09/2026) "
            "và đã được ẩn danh các thông tin định danh cửa hàng, nhân viên, nhà phân phối.")]
story += [KeepTogether([P("Bảng 1. Nguồn dữ liệu nghiên cứu", caption), table([
    ["Dữ liệu", "Nội dung chính", "Quy mô"],
    ["Danh sách đơn hàng bán", "Trạng thái, thời điểm tạo – giao – đóng đơn, giá trị, chuyến xe", "2.164 đơn"],
    ["Chi tiết đơn hàng", "SKU, đơn giá, hệ số quy đổi, số lượng chẵn/lẻ, chiết khấu, khuyến mãi",
     "5.354 dòng, 230 SKU"],
    ["Bảng kê xuất hàng theo chuyến xe", "Số lượng thực xuất theo đơn và chuyến xe", "5.358 dòng"],
    ["Báo cáo đối chiếu trạng thái đơn", "Trạng thái đơn giữa hai phân hệ theo kho NPP", "273 kho, 44.115 đơn"],
    ["Danh sách sự cố", "Các trường hợp lệch số lượng đơn – chuyến xe đã ghi nhận", "10 trường hợp, 7 NPP"],
], [W * 0.3, W * 0.47, W * 0.23]), P("Nguồn: Hệ thống DMS OneTech, sinh viên tổng hợp", source)])]

story += [P("4. Phương pháp nghiên cứu", h2)]
story += bullets([
    "<b>Phân tích nghiệp vụ:</b> từ tài liệu hướng dẫn sử dụng và quy trình triển khai, xây dựng danh mục sai lệch, "
    "bộ quy tắc kiểm tra và bảng ánh xạ trạng thái.",
    "<b>Phát hiện bất thường:</b> bộ quy tắc nghiệp vụ; robust z-score theo SKU và cửa hàng; Isolation Forest và LOF; "
    "so khớp chuỗi gần đúng cho đơn trùng và cửa hàng trùng; mô hình kết hợp xếp hạng cảnh báo.",
    "<b>Đánh giá:</b> dùng phương pháp chèn lỗi có kiểm soát (error injection) trên dữ liệu hệ thống, theo các loại sai "
    "lệch đã ghi nhận (lệch đơn – chuyến xe, lệch trạng thái đồng bộ, sai quy đổi, sai tiền, giá và số lượng bất "
    "thường, đơn trùng…), với tỷ lệ 1% – 5%; đo Precision, Recall, F1 và Precision@k; kiểm chứng thêm trên "
    "33 sai lệch sẵn có trong dữ liệu.",
    "<b>Công cụ:</b> Python (pandas, scikit-learn, rapidfuzz); Power BI hoặc Streamlit cho bảng cảnh báo.",
])

story += [P("5. Kết quả dự kiến", h2)]
story += bullets([
    "Danh mục sai lệch dữ liệu và bộ quy tắc kiểm tra có dẫn chiếu nghiệp vụ.",
    "Kết quả so sánh hiệu quả các phương pháp phát hiện theo từng loại sai lệch.",
    "Bảng cảnh báo sai lệch và đề xuất quy trình kiểm tra dữ liệu cho đội triển khai DMS.",
])

story += [P("6. Bố cục dự kiến của báo cáo", h2)]
story += bullets([
    "<b>Chương 1.</b> Giới thiệu Công ty Inter-K và công việc thực tập.",
    "<b>Chương 2.</b> Thực trạng quy trình bán hàng – giao hàng và chất lượng dữ liệu trên DMS OneTech.",
    "<b>Chương 3.</b> Dữ liệu và phương pháp nghiên cứu.",
    "<b>Chương 4.</b> Kết quả, đề xuất giải pháp; kết luận và hướng phát triển.",
])

doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=3 * cm, rightMargin=2.5 * cm, topMargin=2.5 * cm,
                        bottomMargin=2.5 * cm, title="Đề xuất đề tài thực tập – Đỗ Gia Khiêm", author="Đỗ Gia Khiêm")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print(OUT)
