"""Bước 6 – Bảng và hình kết quả cho Chương 4 (đọc kết quả thô của bước 05, không chạy lại bộ phát hiện).

Đầu vào (outputs/): ket_qua_lan_chay.csv, ket_qua_theo_ca.csv, duong_k.csv, do_nhay.csv, thoi_gian_quy_mo.csv,
tu_nhien_tong_hop.csv, tu_nhien_canh_bao_ngoai_nhan.csv; giả định kinh doanh trong config.yaml (kinh_doanh).
Đầu ra: outputs/bang_4_*.csv + bang_4_*.md (pipe-table, số kiểu Việt Nam) và bao_cao/figures/h4_*.png (200 dpi).

    python -W ignore 06_figures.py
"""
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Rectangle

from inject import LOI, TEN_LOI
from utils import ROOT, load_config

sys.stdout.reconfigure(encoding="utf-8")
OUT = ROOT / "outputs"
FIG = ROOT.parent / "bao_cao" / "figures"
PP = ["M1", "M2", "M3-IF", "M3-LOF", "M5", "M4"]
TEN_PP = {"M1": "M1 – Quy tắc", "M2": "M2 – Robust z", "M3-IF": "M3 – IF", "M3-LOF": "M3 – LOF",
          "M5": "M5 – So khớp", "M4": "M4 – Kết hợp"}
NHAN = "#1F5AA6"                                            # màu nhấn duy nhất: M4
KIEU = {  # (màu, kiểu nét, ký hiệu, độ dày)
    "M1": ("#000000", "-", "o", 1.3), "M2": ("#555555", "--", "s", 1.2), "M3-IF": ("#8C8C8C", ":", "^", 1.4),
    "M3-LOF": ("#555555", "-.", "v", 1.2), "M5": ("#A6A6A6", "--", "D", 1.2), "M4": (NHAN, "-", "o", 2.4)}
TY_LE = {"0.01": "1%", "0.03": "3%", "0.05": "5%"}

plt.rcParams.update({
    "font.family": "Times New Roman", "font.size": 10, "axes.titlesize": 10.5, "axes.labelsize": 10,
    "xtick.labelsize": 10, "ytick.labelsize": 10, "legend.fontsize": 10, "axes.edgecolor": "#444444",
    "axes.linewidth": 0.7, "axes.spines.top": False, "axes.spines.right": False, "grid.color": "#DDDDDD",
    "grid.linewidth": 0.6, "savefig.dpi": 200, "savefig.bbox": "tight", "savefig.facecolor": "white",
    "axes.formatter.use_locale": False})


# ======================================================================= định dạng số kiểu Việt Nam
def vn(x, nd=2):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "–"
    s = f"{x:,.{nd}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def vn_sd(m, s, nd=2):
    return f"{vn(m, nd)} ± {vn(s, nd)}"


def _fmt_truc(ax, nd=1, truc="y"):
    if truc == "y" and nd == 1:
        ax.set_yticks(np.arange(0, 1.01, 0.2))
    f = matplotlib.ticker.FuncFormatter(lambda v, _: vn(v, nd))
    (ax.yaxis if truc == "y" else ax.xaxis).set_major_formatter(f)


def ghi_bang(ten, df, md_df=None, tieu_de=""):
    """Lưu CSV (số thô) và Markdown (md_df đã định dạng; mặc định = df)."""
    df.to_csv(OUT / f"{ten}.csv", index=False, encoding="utf-8-sig")
    m = md_df if md_df is not None else df
    cols = [str(c) for c in m.columns]
    dong = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    dong += ["| " + " | ".join(str(v) for v in r) + " |" for r in m.itertuples(index=False)]
    txt = (tieu_de + "\n\n" if tieu_de else "") + "\n".join(dong) + "\n"
    (OUT / f"{ten}.md").write_text(txt, encoding="utf-8")
    return txt


