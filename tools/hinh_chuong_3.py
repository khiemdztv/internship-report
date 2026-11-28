"""Vẽ Hình 3.1 – Kiến trúc và luồng xử lý của hệ thống phát hiện sai lệch (Chương 3).

Chạy:  python -W ignore project/tools/hinh_chuong_3.py
Ra:    bao_cao/figures/h3_1.png (200 dpi, rộng 15,5 cm, nền trắng, đen/xám + 1 màu nhấn)
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "bao_cao" / "figures" / "h3_1.png"

plt.rcParams.update({"font.family": "Times New Roman", "font.size": 10})
DEN, XAM, XAM_NHAT, NHAN = "#000000", "#595959", "#EDEDED", "#1F4E79"   # NHAN = màu nhấn duy nhất

W_CM, H_CM = 15.5, 10.6
fig = plt.figure(figsize=(W_CM / 2.54, H_CM / 2.54), dpi=200)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W_CM)
ax.set_ylim(0, H_CM)
ax.axis("off")


def hop(x, y, w, h, chu, nen="white", vien=DEN, net="-", mau_chu=DEN, co=10, lw=0.9):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.15",
                                fc=nen, ec=vien, lw=lw, ls=net))
    ax.text(x + w / 2, y + h / 2, chu, ha="center", va="center", fontsize=co, color=mau_chu,
            linespacing=1.2)


def mui_ten(x1, y1, x2, y2, mau=DEN, net="-", lw=0.9):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=9,
                                 color=mau, lw=lw, ls=net, shrinkA=0, shrinkB=0))


def duong(xs, ys, mau=DEN, net="-", lw=0.9):
    ax.plot(xs, ys, color=mau, ls=net, lw=lw, solid_capstyle="butt")


# ---- Tầng 1: nguồn dữ liệu ---------------------------------------------------------------
hop(0.3, 8.95, 8.0, 1.4, "Dữ liệu xuất từ DMS OneTech\nđầu đơn · chi tiết đơn · bảng kê chuyến xe", nen=XAM_NHAT)
hop(9.0, 8.95, 6.2, 1.4, "Dữ liệu danh mục\nhệ số quy đổi · mức % khuyến mãi\nánh xạ trạng thái · địa chỉ đăng ký",
    nen=XAM_NHAT, co=9.5)

# ---- Tầng 2: chuẩn bị dữ liệu ------------------------------------------------------------
hop(0.3, 7.35, 6.0, 1.1, "Làm sạch, chuẩn hóa, ẩn danh\n(Mục 3.2.1)")
hop(7.0, 7.35, 6.4, 1.1, "Chèn sai lệch có kiểm soát E1–E10, H1/H2\nvà sinh bảng nhãn (chỉ khi đánh giá)",
    vien=XAM, net="--", mau_chu=XAM, co=9.5)
mui_ten(3.3, 8.95, 3.3, 8.45)
mui_ten(6.3, 7.9, 7.0, 7.9, mau=XAM, net="--")

# ---- Tầng 3: bốn bộ phát hiện ------------------------------------------------------------
y3, h3, w3, gap = 4.8, 1.75, 3.475, 0.333
nhan_m = [
    "M1. Quy tắc\nnghiệp vụ\n(20 quy tắc)\n→ mức nghiêm trọng",
    "M2. Robust\nz-score\n(median/MAD)\n→ điểm |z|",
    "M3. Isolation\nForest và LOF\n(đặc trưng đơn)\n→ điểm bất thường",
    "M5. So khớp gần\nđúng địa chỉ\nvà đơn trùng\n→ điểm tương tự",
]
xs = [0.3 + i * (w3 + gap) for i in range(4)]
cx = [x + w3 / 2 for x in xs]
YBUS = 6.95
duong([3.3, 3.3], [7.35, YBUS])                        # chuẩn hóa -> thanh dẫn
duong([10.2, 10.2], [7.35, YBUS], mau=XAM, net="--")   # dữ liệu đã chèn lỗi -> thanh dẫn
duong([cx[0], cx[3]], [YBUS, YBUS])
duong([cx[3], 14.75], [YBUS, YBUS], mau=XAM, net=":")
duong([14.75, 14.75], [8.95, YBUS], mau=XAM, net=":")   # danh mục -> thanh dẫn
for x, c, t in zip(xs, cx, nhan_m):
    hop(x, y3, w3, h3, t, co=9.5)
    mui_ten(c, YBUS, c, y3 + h3)

# ---- Tầng 4: M4 ------------------------------------------------------------------------
y4, h4 = 2.6, 1.6
hop(0.3, y4, 14.9, h4,
    "M4. Mô hình kết hợp\n"
    "Tầng 1: đơn vi phạm quy tắc M1 → cảnh báo chắc chắn (ưu tiên cao nhất)\n"
    "Tầng 2: các đơn còn lại → xếp hạng theo điểm tổng hợp từ M2, LOF, M5",
    vien=NHAN, mau_chu=NHAN, lw=1.6)
for c in cx:
    mui_ten(c, y3, c, y4 + h4)

# ---- Tầng 5: đầu ra --------------------------------------------------------------------
hop(0.3, 0.2, 8.9, 1.8,
    "Bảng cảnh báo theo thứ tự ưu tiên\nmã đơn · loại sai lệch nghi ngờ · lý do · điểm\n"
    "→ đội triển khai kiểm tra k cảnh báo đầu mỗi ngày", nen=XAM_NHAT)
hop(9.9, 0.2, 5.3, 1.8, "Đánh giá so với bảng nhãn\n(Mục 3.4.2): Precision,\nRecall, F1, PR-AUC,\nPrecision@k",
    vien=XAM, net="--", mau_chu=XAM, co=9.5)
mui_ten(4.75, y4, 4.75, 2.0)
mui_ten(9.2, 1.1, 9.9, 1.1, mau=XAM, net="--")

OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=200, facecolor="white")
sys.stdout.reconfigure(encoding="utf-8")
print("Đã lưu", OUT)
