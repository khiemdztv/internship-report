"""Sinh hình cho Chương 1 và Chương 2 của báo cáo (PNG 200 dpi vào bao_cao/figures/).

Chạy:  python -W ignore project/tools/hinh_chuong_1_2.py
Hình:
  h1_1.png  Mô hình tổ chức triển khai dự án DMS OneTech (sơ đồ khối)
  h2_1.png  Quy trình bán hàng – giao hàng trên DMS OneTech (luồng theo vai trò)
  h2_2.png  Hồ sơ dữ liệu nền: trạng thái, giá trị đơn, số dòng/đơn, cơ cấu ngành hàng
  h2_3.png  Phân bố 433 SO "Chưa sync" cần theo dõi (18 "Đã gửi đơn" + 415 "Chờ xác nhận") theo 273 kho
            (Process_Compare, sheet Detail; bỏ 680 SO "Hủy bởi ĐDKD")
Đồng thời in ra các số liệu dùng trong văn bản Chương 2 để đối chiếu.
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]           # project/
OUT = ROOT.parent / "bao_cao" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
PROC = ROOT / "data" / "processed"
RAW_PC = ROOT.parent / "Inter-K" / "Process_Compare report.xlsm"   # sheet Detail: trạng thái từng SO

INK = "#1a1a1a"        # chữ, viền chính
GREY = "#7f7f7f"       # thành phần phụ
LIGHT = "#d9d9d9"      # nền ô, lưới
ACCENT = "#1f4e79"     # màu nhấn duy nhất

plt.rcParams.update({
    "font.family": "Times New Roman", "font.size": 10, "axes.titlesize": 10.5,
    "axes.labelsize": 10, "xtick.labelsize": 9.5, "ytick.labelsize": 9.5,
    "axes.edgecolor": GREY, "axes.linewidth": 0.8, "axes.spines.top": False,
    "axes.spines.right": False, "savefig.dpi": 200, "savefig.facecolor": "white",
})


def vn(x, nd=0):
    """Định dạng số kiểu Việt Nam: 1.234,5"""
    s = f"{x:,.{nd}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def box(ax, x, y, w, h, text, fc="white", ec=INK, lw=1.0, ls="-", fs=9.5, weight="normal", color=INK):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.06",
                                fc=fc, ec=ec, lw=lw, ls=ls))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, fontweight=weight, color=color, linespacing=1.25)


def arrow(ax, p, q, color=INK, ls="-", lw=1.0, rad=0.0, style="-|>"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=10, color=color, lw=lw, ls=ls,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=0, shrinkB=0))


# --------------------------------------------------------------------------- Hình 1.1
def hinh_1_1():
    fig, ax = plt.subplots(figsize=(6.1, 4.3))
    ax.set_xlim(0, 10); ax.set_ylim(0, 7.2); ax.axis("off")

    box(ax, 3.65, 6.65, 3.6, 0.6, "Ban điều hành Inter-K", fc=LIGHT, weight="bold")
    xs = [1.3, 3.65, 6.0]
    labels = ["Quản lý ứng dụng\n(DC-AMS)", "Dịch vụ dữ liệu\n(DC.DATA)", "Giải pháp AI\nvà phần mềm"]
    ax.plot([1.3, 6.0], [6.1, 6.1], color=INK, lw=1.0)
    ax.plot([3.65, 3.65], [6.35, 6.1], color=INK, lw=1.0)
    for x, t in zip(xs, labels):
        box(ax, x, 5.45, 2.25, 0.8, t, fs=9.2)
        ax.plot([x, x], [6.1, 5.85], color=INK, lw=1.0)

    box(ax, 1.3, 4.25, 2.25, 0.66, "Quản lý dự án\nDMS OneTech", lw=1.4, ec=ACCENT, weight="bold", color=ACCENT, fs=9.2)
    arrow(ax, (1.3, 5.05), (1.3, 4.58))
    box(ax, 1.3, 3.2, 2.25, 0.68, "Trưởng nhóm\n(Team Leader)", fs=9.2)
    arrow(ax, (1.3, 3.92), (1.3, 3.5))

    ax.plot([0.65, 7.65], [2.6, 2.6], color=INK, lw=1.0)
    ax.plot([1.3, 1.3], [2.9, 2.6], color=INK, lw=1.0)
    groups = [("Nhóm 1", 0.65), ("Nhóm 2", 1.95), ("…", 3.0), ("Nhóm 5\n(tác giả)", 4.15), ("…", 5.3),
              ("Nhóm 11", 6.35), ("Nhóm 12", 7.65)]
    for t, x in groups:
        if t == "…":
            ax.text(x, 2.05, "…", ha="center", va="center", fontsize=12, color=INK)
            continue
        hl = "tác giả" in t
        box(ax, x, 2.05, 1.15, 0.66, t, ec=ACCENT if hl else INK, lw=1.4 if hl else 1.0,
            color=ACCENT if hl else INK, fs=9)
        ax.plot([x, x], [2.6, 2.38], color=INK, lw=1.0)
    ax.text(4.15, 1.4, "33 lượt phân công nhân viên triển khai (2–4 người/nhóm)", ha="center", fontsize=9.2,
            style="italic", color=INK)
    box(ax, 4.15, 0.5, 6.4, 0.6, "Kế toán 80 NPP và chi nhánh", fs=9.2)
    arrow(ax, (4.15, 1.22), (4.15, 0.8))

    box(ax, 8.8, 5.0, 2.65, 1.3, "Masan – The CrownX\n(chủ sở hữu nền tảng;\nban hành HDSD)",
        fc=LIGHT, ls="--", fs=8.8)
    arrow(ax, (7.55, 4.6), (2.43, 4.3), ls="--", color=GREY, style="<|-|>")
    ax.text(4.95, 4.08, "yêu cầu, tài liệu, hỗ trợ", fontsize=8.8, color=GREY, ha="center", rotation=3.3)
    ax.plot([8.75, 8.75], [4.35, 0.5], color=GREY, lw=1.0, ls="--")
    arrow(ax, (8.75, 0.5), (7.35, 0.5), ls="--", color=GREY)
    fig.savefig(OUT / "h1_1.png", bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)


# --------------------------------------------------------------------------- Hình 2.1
def hinh_2_1():
    fig, ax = plt.subplots(figsize=(6.1, 4.9))
    ax.set_xlim(-0.05, 9.35); ax.set_ylim(-0.3, 9.6); ax.axis("off")
    lanes = [("Bán hàng\n(ĐDKD/NVBH – Wincare)", 1.55), ("Xử lý đơn\n(kế toán NPP – OneTech)", 4.65),
             ("Kho – giao hàng\n(NPP, NVGH – OneTech)", 7.75)]
    for t, x in lanes:
        ax.add_patch(plt.Rectangle((x - 1.55, -0.25), 3.1, 9.25, fc="#f4f4f4" if x != 4.65 else "#ececec", ec=LIGHT, lw=0.8))
        ax.text(x, 9.3, t, ha="center", va="center", fontsize=9.5, fontweight="bold", linespacing=1.15)

    W, H = 2.95, 0.8
    steps = [  # (lane x, y, hành động, trạng thái)
        (1.55, 8.35, "1. Tạo đơn tại cửa hàng", "Đơn: Chờ xác nhận"),
        (1.55, 7.25, "2. Gửi đơn về NPP", "Đơn: Đã gửi đơn"),
        (4.65, 6.15, "3. Kiểm tra, sửa/hủy đơn", "Đối chiếu tồn kho RPT005"),
        (4.65, 5.0, "4. Tạo chuyến xe", "CX: Chờ xác nhận xe"),
        (4.65, 3.9, "5. Xác nhận chuyến xe", "Đơn: Chờ giao; phiếu 55+77"),
        (7.75, 2.8, "6. Xác nhận xuất hàng", "Đơn: Đang giao; phiếu 77"),
        (7.75, 1.7, "7. Xác nhận giao hàng", "Đơn: Đã giao"),
        (4.65, 0.45, "8. Xác nhận đã đóng", "Đơn và CX: Đã đóng"),
    ]
    for x, y, a, s in steps:
        ax.add_patch(FancyBboxPatch((x - W / 2, y - H / 2), W, H, boxstyle="round,pad=0,rounding_size=0.08",
                                    fc="white", ec=INK, lw=1.0))
        if s:
            ax.text(x, y + 0.15, a, ha="center", va="center", fontsize=9.3, fontweight="bold")
            ax.text(x, y - 0.19, s, ha="center", va="center", fontsize=9.0, color=ACCENT)
        else:
            ax.text(x, y, a, ha="center", va="center", fontsize=9.5, fontweight="bold", linespacing=1.15)
    pts = [(s[0], s[1]) for s in steps]
    for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
        if x1 == x2:
            arrow(ax, (x1, y1 - H / 2), (x2, y2 + H / 2))
        else:
            sx = 1 if x2 > x1 else -1
            ax.plot([x1 + sx * W / 2, x2], [y1, y1], color=INK, lw=1.0)
            arrow(ax, (x2, y1), (x2, y2 + H / 2))
    # Đồng bộ Wincare -> OneTech
    ax.text(3.83, 7.33, "đồng bộ", fontsize=9.3, color=GREY, style="italic", ha="center", va="bottom")
    # Luồng ngoại lệ: nhận lại hàng -> về Đã gửi đơn
    ax.plot([7.75 + W / 2, 9.25], [1.7, 1.7], color=GREY, lw=1.0, ls="--")
    ax.plot([9.25, 9.25], [1.7, 6.15], color=GREY, lw=1.0, ls="--")
    arrow(ax, (9.25, 6.15), (4.65 + W / 2, 6.15), color=GREY, ls="--")
    ax.text(7.75, 6.4, "Nhận lại hàng từ NVGH:\nđơn về Đã gửi đơn; phiếu 55", ha="center", fontsize=9.0,
            color=GREY, linespacing=1.15)
    ax.text(4.65, 2.65, "Hủy xác nhận xe / hủy\nchuyến: đơn về Đã gửi đơn", ha="center", fontsize=9.0,
            color=GREY, linespacing=1.15)
    fig.savefig(OUT / "h2_1.png", bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)


# --------------------------------------------------------------------------- Hình 2.2
def hinh_2_2(h, d):
    fig, axs = plt.subplots(2, 2, figsize=(6.1, 5.0))
    fig.subplots_adjust(hspace=0.62, wspace=0.55)

    # (a) Trạng thái đơn
    ax = axs[0, 0]
    tt = h.trang_thai.value_counts()
    ax.barh(tt.index[::-1], tt.values[::-1], color=[ACCENT if i == len(tt) - 1 else GREY for i in range(len(tt))],
            height=0.62)
    for i, v in enumerate(tt.values[::-1]):
        ax.text(v + 20, i, f"{vn(v)} ({vn(100 * v / len(h), 1)}%)", va="center", fontsize=8.8)
    ax.set_xlim(0, tt.max() * 1.75); ax.set_xlabel("Số đơn")
    ax.set_title("(a) Trạng thái đơn hàng (n = 2.164)", loc="left")

    # (b) Giá trị đơn (log)
    ax = axs[0, 1]
    v = h.tong_tien / 1e6
    bins = np.logspace(np.log10(v.min()), np.log10(v.max()), 30)
    ax.hist(v, bins=bins, color=GREY, ec="white", lw=0.5)
    ax.set_xscale("log")
    med = v.median()
    ax.axvline(med, color=ACCENT, lw=1.4)
    ax.text(med * 4, ax.get_ylim()[1] * 0.95, f"Trung vị:\n{vn(med, 2)} triệu đồng", color=ACCENT, fontsize=8.8,
            va="top")
    ax.set_xticks([0.01, 0.1, 1, 10, 100]); ax.set_xticklabels(["0,01", "0,1", "1", "10", "100"])
    ax.set_xlabel("Giá trị đơn (triệu đồng, thang log)"); ax.set_ylabel("Số đơn")
    ax.set_title("(b) Phân bố giá trị đơn", loc="left")

    # (c) Số dòng/đơn
    ax = axs[1, 0]
    n = d.groupby("ma_don").size().clip(upper=8)
    c = n.value_counts().sort_index()
    ax.bar([str(i) if i < 8 else "≥8" for i in c.index], c.values, color=GREY, width=0.68)
    ax.set_xlabel("Số dòng sản phẩm trên một đơn"); ax.set_ylabel("Số đơn")
    ax.set_title("(c) Số dòng chi tiết trên mỗi đơn", loc="left")

    # (d) Cơ cấu ngành hàng theo giá trị
    ax = axs[1, 1]
    sd = (d.groupby("sub_division").tien_sau_ck.sum() / d.tien_sau_ck.sum()).sort_values()
    names = {"Convenience Foods": "Thực phẩm tiện lợi", "Seasoning": "Gia vị", "Home Care": "Hóa phẩm gia dụng",
             "Coffee": "Cà phê", "Processed Meats": "Thịt chế biến", "Refreshment Drinks": "Đồ uống giải khát",
             "Nutrition": "Dinh dưỡng", "Beer": "Bia"}
    ax.barh([names[k] for k in sd.index], sd.values * 100,
            color=[ACCENT if i == len(sd) - 1 else GREY for i in range(len(sd))], height=0.62)
    for i, x in enumerate(sd.values * 100):
        ax.text(x + 0.8, i, f"{vn(x, 1)}%", va="center", fontsize=8.8)
    ax.set_xlim(0, sd.max() * 100 * 1.35); ax.set_xlabel("% giá trị sau chiết khấu")
    ax.set_title("(d) Cơ cấu ngành hàng theo giá trị", loc="left")
    for a in axs.flat:
        a.grid(False)
    fig.savefig(OUT / "h2_2.png", bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)


# --------------------------------------------------------------------------- Hình 2.3
def so_can_theo_doi():
    """Số SO "Chưa sync" cần theo dõi (Đã gửi đơn + Chờ xác nhận) theo kho, từ sheet Detail của Process_Compare.
    Bỏ 680 SO "Hủy bởi ĐDKD" (không cần đồng bộ). Trả về Series theo đủ 273 kho (kho không có SO = 0)."""
    det = pd.read_excel(RAW_PC, sheet_name="Detail")
    cs = det[det["Trạng thái SO NPP"] == "Chưa sync"]
    m = cs[cs["Trạng thái"].isin(["Đã gửi đơn", "Chờ xác nhận"])]
    vc = m["Mã kho"].value_counts().reindex(det["Mã kho"].unique(), fill_value=0)
    gui = cs[cs["Trạng thái"] == "Đã gửi đơn"]["Mã kho"].value_counts()
    return vc.sort_values(ascending=False), gui


def hinh_2_3():
    s, gui = so_can_theo_doi()
    c = s.to_numpy()
    fig, axs = plt.subplots(1, 2, figsize=(6.1, 2.6))
    fig.subplots_adjust(wspace=0.45)
    ax = axs[0]
    edges = [0, 1, 2, 6, 11, 21, 10 ** 6]
    lab = ["0", "1", "2–5", "6–10", "11–20", "≥ 21"]
    cnt = [((c >= lo) & (c < hi)).sum() for lo, hi in zip(edges[:-1], edges[1:])]
    ax.bar(lab, cnt, color=[LIGHT] + [GREY] * (len(cnt) - 1), width=0.68, ec=GREY, lw=0.6)
    for i, v in enumerate(cnt):
        ax.text(i, v + 3, vn(v), ha="center", fontsize=8.8)
    ax.set_xlabel("Số SO cần theo dõi trong kho"); ax.set_ylabel("Số kho")
    ax.set_title(f"(a) {vn(len(c))} kho theo số SO", loc="left")
    ax.set_ylim(0, max(cnt) * 1.18)

    ax = axs[1]
    c1 = c[c > 0]
    x = np.arange(1, len(c1) + 1)
    y = np.cumsum(c1) / c1.sum() * 100
    ax.plot(np.r_[0, x], np.r_[0, y], color=ACCENT, lw=2)
    ax.plot([0, len(c1)], [0, 100], color=GREY, lw=0.8, ls=":")
    k = int(np.searchsorted(y, 73.0) + 1)          # số kho nhỏ nhất chiếm ≥ 73% số SO
    ax.plot([k], [y[k - 1]], "o", color=ACCENT, ms=6, mec="white", mew=1.5)
    ax.text(k + 6, y[k - 1] - 14, f"{k} kho chiếm\n{vn(y[k - 1], 1)}% số SO", fontsize=8.8)
    ax.set_xlim(0, len(c1)); ax.set_ylim(0, 103)
    ax.set_xlabel(f"Số kho có SO (xếp giảm dần, {len(c1)} kho)"); ax.set_ylabel("% lũy kế số SO")
    ax.set_title("(b) Mức độ tập trung", loc="left")
    fig.savefig(OUT / "h2_3.png", bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    print("Hình 2.3: SO cần theo dõi", c.sum(), "| kho có SO", len(c1), "/", len(c), f"| {k} kho = {y[k - 1]:.2f}%",
          "| max/kho", c.max(), "| 'Đã gửi đơn':", gui.sum(), "SO ở", len(gui), "kho, max", gui.max())
    return c, k, y


def main():
    # Chọn hình cần vẽ: python hinh_chuong_1_2.py h1_1 h2_3  (không tham số = vẽ cả bốn hình và in số liệu)
    chon = set(sys.argv[1:]) or {"h1_1", "h2_1", "h2_2", "h2_3", "so_lieu"}
    h = pd.read_csv(PROC / "dau_don.csv", parse_dates=["ngay_tao", "ngay_giao", "ngay_dong"])
    d = pd.read_csv(PROC / "chi_tiet_don.csv")
    t = pd.read_csv(PROC / "bang_ke_cx.csv")
    pc = pd.read_csv(PROC / "process_compare_tong_hop.csv")
    if "h1_1" in chon:
        hinh_1_1()
    if "h2_1" in chon:
        hinh_2_1()
    if "h2_2" in chon:
        hinh_2_2(h, d)
    if "h2_3" in chon:
        hinh_2_3()
    if "so_lieu" not in chon:
        return
    c = pc["Chưa gửi/Hủy bởi DDKD"].sort_values(ascending=False).to_numpy()
    k = int(round(0.2 * len(c)))
    y = np.cumsum(c) / c.sum() * 100

    # ---- Số liệu dùng trong văn bản (đối chiếu QUY_UOC mục 5) ----
    print("Đơn", len(h), "| dòng chi tiết", len(d), "| dòng bảng kê", len(t), "| SKU", d.ma_sp.nunique(),
          "| cửa hàng", h.ma_ch.nunique(), "| NPP", h.ma_npp.nunique())
    print("Ngày tạo", h.ngay_tao.min(), "→", h.ngay_tao.max())
    print("Trạng thái", h.trang_thai.value_counts().to_dict())
    print("Giá trị đơn: trung vị", h.tong_tien.median(), "TB", round(h.tong_tien.mean()), "P90",
          h.tong_tien.quantile(.9), "max", h.tong_tien.max())
    n = d.groupby("ma_don").size()
    print("Dòng/đơn TB", round(n.mean(), 2), "trung vị", n.median(), "≤3 dòng", round((n <= 3).mean(), 4), "max", n.max())
    print("NVBH", h.ma_nvbh.nunique(), "NVGH", h.nvgh.nunique(), "CX (đầu đơn)", h.ma_cx.nunique())
    print("Nguồn đơn", h.nguon_don.value_counts().to_dict(), "| loại đơn", h.loai_don.value_counts().to_dict())
    print("Tháng", h.ngay_tao.dt.to_period("M").value_counts().sort_index().to_dict())
    hrs = ((h.ngay_giao - h.ngay_tao).dt.total_seconds() / 3600).dropna()
    print("Giờ tạo→giao: n", len(hrs), "trung vị", round(hrs.median(), 2), "P90", round(hrs.quantile(.9), 2),
          "≤24h", round((hrs <= 24).mean(), 4))
    cl = h.trang_thai == "Đã đóng"
    dd = (h.ngay_dong.dt.normalize() - h.ngay_tao.dt.normalize()).dt.days
    print("Đã đóng", cl.sum(), "đóng ≤ D+2", (dd[cl] <= 2).sum(), round((dd[cl] <= 2).mean(), 4))
    print("Đơn có CK", round((h.chiet_khau > 0).mean(), 4), "| dòng KM", (d.hang_km == "Y").sum(),
          round((d.hang_km == "Y").mean(), 4))
    print("Đã gửi đơn có CX", round(h[h.trang_thai == "Đã gửi đơn"].ma_cx.notna().mean(), 4))
    print("Process_Compare: kho", len(pc), "SO", pc.Total.sum(), "lệch", c.sum(), "kho có lệch", (c > 0).sum(),
          "trung vị/kho", np.median(c), "max", c.max(), f"top {k} kho = {y[k - 1]:.2f}%",
          "top10", round(c[:10].sum() / c.sum() * 100, 2), "ASM", pc["ASM RS"].nunique())
    print("Đã gửi đơn chưa xử lý (toàn bộ)", round(pc["Đã gửi đơn"].sum() / pc.Total.sum() * 100, 2), "%")


if __name__ == "__main__":
    main()