# ======================================================================= đọc dữ liệu
def doc():
    kq = pd.read_csv(OUT / "ket_qua_lan_chay.csv", dtype={"tham_so": str})
    ca = pd.read_csv(OUT / "ket_qua_theo_ca.csv", dtype={"tham_so": str})
    return kq, ca


# ======================================================================= bảng 4.1–4.2: tổng thể theo tỷ lệ
COT_TT = [("precision", "Precision"), ("recall", "Recall"), ("f1", "F1"), ("pr_auc", "PR-AUC"),
          ("n_canh_bao", "Số cảnh báo"), ("fp_H1", "Báo nhầm H1"), ("fp_H2", "Báo nhầm H2")]


def bang_tong_the(kq):
    a = kq[kq.kich_ban == "A"]
    g = a.groupby(["tham_so", "phuong_phap"])
    tb, sd = g[[c for c, _ in COT_TT]].mean(), g[[c for c, _ in COT_TT]].std()
    rows = []
    for (ts, pp), r in tb.iterrows():
        row = dict(ty_le=ts, phuong_phap=pp)
        for c, _ in COT_TT:
            row[f"{c}_tb"], row[f"{c}_sd"] = r[c], sd.loc[(ts, pp), c]
        rows.append(row)
    df = pd.DataFrame(rows)
    df["_o"] = df.phuong_phap.map(PP.index)
    df = df.sort_values(["ty_le", "_o"]).drop(columns="_o")
    # MD 4.1: chi tiết ở tỷ lệ 3%
    d3 = df[df.ty_le == "0.03"]
    md = pd.DataFrame({"Phương pháp": d3.phuong_phap.map(TEN_PP)})
    for c, ten in COT_TT:
        nd = 1 if c == "n_canh_bao" else 2
        md[ten] = [vn_sd(m, s, nd) for m, s in zip(d3[f"{c}_tb"], d3[f"{c}_sd"])]
    t1 = ghi_bang("bang_4_1_tong_the", df, md, "Bảng 4.1. So sánh tổng thể các phương pháp – kịch bản A, tỷ lệ 3% "
                                               "(trung bình ± độ lệch chuẩn, 15 seed)")
    # MD 4.2: P/R/F1 theo tỷ lệ
    md2 = pd.DataFrame({"Phương pháp": [TEN_PP[p] for p in PP]})
    for ts, nh in TY_LE.items():
        x = df[df.ty_le == ts].set_index("phuong_phap").reindex(PP)
        for c, ten in (("precision", "P"), ("recall", "R"), ("f1", "F1")):
            md2[f"{ten} {nh}"] = [vn(v) for v in x[f"{c}_tb"]]
    t2 = ghi_bang("bang_4_2_theo_ty_le", df[["ty_le", "phuong_phap", "precision_tb", "recall_tb", "f1_tb",
                                            "pr_auc_tb", "n_canh_bao_tb"]], md2,
                  "Bảng 4.2. Precision (P), Recall (R), F1 theo tỷ lệ sai lệch – kịch bản A (trung bình 15 seed)")
    return df, t1 + "\n" + t2


# ======================================================================= bảng 4.3–4.4: theo loại lỗi (kịch bản B)
def bang_theo_loai(kq, ca):
    b = kq[kq.kich_ban == "B"].copy()
    b["recall_loai"] = [r[f"R_{r.tham_so}"] for _, r in b.iterrows()]
    g = b.groupby(["tham_so", "phuong_phap"]).recall_loai
    df = pd.concat([g.mean().rename("recall_tb"), g.std().rename("recall_sd")], axis=1).reset_index()
    df = df.rename(columns={"tham_so": "loai_loi"})
    piv = df.pivot(index="loai_loi", columns="phuong_phap", values="recall_tb").reindex(index=LOI, columns=PP)
    md = pd.DataFrame({"Loại sai lệch": [f"{e} – {TEN_LOI[e]}" for e in LOI]})
    for p in PP:
        md[TEN_PP[p]] = [vn(v) for v in piv[p]]
    tb = piv.mean()
    md.loc[len(md)] = ["Trung bình 10 loại"] + [vn(tb[p]) for p in PP]
    t3 = ghi_bang("bang_4_3_recall_theo_loai", df, md,
                  "Bảng 4.3. Recall theo loại sai lệch – kịch bản B (trung bình 10 seed × 50 ca/loại)")

    # dễ/khó
    c = ca[(ca.kich_ban == "B") & (ca.la_loi == 1)]
    g = c.groupby(["loai_loi", "muc_do", "phuong_phap", "seed"]).phat_hien.mean().groupby(
        ["loai_loi", "muc_do", "phuong_phap"])
    dk = pd.concat([g.mean().rename("recall_tb"), g.std().rename("recall_sd")], axis=1).reset_index()
    md2 = pd.DataFrame({"Loại": LOI})
    for p in PP:
        x = dk[dk.phuong_phap == p].pivot(index="loai_loi", columns="muc_do", values="recall_tb").reindex(LOI)
        md2[TEN_PP[p]] = [f"{vn(a)} / {vn(k)}" for a, k in zip(x["de"], x["kho"])]
    tong = c.groupby(["muc_do", "phuong_phap"]).phat_hien.mean().unstack(0).reindex(PP)
    md2.loc[len(md2)] = ["Tất cả"] + [f"{vn(tong.loc[p, 'de'])} / {vn(tong.loc[p, 'kho'])}" for p in PP]
    t4 = ghi_bang("bang_4_4_recall_de_kho", dk, md2,
                  "Bảng 4.4. Recall theo biến thể dễ / khó – kịch bản B (trung bình 10 seed, 25 ca mỗi biến thể)")
    return piv, dk, t3 + "\n" + t4


# ======================================================================= bảng 4.5: Precision@k, Recall@k
def bang_k(kq, cfg):
    a = kq[kq.kich_ban == "A"]
    ks = cfg["kinh_doanh"]["k_ds"]
    cot = [f"P@{k}" for k in ks] + [f"R@{k}" for k in ks]
    g = a.groupby(["tham_so", "phuong_phap"])[cot]
    df = g.mean().add_suffix("_tb").join(g.std().add_suffix("_sd")).reset_index()
    n_loi = a[a.phuong_phap == "M4"].groupby("tham_so").n_duong.mean()
    df["so_sai_lech_tb"] = df.tham_so.map(n_loi)
    d3 = df[df.tham_so == "0.03"].set_index("phuong_phap").reindex(PP)
    md = pd.DataFrame({"Phương pháp": [TEN_PP[p] for p in PP]})
    for c in cot:
        md[c] = [vn(v) for v in d3[f"{c}_tb"]]
    t = ghi_bang("bang_4_5_precision_recall_at_k", df, md,
                 f"Bảng 4.5. Precision@k và Recall@k – kịch bản A, tỷ lệ 3% (≈ {vn(n_loi['0.03'], 0)} đơn sai lệch/"
                 "lần chạy; trung bình 15 seed)")
    # k = k_chinh theo tỷ lệ
    k0 = cfg["kinh_doanh"]["k_chinh"]
    md2 = pd.DataFrame({"Phương pháp": [TEN_PP[p] for p in PP]})
    for ts, nh in TY_LE.items():
        x = df[df.tham_so == ts].set_index("phuong_phap").reindex(PP)
        md2[f"P@{k0} ({nh})"] = [vn(v) for v in x[f"P@{k0}_tb"]]
        md2[f"R@{k0} ({nh})"] = [vn(v) for v in x[f"R@{k0}_tb"]]
    t2 = ghi_bang("bang_4_5b_k_chinh_theo_ty_le", df, md2,
                  f"Bảng 4.5b. Precision@{k0} và Recall@{k0} theo tỷ lệ sai lệch – kịch bản A (trung bình 15 seed)")
    return df, t + "\n" + t2


# ======================================================================= bảng 4.6: độ nhạy
def bang_do_nhay():
    dn = pd.read_csv(OUT / "do_nhay.csv")
    cot = ["precision", "recall", "f1", "pr_auc", "fp_H1", "n_canh_bao"]
    df = dn.groupby(["tham_so_do_nhay", "phuong_phap", "gia_tri"])[cot].mean().reset_index()
    ten_ts = {"nguong_z": "Ngưỡng |z| (M2)", "contamination": "Contamination (M3)",
              "nguong_tang2": "Ngưỡng tầng 2 (M4)"}
    md = df.copy()
    md["Tham số"] = md.tham_so_do_nhay.map(ten_ts)
    md["Giá trị"] = [("chỉ tầng 1" if (t == "nguong_tang2" and v > 1) else vn(v, 3 if v in (0.995, 0.999) else
                      (1 if t == "nguong_z" else 2))) for t, v in zip(md.tham_so_do_nhay, md.gia_tri)]
    md["Phương pháp"] = md.phuong_phap.map(TEN_PP)
    for c, ten in (("precision", "Precision"), ("recall", "Recall"), ("f1", "F1"), ("pr_auc", "PR-AUC"),
                   ("fp_H1", "Báo nhầm H1")):
        md[ten] = [vn(v) for v in md[c]]
    md["Số cảnh báo"] = [vn(v, 1) for v in md.n_canh_bao]
    md = md[["Tham số", "Giá trị", "Phương pháp", "Precision", "Recall", "F1", "PR-AUC", "Báo nhầm H1",
             "Số cảnh báo"]]
    t = ghi_bang("bang_4_6_do_nhay", df, md,
                 "Bảng 4.6. Độ nhạy theo tham số – kịch bản A, tỷ lệ 3%, seed 6–15 (trung bình 10 lần chạy)")
    return df, t


# ======================================================================= bảng 4.7: thời gian
def bang_thoi_gian(kq):
    tg = pd.read_csv(OUT / "thoi_gian_quy_mo.csv")
    med = tg.groupby(["quy_mo", "phuong_phap"], sort=False).agg(so_dong=("so_dong", "first"),
                                                                 so_don=("so_don", "first"),
                                                                 giay=("giay", "median")).reset_index()
    piv = med.pivot(index="phuong_phap", columns="quy_mo", values="giay")
    thu_tu = PP + ["Toàn bộ (M1–M5 + M4)"]
    piv = piv.reindex(thu_tu)
    qm = med.drop_duplicates("quy_mo").set_index("quy_mo")
    md = pd.DataFrame({"Phương pháp": [TEN_PP.get(p, p) for p in thu_tu]})
    for q in piv.columns:
        md[f"{vn(qm.so_dong[q], 0)} dòng ({vn(qm.so_don[q], 0)} đơn)"] = [vn(v, 2) for v in piv[q]]
    t = ghi_bang("bang_4_7_thoi_gian", med, md,
                 "Bảng 4.7. Thời gian chạy theo quy mô dữ liệu (giây, trung vị 3 lần đo; M4 chỉ tính phần gộp)")
    tb = kq[kq.kich_ban == "A"].groupby("phuong_phap").thoi_gian_s.mean().reindex(PP)
    return med, tb, t


# ======================================================================= bảng 4.8–4.9: lỗi tự nhiên
def bang_tu_nhien():
    tn = pd.read_csv(OUT / "tu_nhien_tong_hop.csv")
    tn["_o"] = tn.phuong_phap.map(PP.index)
    tn = tn.sort_values("_o").drop(columns="_o")
    md = pd.DataFrame({"Phương pháp": tn.phuong_phap.map(TEN_PP), "Số đơn cảnh báo": tn.so_canh_bao,
                       "Bắt trong 97 đơn đã biết": [f"{v} ({vn(v / 97 * 100, 0)}%)" for v in tn.bat_97],
                       "E1 / E2 / E6 / E10": [f"{a} · {b} · {c} · {d}" for a, b, c, d in
                                              zip(tn.bat_E1, tn.bat_E2, tn.bat_E6, tn.bat_E10)],
                       "Bắt trong 45 đơn lặp": [f"{v} ({vn(v / 45 * 100, 0)}%)" for v in tn.bat_45_lap],
                       "Cảnh báo ngoài 136 đơn có nhãn": tn.ngoai_nhan})
    t = ghi_bang("bang_4_8_loi_tu_nhien", tn, md,
                 "Bảng 4.8. Kết quả trên dữ liệu nền (2.164 đơn, chưa chèn sai lệch): 97 đơn thuộc 33 sai lệch đã "
                 "biết và 45 đơn lặp")
    w = pd.read_csv(OUT / "tu_nhien_canh_bao_ngoai_nhan.csv")
    x = w.assign(pp=w.phuong_phap.str.split(",")).explode("pp")
    piv = pd.crosstab(x.nhom, x.pp).reindex(columns=PP, fill_value=0)
    piv["Số đơn (gộp)"] = w.groupby("nhom").size()
    piv = piv.sort_values("Số đơn (gộp)", ascending=False)
    md2 = piv.reset_index().rename(columns={"nhom": "Nhóm nghi vấn", **TEN_PP})
    md2.loc[len(md2)] = ["Tổng"] + [int(piv[c].sum()) for c in piv.columns]
    t2 = ghi_bang("bang_4_9_canh_bao_ngoai_nhan", piv.reset_index(), md2,
                  "Bảng 4.9. Đơn bị cảnh báo ngoài tập nhãn tự nhiên theo nhóm nghi vấn (số đơn; một đơn có thể "
                  "bị nhiều phương pháp cảnh báo)")
    return tn, w, piv, t + "\n" + t2


# ======================================================================= bảng 4.10: hiệu quả kinh doanh
def bang_kinh_doanh(kq, cfg):
    kd = cfg["kinh_doanh"]
    h = pd.read_csv(cfg["paths"]["processed"] / "dau_don.csv", parse_dates=["ngay_tao"])
    so_ngay = (h.ngay_tao.max() - h.ngay_tao.min()).total_seconds() / 86400
    n_thang = len(h) / (so_ngay / kd["so_ngay_thang"])           # số đơn/tháng/NPP
    a = kq[(kq.kich_ban == "A") & (kq.phuong_phap == "M4")]
    rows = []
    for ts, g in a.groupby("tham_so"):
        ty_le_cb = (g.n_canh_bao / g.n_don).mean()
        recall = g.recall.mean()
        for ten, p in kd["kich_ban"].items():
            N = n_thang
            A = ty_le_cb * N
            gio_tc, gio_m4 = N * p["t_d"] / 60, A * p["t_c"] / 60
            so_loi = float(ts) * N
            rows.append(dict(ty_le_loi=ts, kich_ban=ten, t_d=p["t_d"], t_c=p["t_c"], don_thang_npp=N,
                             ty_le_canh_bao=ty_le_cb, canh_bao_thang_npp=A, gio_thu_cong_npp=gio_tc,
                             gio_m4_npp=gio_m4, tiet_kiem_npp=gio_tc - gio_m4,
                             ty_le_tiet_kiem=(gio_tc - gio_m4) / gio_tc,
                             gio_thu_cong_273=gio_tc * kd["so_kho"], gio_m4_273=gio_m4 * kd["so_kho"],
                             tiet_kiem_273=(gio_tc - gio_m4) * kd["so_kho"],
                             nhan_su_tuong_duong_273=(gio_tc - gio_m4) * kd["so_kho"] / kd["gio_cong_thang"],
                             recall_m4=recall, sai_lech_thang_npp=so_loi, bo_sot_thang_npp=(1 - recall) * so_loi,
                             bo_sot_thang_273=(1 - recall) * so_loi * kd["so_kho"]))
    df = pd.DataFrame(rows)
    ten_kb = {"thap": "Thấp", "trung_binh": "Trung bình", "cao": "Cao"}
    d = df[df.ty_le_loi == str(kd["ty_le_loi_co_so"])]
    md = pd.DataFrame({
        "Kịch bản": [f"{ten_kb[k]} (t_d = {vn(a_, 1)}; t_c = {vn(b_, 0)})" for k, a_, b_ in zip(d.kich_ban, d.t_d, d.t_c)],
        "Thủ công toàn bộ (giờ/tháng/NPP)": [vn(v, 1) for v in d.gio_thu_cong_npp],
        "Theo cảnh báo M4 (giờ/tháng/NPP)": [vn(v, 1) for v in d.gio_m4_npp],
        "ΔT/NPP (giờ/tháng)": [vn(v, 1) for v in d.tiet_kiem_npp],
        "Tỷ lệ tiết kiệm": [vn(v * 100, 0) + "%" for v in d.ty_le_tiet_kiem],
        "ΔT 273 kho (giờ/tháng)": [vn(v, 0) for v in d.tiet_kiem_273],
        "Nhân sự tương đương": [vn(v, 1) for v in d.nhan_su_tuong_duong_273],
        "Sai lệch bỏ sót (đơn/tháng, 273 kho)": [vn(v, 0) for v in d.bo_sot_thang_273]})
    t = ghi_bang("bang_4_10_kinh_doanh", df, md,
                 f"Bảng 4.10. Ước lượng giờ công kiểm tra theo ba kịch bản (tỷ lệ sai lệch "
                 f"{vn(kd['ty_le_loi_co_so'] * 100, 0)}%, {vn(d.don_thang_npp.iat[0], 0)} đơn/tháng/NPP, "
                 f"{kd['so_kho']} kho)")
    return df, dict(so_ngay=so_ngay, n_thang=n_thang), t


# ======================================================================= HÌNH
def _luu(fig, ten):
    fig.savefig(FIG / ten)
    plt.close(fig)
    print("  ", FIG / ten)


def hinh_4_1(piv):
    fig, ax = plt.subplots(figsize=(6.0, 4.4))
    M = piv.to_numpy(dtype=float)
    ax.imshow(M, cmap="Greys", vmin=0, vmax=1.15, aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            v = M[i, j]
            ax.text(j, i, vn(v), ha="center", va="center", fontsize=10,
                    color="white" if v > 0.62 else "black", fontweight="bold" if PP[j] == "M4" else "normal")
    ax.set_xticks(range(len(PP)), [TEN_PP[p].replace(" – ", "\n") for p in PP])
    ax.set_yticks(range(len(LOI)), [f"{e} {TEN_LOI[e]}" for e in LOI])
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    j = PP.index("M4")
    ax.add_patch(Rectangle((j - .5, -.5), 1, len(LOI), fill=False, ec=NHAN, lw=2.4, clip_on=False))
    ax.xaxis.tick_top()
    _luu(fig, "h4_1.png")


def hinh_4_2(tt):
    fig, axs = plt.subplots(1, 3, figsize=(6.0, 2.7), sharey=True)
    x = [1, 3, 5]
    for ax, (c, ten) in zip(axs, (("precision", "Precision"), ("recall", "Recall"), ("f1", "F1"))):
        for p in PP:
            col, ls, mk, lw = KIEU[p]
            y = tt[tt.phuong_phap == p].set_index("ty_le").reindex(list(TY_LE))[f"{c}_tb"]
            ax.plot(x, y, color=col, ls=ls, marker=mk, lw=lw, ms=5 if p != "M4" else 6, label=TEN_PP[p],
                    zorder=3 if p == "M4" else 2)
        ax.set_title(ten)
        ax.set_xticks(x, ["1%", "3%", "5%"])
        ax.set_xlabel("Tỷ lệ sai lệch")
        ax.set_ylim(0, 1.03)
        ax.grid(axis="y")
        _fmt_truc(ax, 1)
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.13))
    fig.tight_layout()
    _luu(fig, "h4_2.png")


def hinh_4_3(cfg):
    dk = pd.read_csv(OUT / "duong_k.csv")
    d = dk[dk.tham_so == 0.03].groupby(["phuong_phap", "k"])[["precision_k", "recall_k", "tp_k"]].mean().reset_index()
    kq = pd.read_csv(OUT / "ket_qua_lan_chay.csv", dtype={"tham_so": str})
    n_loi = kq[(kq.kich_ban == "A") & (kq.tham_so == "0.03") & (kq.phuong_phap == "M4")].n_duong.mean()
    k0 = cfg["kinh_doanh"]["k_chinh"]
    fig, axs = plt.subplots(1, 2, figsize=(6.0, 2.9), sharex=True)
    kk = np.arange(1, d.k.max() + 1)
    axs[0].plot(kk, np.minimum(1, n_loi / kk), color="#BBBBBB", lw=1, ls=(0, (1, 1.5)), label="Giới hạn lý tưởng")
    axs[1].plot(kk, np.minimum(1, kk / n_loi), color="#BBBBBB", lw=1, ls=(0, (1, 1.5)))
    for p in PP:
        col, ls, _, lw = KIEU[p]
        x = d[d.phuong_phap == p]
        axs[0].plot(x.k, x.precision_k, color=col, ls=ls, lw=lw, label=TEN_PP[p], zorder=3 if p == "M4" else 2)
        axs[1].plot(x.k, x.recall_k, color=col, ls=ls, lw=lw, zorder=3 if p == "M4" else 2)
    for ax, ten in zip(axs, ("Precision@k", "Recall@k")):
        ax.axvline(k0, color="#444444", lw=0.8, ls="--")
        ax.text(k0 + 4, 0.04, f"k = {k0}", fontsize=10)
        ax.set_title(ten)
        ax.set_xlabel("k (số đơn kiểm tra theo thứ tự xếp hạng)")
        ax.set_ylim(0, 1.03)
        ax.set_xlim(0, d.k.max())
        ax.grid(axis="y")
        _fmt_truc(ax, 1)
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, -0.16))
    fig.tight_layout()
    _luu(fig, "h4_3.png")


def hinh_4_4(dn):
    fig, axs = plt.subplots(1, 3, figsize=(6.0, 2.8), sharey=True)
    kieu_cs = {"precision": ("#000000", "--", "s"), "recall": ("#8C8C8C", ":", "^"), "f1": ("#000000", "-", "o")}
    ten_cs = {"precision": "Precision", "recall": "Recall", "f1": "F1"}
    # (a) M2 theo ngưỡng z
    x = dn[(dn.tham_so_do_nhay == "nguong_z")].sort_values("gia_tri")
    for c, (col, ls, mk) in kieu_cs.items():
        axs[0].plot(x.gia_tri, x[c], color=col, ls=ls, marker=mk, ms=4.5, lw=1.2, label=f"{ten_cs[c]} (a), (c)" if c != "f1" else "F1 M2 (a)")
    axs[0].set_title("(a) M2 – ngưỡng |z|")
    axs[0].set_xlabel("Ngưỡng |z|")
    axs[0].set_xticks([2.5, 3, 3.5, 4, 5])
    _fmt_truc(axs[0], 1, "x")
    # (b) contamination: F1 IF, LOF, M4
    for p in ("M3-IF", "M3-LOF", "M4"):
        col, ls, mk, lw = KIEU[p]
        x = dn[(dn.tham_so_do_nhay == "contamination") & (dn.phuong_phap == p)].sort_values("gia_tri")
        axs[1].plot(range(len(x)), x.f1, color=col, ls=ls, marker=mk, ms=4.5, lw=lw, label=f"F1 {TEN_PP[p]}")
        xt = [vn(v, 2) for v in x.gia_tri]
    axs[1].set_xticks(range(len(xt)), xt)
    axs[1].set_title("(b) M3 – contamination")
    axs[1].set_xlabel("Contamination")
    # (c) M4 ngưỡng tầng 2
    x = dn[dn.tham_so_do_nhay == "nguong_tang2"].sort_values("gia_tri")
    nh = [("Tầng 1" if v > 1 else vn(v, 3).rstrip("0").rstrip(",")) for v in x.gia_tri]
    for c, (col, ls, mk) in kieu_cs.items():
        axs[2].plot(range(len(x)), x[c], color=NHAN if c == "f1" else col, ls=ls, marker=mk, ms=4.5,
                    lw=2.4 if c == "f1" else 1.2)
    axs[2].set_xticks(range(len(nh)), nh, rotation=35)
    axs[2].set_title("(c) M4 – ngưỡng tầng 2")
    axs[2].set_xlabel("Ngưỡng điểm gộp")
    for ax in axs:
        ax.set_ylim(0, 1.03)
        ax.grid(axis="y")
        _fmt_truc(ax, 1)
    h1, l1 = axs[0].get_legend_handles_labels()
    h2, l2 = axs[1].get_legend_handles_labels()
    fig.legend(h1 + h2, l1 + l2, loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.2))
    fig.tight_layout()
    _luu(fig, "h4_4.png")


def hinh_4_5(kd, cfg):
    d = kd[kd.ty_le_loi == str(cfg["kinh_doanh"]["ty_le_loi_co_so"])].set_index("kich_ban")
    ten = {"thap": "Thấp", "trung_binh": "Trung bình", "cao": "Cao"}
    thu_tu = ["thap", "trung_binh", "cao"]
    fig, ax = plt.subplots(figsize=(6.0, 3.0))
    x = np.arange(3)
    w = 0.36
    b1 = ax.bar(x - w / 2 - 0.01, d.loc[thu_tu, "gio_thu_cong_273"], w, color="#9A9A9A",
                label="Kiểm tra thủ công toàn bộ đơn")
    b2 = ax.bar(x + w / 2 + 0.01, d.loc[thu_tu, "gio_m4_273"], w, color=NHAN, label="Kiểm tra theo cảnh báo M4")
    for bars in (b1, b2):
        for r in bars:
            ax.text(r.get_x() + r.get_width() / 2, r.get_height(), vn(r.get_height(), 0), ha="center",
                    va="bottom", fontsize=10)
    ax.set_xticks(x, [f"{ten[k]}\nt_d = {vn(d.t_d[k], 1)} phút/đơn\nt_c = {vn(d.t_c[k], 0)} phút/cảnh báo"
                      for k in thu_tu])
    ax.set_ylabel("Giờ công/tháng (273 kho)")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: vn(v, 0)))
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper left")
    ax.set_ylim(0, d.gio_thu_cong_273.max() * 1.15)
    _luu(fig, "h4_5.png")


def main():
    cfg = load_config()
    FIG.mkdir(exist_ok=True)
    kq, ca = doc()
    tt, t12 = bang_tong_the(kq)
    piv, dk, t34 = bang_theo_loai(kq, ca)
    bk, t5 = bang_k(kq, cfg)
    dn, t6 = bang_do_nhay()
    tg, tg_tb, t7 = bang_thoi_gian(kq)
    tn, w, ngoai, t89 = bang_tu_nhien()
    kd, info, t10 = bang_kinh_doanh(kq, cfg)
    print("\n\n".join([t12, t34, t5, t6, t7, t89, t10]))
    print(f"\nKỳ dữ liệu: {info['so_ngay']:.1f} ngày; {info['n_thang']:.1f} đơn/tháng/NPP")
    print("Thời gian TB/lần chạy (≈ 2.200 đơn):", tg_tb.round(3).to_dict())
    print("\nHình:")
    hinh_4_1(piv)
    hinh_4_2(tt)
    hinh_4_3(cfg)
    hinh_4_4(dn)
    hinh_4_5(kd, cfg)


if __name__ == "__main__":
    main()
