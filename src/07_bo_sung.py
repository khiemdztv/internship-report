"""Bước 7 – Số liệu bổ sung theo góp ý phản biện (KHÔNG thay đổi mô hình, tham số đã chốt).

Chỉ tính thêm và báo cáo; mọi tham số lấy từ config.yaml như bước 05. Kết quả ghi vào outputs/bo_sung/:
    m1_bang41_sd.csv           Bảng 4.1 có độ lệch chuẩn (A 3%, seed 6–20) + số seed M4 > M1 theo F1
    m2_k_theo_ngay.csv         P@50/R@50 của M4, M1 ở 3 tỷ lệ; quy đổi k và cảnh báo theo ngày/NPP/NVTK
    m3_ty_le_canh_bao.csv      tỷ lệ cảnh báo vận hành (dữ liệu nền; A 1/3/5% tính trên MỌI đơn)
    m4_gio_cong.csv            công thức (3.6) với tỷ lệ cảnh báo vận hành, 80 NPP và 273 kho
    m5_recall_trong_so.csv     recall có trọng số theo tần suất sai lệch thật
    m6_do_nhay_6_20.csv        độ nhạy tham số trên A 3% seed 6–20 (so với seed 6–15 cũ)
    m7_tang2.csv, m7_thu_hang.csv, m7_hau_kiem.csv   hạn ngạch tầng 2, thứ hạng, phân tích hậu kiểm
    m8_process_compare.csv     Process_Compare: phạm vi, thời điểm làm mới, mức tập trung theo kho
    bang_tu_dong.md            mọi bảng trên ở dạng Markdown (số kiểu Việt Nam)

    python -W ignore 07_bo_sung.py                  # ≈ 12 phút (160 lần chạy ≈ 9 phút + độ nhạy ≈ 2,3 phút)
    Mục 8 (theo kho, ước thời điểm tạo SO) cần file gốc Inter-K/Process_Compare và DanhSachDonHangBanTheoNpp.xlsx.
    python -W ignore 07_bo_sung.py --cache DIR      # lưu/đọc lại kết quả các lần chạy trong DIR
"""
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

import detect_ml as dm
from combine import chay_tat_ca, phat_hien_m4
from inject import LOI, chay, load_base
from metrics import _gop_e8, danh_gia, phat_hien_theo_ca
from rules import phat_hien_m1
from tham_chieu import tao_tham_chieu
from utils import ROOT, load_config

sys.stdout.reconfigure(encoding="utf-8")
OUT = ROOT / "outputs" / "bo_sung"
PP = ["M1", "M2", "M3-IF", "M3-LOF", "M5", "M4"]
TEN_PP = {"M1": "M1 – Quy tắc", "M2": "M2 – Robust z", "M3-IF": "M3 – IF", "M3-LOF": "M3 – LOF",
          "M5": "M5 – So khớp", "M4": "M4 – Kết hợp"}
TY_LE = {"0.01": "1%", "0.03": "3%", "0.05": "5%"}
SEED_DEV, SEED_DG = range(1, 6), range(6, 21)

# Giả định quy mô (bao_cao/01_chuong1.md): 12 nhóm, 33 lượt phân công NVTK, 80 NPP và chi nhánh; Nhóm 5: 7 NPP, 3 NVTK
SO_NPP_INTERK, SO_LUOT_NVTK, SO_NHOM = 80, 33, 12
# Trọng số tần suất sai lệch thật (Bảng 2.3 + 45 đơn lặp R19; sự cố triển khai: Issue 8 cặp E1, 18 SO E7)
TRONG_SO = {
    "Dữ liệu nền (151 đơn)": {"E10": 88, "E8": 45, "E1": 10, "E6": 7, "E2": 1},
    "Dữ liệu nền + sự cố triển khai (177)": {"E10": 88, "E8": 45, "E1": 10 + 8, "E6": 7, "E2": 1, "E7": 18},
}
MD = []


# ======================================================================= tiện ích
def vn(x, nd=2):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "–"
    s = f"{x:,.{nd}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def pct(x, nd=1):
    return vn(100 * x, nd) + "%"


def ghi(ten, df, md=None, tieu_de=""):
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / f"{ten}.csv", index=False, encoding="utf-8-sig")
    m = md if md is not None else df
    MD.append(f"### {tieu_de or ten}\n\n{m.to_markdown(index=False)}\n")
    print(f"\n== {tieu_de or ten}\n{m.to_string(index=False)}", flush=True)


def tang_va_s(kq_m4, kq_m1):
    """(tầng 1 bool, điểm gộp tầng 2 s) theo ma_don, suy ngược từ thang điểm M4 (combine.py)."""
    m4 = kq_m4.set_index("ma_don")
    m1 = kq_m1.set_index("ma_don").reindex(m4.index)
    t1 = m4.diem >= 2
    s = np.where(t1, m4.diem - 1 - m1.diem.fillna(0.0), m4.diem)
    return t1, pd.Series(s, index=m4.index)


def thu_hang(kq_pp, nhan, nat):
    """Thứ hạng (1 = đáng ngờ nhất) của mọi đơn được đánh giá – cùng quy tắc với metrics.theo_k."""
    g = _gop_e8(kq_pp[~kq_pp.ma_don.isin(nat)], nhan)
    g = g.sort_values(["diem", "ma_don"], ascending=[False, True]).reset_index(drop=True)
    return pd.Series(np.arange(1, len(g) + 1), index=g.ma_don.values)


# ======================================================================= các lần chạy (dùng lại cho mục 3, 7)
def bien_the_m4(kq, zgia):
    """Phân tích hậu kiểm (KHÔNG thay mô hình chính): đưa thêm đơn lên tầng 1 với mức nghiêm trọng 1.

    (a) M5 đánh dấu gần trùng (ly_do có 'TRUNG:'); (b) |z| đơn giá của M2 >= 10; (ab) cả hai.
    """
    m4, m1, m5 = (kq[kq.phuong_phap == p].set_index("ma_don") for p in ("M4", "M1", "M5"))
    t1, s = tang_va_s(m4.reset_index(), m1.reset_index())
    trung = m5.ly_do.reindex(m4.index).fillna("").str.contains("TRUNG:")
    z10 = zgia.reindex(m4.index).fillna(0.0) >= 10
    out = []
    for ten, them in (("M4+a", trung), ("M4+b", z10), ("M4+ab", trung | z10)):
        moi = them & ~t1
        diem = np.where(moi, 2.0 + s, m4.diem)
        out.append(pd.DataFrame({"ma_don": m4.index, "phuong_phap": ten, "diem": diem,
                                 "canh_bao": (m4.canh_bao | moi).to_numpy()}))
    return pd.concat(out, ignore_index=True)


def cac_lan_chay(base, cfg, tc, cache=None):
    f = Path(cache) / "lan_chay_07.pkl" if cache else None
    if f is not None and f.exists():
        with open(f, "rb") as fh:
            return pickle.load(fh)
    runs = [("A", ts, s) for ts in cfg["inject"]["ty_le"] for s in list(SEED_DEV) + list(SEED_DG)]
    runs += [("B", e, s) for e in LOI for s in range(1, cfg["inject"]["so_seed_b"] + 1)]
    kqs, t0 = {}, time.perf_counter()
    for i, (kb, ts, s) in enumerate(runs, 1):
        h, d, t, nhan = chay(base, cfg, kb, ts, s)
        kq = chay_tat_ca(h, d, t, tc)
        b = dm.z_dong(h, d, tc)
        zgia = b.groupby("ma_don").z_gia.apply(lambda z: z.abs().max())
        kq = pd.concat([kq, bien_the_m4(kq, zgia)], ignore_index=True)
        kqs[(kb, str(ts), s)] = dict(kq=kq.drop(columns="ly_do"), nhan=nhan, n_don=len(h))
        if i % 20 == 0:
            print(f"  {i}/{len(runs)} lần chạy, {time.perf_counter() - t0:.0f} giây", flush=True)
    if f is not None:
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "wb") as fh:
            pickle.dump(kqs, fh)
    return kqs


# ======================================================================= mục 1
def muc1(kq_csv):
    a = kq_csv[(kq_csv.kich_ban == "A") & (kq_csv.tham_so == "0.03")]
    cot = ["precision", "recall", "f1", "pr_auc", "P@50", "R@50"]
    g = a.groupby("phuong_phap")[cot]
    tb, sd = g.mean().reindex(PP), g.std().reindex(PP)
    df = tb.add_suffix("_tb").join(sd.add_suffix("_sd")).reset_index()
    md = pd.DataFrame({"Phương pháp": [TEN_PP[p] for p in PP]})
    ten = {"precision": "Precision", "recall": "Recall", "f1": "F1", "pr_auc": "PR-AUC", "P@50": "P@50",
           "R@50": "R@50"}
    for c in cot:
        md[ten[c]] = [f"{vn(tb.at[p, c])} ± {vn(sd.at[p, c])}" for p in PP]
    ghi("m1_bang41_sd", df, md, "Mục 1a. Bảng 4.1 – A 3%, seed 6–20 (trung bình ± độ lệch chuẩn, ddof = 1)")

    rows = []
    for ts in ("0.01", "0.03", "0.05"):
        x = kq_csv[(kq_csv.kich_ban == "A") & (kq_csv.tham_so == ts)].pivot(index="seed", columns="phuong_phap",
                                                                            values="f1")
        dlt = x.M4 - x.M1
        p = wilcoxon(x.M4, x.M1).pvalue if (dlt != 0).any() else np.nan
        rows.append(dict(ty_le=ts, so_seed=len(x), m4_hon=int((dlt > 0).sum()), bang=int((dlt == 0).sum()),
                         m4_kem=int((dlt < 0).sum()), chenh_tb=dlt.mean(), chenh_sd=dlt.std(), chenh_min=dlt.min(),
                         chenh_max=dlt.max(), p_wilcoxon=p))
    df = pd.DataFrame(rows)
    md = pd.DataFrame({"Tỷ lệ sai lệch": [TY_LE[t] for t in df.ty_le],
                       "Số seed M4 > M1 (F1)": [f"{a}/{n}" for a, n in zip(df.m4_hon, df.so_seed)],
                       "Số seed M4 < M1": df.m4_kem,
                       "Chênh lệch F1 (M4 − M1)": [f"{vn(m, 3)} ± {vn(s, 3)}" for m, s in zip(df.chenh_tb, df.chenh_sd)],
                       "Khoảng chênh lệch": [f"{vn(a, 3)} … {vn(b, 3)}" for a, b in zip(df.chenh_min, df.chenh_max)],
                       "p (Wilcoxon, hai phía)": [vn(p, 4) for p in df.p_wilcoxon]})
    ghi("m1_m4_hon_m1", df, md, "Mục 1b. Số seed (trong 15) M4 có F1 cao hơn M1")


# ======================================================================= mục 2–4
def ho_so_thoi_gian(base, cfg):
    h = base.header
    so_ngay = (h.ngay_tao.max() - h.ngay_tao.min()).total_seconds() / 86400
    ngay_thang = cfg["kinh_doanh"]["so_ngay_thang"]
    m3 = h.ngay_tao.between("2026-06-01", "2026-08-31 23:59:59")
    so_ngay_3t = 30 + 31 + 31
    thang = h.ngay_tao.dt.to_period("M").value_counts().sort_index()
    return dict(n=len(h), so_ngay=so_ngay, don_ngay=len(h) / so_ngay, don_thang=len(h) / so_ngay * ngay_thang,
                n_3t=int(m3.sum()), don_ngay_3t=m3.sum() / so_ngay_3t, don_thang_3t=m3.sum() / so_ngay_3t * ngay_thang,
                theo_thang=thang)


def muc3(base, tc, kqs):
    """Tỷ lệ cảnh báo vận hành: dữ liệu nền chưa chèn; và A 1/3/5% tính trên MỌI đơn (kể cả lỗi tự nhiên)."""
    nat = set(base.natural.ma_don)
    kq0 = chay_tat_ca(base.header, base.detail, base.trip, tc)
    rows = []
    for pp in ("M1", "M4"):
        g = kq0[kq0.phuong_phap == pp]
        cb = set(g.ma_don[g.canh_bao])
        rows.append(dict(du_lieu="Dữ liệu nền (chưa chèn)", seed="", phuong_phap=pp, n_don=len(g), n_cb=len(cb),
                         cb_tu_nhien=len(cb & nat), cb_chen=0, cb_khac=len(cb - nat), ty_le=len(cb) / len(g),
                         n_cb_danh_gia=np.nan, n_don_danh_gia=np.nan))
    for (kb, ts, s), r in kqs.items():
        if kb != "A" or s not in SEED_DG:
            continue
        nhan = r["nhan"]
        chen = set(nhan.ma_don[nhan.la_loi == 1]) | set(nhan.gia_tri_goc[nhan.loai_loi == "E8"].astype(str))
        for pp in ("M1", "M4"):
            g = r["kq"][r["kq"].phuong_phap == pp]
            cb = set(g.ma_don[g.canh_bao])
            dg = _gop_e8(g[~g.ma_don.isin(nat)], nhan)
            rows.append(dict(du_lieu=f"A {TY_LE[ts]}", seed=s, phuong_phap=pp, n_don=len(g), n_cb=len(cb),
                             cb_tu_nhien=len(cb & nat), cb_chen=len((cb - nat) & chen),
                             cb_khac=len(cb - nat - chen), ty_le=len(cb) / len(g),
                             n_cb_danh_gia=int(dg.canh_bao.sum()), n_don_danh_gia=len(dg)))
    df = pd.DataFrame(rows)
    # Ảnh dashboard: A 3% seed 1 (tập phát triển)
    r1 = kqs[("A", "0.03", 1)]
    g1 = r1["kq"][r1["kq"].phuong_phap == "M4"]
    s1 = dict(n_don=len(g1), n_cb=int(g1.canh_bao.sum()), n_t1=int((g1.diem >= 2).sum()),
              n_t2=int((g1.canh_bao & (g1.diem < 2)).sum()))
    tong = df.groupby(["du_lieu", "phuong_phap"], sort=False).agg(
        n_don=("n_don", "mean"), n_cb=("n_cb", "mean"), cb_tu_nhien=("cb_tu_nhien", "mean"),
        cb_chen=("cb_chen", "mean"), cb_khac=("cb_khac", "mean"), ty_le=("ty_le", "mean"),
        ty_le_sd=("ty_le", "std"), n_cb_dg=("n_cb_danh_gia", "mean"), n_don_dg=("n_don_danh_gia", "mean"))
    tong = tong.reset_index()
    tong["ty_le_danh_gia"] = tong.n_cb_dg / tong.n_don_dg
    md = pd.DataFrame({
        "Dữ liệu": tong.du_lieu, "PP": tong.phuong_phap, "Số đơn": [vn(v, 0) for v in tong.n_don],
        "Số cảnh báo": [vn(v, 1) for v in tong.n_cb], "– trên đơn lỗi tự nhiên": [vn(v, 1) for v in tong.cb_tu_nhien],
        "– trên đơn chèn sai lệch": [vn(v, 1) for v in tong.cb_chen], "– đơn khác": [vn(v, 1) for v in tong.cb_khac],
        "Tỷ lệ cảnh báo vận hành": [pct(v) for v in tong.ty_le],
        "Tỷ lệ trên tập đánh giá (cách cũ)": [pct(v) if v == v else "–" for v in tong.ty_le_danh_gia]})
    ghi("m3_ty_le_canh_bao", tong, md, "Mục 3. Tỷ lệ cảnh báo vận hành (A: trung bình seed 6–20, tính trên mọi đơn)")
    return tong, s1


def muc2(kq_csv, hs, ty_le_vh):
    a = kq_csv[(kq_csv.kich_ban == "A") & kq_csv.phuong_phap.isin(["M1", "M4"])]
    g = a.groupby(["tham_so", "phuong_phap"])[["P@50", "R@50", "n_duong", "n_canh_bao"]].mean().reset_index()
    md = pd.DataFrame({"Tỷ lệ": [TY_LE[t] for t in g.tham_so], "PP": g.phuong_phap,
                       "Số sai lệch/lần chạy": [vn(v, 1) for v in g.n_duong],
                       "P@50": [vn(v) for v in g["P@50"]], "R@50": [vn(v) for v in g["R@50"]]})
    ghi("m2_p50_r50", g, md, "Mục 2a. P@50, R@50 của M1 và M4 theo tỷ lệ (A, seed 6–20)")

    k = 50
    rows = []
    for nhan_n, dn in (("Toàn kỳ (26/02–09/09/2026)", hs["don_ngay"]), ("3 tháng 06–08/2026", hs["don_ngay_3t"])):
        for nhan_r, r in ty_le_vh.items():
            cb_ngay = r * dn
            rows.append(dict(co_so_don=nhan_n, don_ngay_npp=dn, ty_le=nhan_r, ty_le_cb=r, cb_ngay_npp=cb_ngay,
                             cb_ngay_luot_nvtk=cb_ngay * SO_NPP_INTERK / SO_LUOT_NVTK,
                             cb_ngay_nhom=cb_ngay * SO_NPP_INTERK / SO_NHOM,
                             phut_ngay_luot_nvtk=cb_ngay * SO_NPP_INTERK / SO_LUOT_NVTK * 3))
    df = pd.DataFrame(rows)
    md = pd.DataFrame({"Cơ sở số đơn": df.co_so_don, "Đơn/ngày/NPP": [vn(v, 1) for v in df.don_ngay_npp],
                       "Tỷ lệ cảnh báo M4": [f"{n} ({pct(v)})" for n, v in zip(df.ty_le, df.ty_le_cb)],
                       "Cảnh báo/ngày/NPP": [vn(v, 2) for v in df.cb_ngay_npp],
                       "Cảnh báo/ngày/lượt NVTK (≈ 2,4 NPP)": [vn(v, 1) for v in df.cb_ngay_luot_nvtk],
                       "Phút/ngày/lượt NVTK (3 phút/cảnh báo)": [vn(v, 0) for v in df.phut_ngay_luot_nvtk],
                       "Cảnh báo/ngày/nhóm (≈ 6,7 NPP)": [vn(v, 1) for v in df.cb_ngay_nhom]})
    ghi("m2_k_theo_ngay", df, md, "Mục 2b. Quy đổi cảnh báo theo ngày, NPP và NVTK")
    info = dict(k=k, k_ngay=k / hs["so_ngay"], k_thang=k / hs["so_ngay"] * 30.44, npp_luot=SO_NPP_INTERK / SO_LUOT_NVTK,
                npp_nhom=SO_NPP_INTERK / SO_NHOM)
    print(info)
    return info


def muc4(cfg, hs, ty_le_vh, recall_m4):
    kd = cfg["kinh_doanh"]
    ts = kd["ty_le_loi_co_so"]
    rows = []
    for nhan_n, N in (("Toàn kỳ", hs["don_thang"]), ("06–08/2026", hs["don_thang_3t"])):
        for nhan_r, r in ty_le_vh.items():
            for kb, p in kd["kich_ban"].items():
                A = r * N
                tc_, m4_ = N * p["t_d"] / 60, A * p["t_c"] / 60
                dT = tc_ - m4_
                bo_sot = (1 - recall_m4) * ts * N
                rows.append(dict(co_so_don=nhan_n, N=N, ty_le=nhan_r, ty_le_cb=r, kich_ban=kb, t_d=p["t_d"],
                                 t_c=p["t_c"], A=A, gio_thu_cong=tc_, gio_m4=m4_, dT_npp=dT, ty_le_tiet_kiem=dT / tc_,
                                 dT_80=dT * SO_NPP_INTERK, dT_273=dT * kd["so_kho"],
                                 nguoi_thang_80=dT * SO_NPP_INTERK / kd["gio_cong_thang"],
                                 bo_sot_npp=bo_sot, bo_sot_80=bo_sot * SO_NPP_INTERK, bo_sot_273=bo_sot * kd["so_kho"]))
    df = pd.DataFrame(rows)
    ten_kb = {"thap": "Thấp", "trung_binh": "Trung bình", "cao": "Cao"}
    md = pd.DataFrame({
        "Số đơn/tháng/NPP": [f"{c} ({vn(n, 0)})" for c, n in zip(df.co_so_don, df.N)],
        "Tỷ lệ cảnh báo": [f"{n} {pct(v)}" for n, v in zip(df.ty_le, df.ty_le_cb)],
        "Kịch bản (t_d; t_c)": [f"{ten_kb[k]} ({vn(a, 1)}; {vn(b, 0)})" for k, a, b in zip(df.kich_ban, df.t_d, df.t_c)],
        "Cảnh báo/tháng/NPP": [vn(v, 1) for v in df.A],
        "Thủ công (giờ/tháng/NPP)": [vn(v, 1) for v in df.gio_thu_cong],
        "Theo M4 (giờ/tháng/NPP)": [vn(v, 1) for v in df.gio_m4],
        "ΔT/NPP": [vn(v, 1) for v in df.dT_npp], "Tiết kiệm": [pct(v, 0) for v in df.ty_le_tiet_kiem],
        "ΔT 80 NPP": [vn(v, 0) for v in df.dT_80], "ΔT 273 kho (tham khảo)": [vn(v, 0) for v in df.dT_273],
        "Bỏ sót/tháng/NPP": [vn(v, 1) for v in df.bo_sot_npp], "Bỏ sót/tháng, 80 NPP": [vn(v, 0) for v in df.bo_sot_80]})
    ghi("m4_gio_cong", df, md, "Mục 4. Công thức (3.6) với tỷ lệ cảnh báo vận hành (giờ/tháng)")
    return df


# ======================================================================= mục 5
def muc5(ca):
    b = ca[(ca.kich_ban == "B") & (ca.la_loi == 1)]
    r = b.groupby(["phuong_phap", "loai_loi"]).phat_hien.mean().unstack()
    r_de = b[b.muc_do == "de"].groupby(["phuong_phap", "loai_loi"]).phat_hien.mean().unstack()
    rows = []
    for pp in PP:
        row = dict(phuong_phap=pp, recall_deu_10_loai=r.loc[pp, LOI].mean())
        for ten, w in TRONG_SO.items():
            w = pd.Series(w)
            row[ten] = (r.loc[pp, w.index] * w).sum() / w.sum()
            # E8 tự nhiên là trùng tuyệt đối (R19 bắt được) -> dùng recall biến thể dễ của E8
            rr = r.loc[pp, w.index].copy()
            rr["E8"] = r_de.loc[pp, "E8"]
            row[ten + " | E8 theo biến thể dễ"] = (rr * w).sum() / w.sum()
        rows.append(row)
    df = pd.DataFrame(rows)
    md = pd.DataFrame({"Phương pháp": [TEN_PP[p] for p in df.phuong_phap],
                       "Recall chia đều 10 loại": [vn(v) for v in df.recall_deu_10_loai]})
    for ten in TRONG_SO:
        md[f"Trọng số: {ten}"] = [vn(v) for v in df[ten]]
        md[f"{ten}, E8 dễ"] = [vn(v) for v in df[ten + " | E8 theo biến thể dễ"]]
    ghi("m5_recall_trong_so", df, md, "Mục 5. Recall có trọng số theo tần suất sai lệch thật (recall theo loại ở kịch bản B)")
    rl = r.loc[PP].reset_index()
    md = rl.copy()
    md["phuong_phap"] = [TEN_PP[p] for p in md.phuong_phap]
    for c in LOI:
        md[c] = [vn(v) for v in rl[c]]
    ghi("m5_recall_theo_loai_B", rl, md[["phuong_phap"] + LOI], "Mục 5 (phụ). Recall theo loại – kịch bản B")


# ======================================================================= mục 6
def do_nhay(base, cfg, tc, seeds):
    """Giống 05_evaluate.do_nhay nhưng nhận danh sách seed (không ghi đè outputs/do_nhay.csv)."""
    nat = set(base.natural.ma_don)
    rows = []
    for s in seeds:
        h, d, t, nhan = chay(base, cfg, "A", 0.03, s)
        con = {"M1": phat_hien_m1(h, d, t, tc), "M2": dm.phat_hien_m2(h, d, t, tc),
               "M3-LOF": dm.phat_hien_m3_lof(h, d, t, tc), "M5": dm.phat_hien_m5(h, d, t, tc)}
        kq = []
        for z in (2.5, 3.0, 3.5, 4.0, 5.0):
            kq.append(dm.phat_hien_m2(h, d, t, tc, nguong=z).assign(phuong_phap=f"nguong_z|{z}|M2"))
        for c in (0.01, 0.02, 0.03, 0.05, 0.10):
            kq.append(dm.phat_hien_m3_if(h, d, t, tc, contamination=c).assign(phuong_phap=f"contamination|{c}|M3-IF"))
            r = dm.phat_hien_m3_lof(h, d, t, tc, contamination=c)
            kq.append(r.assign(phuong_phap=f"contamination|{c}|M3-LOF"))
            kq.append(phat_hien_m4(h, d, t, tc, ket_qua=dict(con, **{"M3-LOF": r}))
                      .assign(phuong_phap=f"contamination|{c}|M4"))
        for ng in (0.97, 0.98, 0.99, 0.995, 0.999, 1.01):
            kq.append(phat_hien_m4(h, d, t, tc, ket_qua=con, nguong_tang2=ng)
                      .assign(phuong_phap=f"nguong_tang2|{ng}|M4"))
        r = danh_gia(pd.concat(kq, ignore_index=True), nhan, nat)
        rows.append(r.assign(seed=s))
    df = pd.concat(rows, ignore_index=True)
    df[["tham_so_do_nhay", "gia_tri", "pp"]] = df.phuong_phap.str.split("|", expand=True)
    df["gia_tri"] = df.gia_tri.astype(float)
    return df.drop(columns="phuong_phap").rename(columns={"pp": "phuong_phap"})


def muc6(base, cfg, tc, cache=None):
    f = Path(cache) / "do_nhay_6_20.pkl" if cache else None
    t0 = time.perf_counter()
    if f is not None and f.exists():
        moi = pd.read_pickle(f)
    else:
        moi = do_nhay(base, cfg, tc, SEED_DG)
        if f is not None:
            moi.to_pickle(f)
    giay = time.perf_counter() - t0
    cu = pd.read_csv(ROOT / "outputs" / "do_nhay.csv")
    cot = ["precision", "recall", "f1", "pr_auc", "fp_H1", "n_canh_bao"]
    key = ["tham_so_do_nhay", "phuong_phap", "gia_tri"]
    a = moi.groupby(key)[cot].mean()
    s = moi.groupby(key)[cot].std().add_suffix("_sd")
    c = cu.groupby(key)[cot].mean().add_suffix("_cu")
    kiem = moi[moi.seed <= 15].groupby(key)[cot].mean()          # tái lập số cũ (seed 6–15)
    lech_tai_lap = float((kiem - cu.groupby(key)[cot].mean()).abs().max().max())
    df = a.join(s).join(c).reset_index()
    thu_tu = {"nguong_z": 0, "contamination": 1, "nguong_tang2": 2}
    df = df.sort_values(["tham_so_do_nhay", "phuong_phap", "gia_tri"], key=lambda x: x.map(thu_tu) if x.name ==
                        "tham_so_do_nhay" else x).reset_index(drop=True)
    # gộp các dòng M4 giống nhau theo contamination
    m4c = df[(df.tham_so_do_nhay == "contamination") & (df.phuong_phap == "M4")]
    giong = bool((m4c[cot].round(6).nunique() <= 1).all())
    if giong:
        df = pd.concat([df[~((df.tham_so_do_nhay == "contamination") & (df.phuong_phap == "M4"))],
                        m4c.head(1).assign(gia_tri=np.nan)], ignore_index=True)
        df = df.sort_values(["tham_so_do_nhay", "phuong_phap", "gia_tri"], key=lambda x: x.map(thu_tu)
                            if x.name == "tham_so_do_nhay" else x, na_position="last").reset_index(drop=True)
    ten_ts = {"nguong_z": "Ngưỡng |z| (M2)", "contamination": "Contamination (M3)", "nguong_tang2": "Ngưỡng tầng 2 (M4)"}

    def gt(r):
        if r.gia_tri != r.gia_tri:
            return "0,01–0,10 (không đổi)"
        if r.tham_so_do_nhay == "nguong_tang2" and r.gia_tri > 1:
            return "chỉ tầng 1"
        return vn(r.gia_tri, 3 if r.gia_tri == 0.995 or r.gia_tri == 0.999 else 2)
    md = pd.DataFrame({
        "Tham số": [ten_ts[x] for x in df.tham_so_do_nhay], "Giá trị": [gt(r) for r in df.itertuples()],
        "Phương pháp": [TEN_PP[p] for p in df.phuong_phap],
        "Precision": [vn(v) for v in df.precision], "Recall": [vn(v) for v in df.recall],
        "F1": [f"{vn(v)} ± {vn(sd)}" for v, sd in zip(df.f1, df.f1_sd)], "PR-AUC": [vn(v) for v in df.pr_auc],
        "Báo nhầm H1": [vn(v) for v in df.fp_H1], "Số cảnh báo": [vn(v, 1) for v in df.n_canh_bao],
        "F1 cũ (seed 6–15)": [vn(v) for v in df.f1_cu],
        "Δ F1": [vn(a_ - b_, 3) for a_, b_ in zip(df.f1, df.f1_cu)]})
    ghi("m6_do_nhay_6_20", df, md, "Mục 6. Độ nhạy tham số – A 3%, seed 6–20 (15 lần chạy)")
    return dict(giay=giay, lech_tai_lap=lech_tai_lap, m4_giong=giong, dmax_f1=float((df.f1 - df.f1_cu).abs().max()))


# ======================================================================= mục 7
def muc7(base, kqs):
    nat = set(base.natural.ma_don)
    # 7a. số đơn vào tầng 2 mỗi lần chạy (mọi đơn của lần chạy)
    rows = []
    for (kb, ts, s), r in kqs.items():
        if kb == "A" and s not in SEED_DG:
            continue
        kq = r["kq"]
        m4, m1 = kq[kq.phuong_phap == "M4"], kq[kq.phuong_phap == "M1"]
        t1, sc = tang_va_s(m4, m1)
        rows.append(dict(nhom=f"A {TY_LE[ts]}" if kb == "A" else "B (mọi loại)", loai=ts, seed=s,
                         n_don=len(m4), n_t1=int(t1.sum()), n_t2=int((~t1 & (sc >= 0.995)).sum()),
                         n_s995=int((sc >= 0.995).sum())))
    t2 = pd.DataFrame(rows)
    g = t2.groupby("nhom", sort=False)[["n_don", "n_t1", "n_t2", "n_s995"]].agg(["mean", "std", "min", "max"])
    g.columns = ["_".join(c) for c in g.columns]
    g = g.reset_index()
    md = pd.DataFrame({"Dữ liệu": g.nhom, "Số đơn": [vn(v, 0) for v in g.n_don_mean],
                       "Tầng 1 (đơn)": [vn(v, 1) for v in g.n_t1_mean],
                       "Vào tầng 2 (đơn)": [f"{vn(m, 1)} ± {vn(s, 1)} ({vn(a, 0)}–{vn(b, 0)})" for m, s, a, b in
                                            zip(g.n_t2_mean, g.n_t2_std, g.n_t2_min, g.n_t2_max)],
                       "Đơn có điểm gộp ≥ 0,995 (kể cả tầng 1)": [vn(v, 1) for v in g.n_s995_mean]})
    ghi("m7_tang2", g, md, "Mục 7a. Số đơn vào tầng 2 mỗi lần chạy (M4, tính trên mọi đơn)")

    # 7b. thứ hạng của các ca trong danh sách M4 (kịch bản B và A 3%)
    rows = []
    for (kb, ts, s), r in kqs.items():
        if not ((kb == "B" and ts in ("E4", "E5", "E8")) or (kb == "A" and ts == "0.03" and s in SEED_DG)):
            continue
        nhan = r["nhan"]
        hang = thu_hang(r["kq"][r["kq"].phuong_phap == "M4"], nhan, nat)
        ca = phat_hien_theo_ca(r["kq"][r["kq"].phuong_phap == "M4"], nhan, nat)
        ca = ca[ca.loai_loi.isin(["E4", "E5", "E8"])].assign(hang=lambda x: x.ma_don.map(hang))
        rows.append(ca.assign(kich_ban=kb, tham_so=ts, seed=s, n_don=len(hang)))
    th = pd.concat(rows, ignore_index=True)
    th["nhom"] = th.loai_loi + np.where(th.loai_loi == "E8", np.where(th.muc_do == "kho", " khó", " dễ"), "")
    th["kb"] = np.where(th.kich_ban == "B", "B", "A 3%")
    rows = []
    for (kb, nh), x in th.groupby(["kb", "nhom"]):
        rows.append(dict(kich_ban=kb, nhom=nh, so_ca=len(x), recall_canh_bao=x.phat_hien.mean(),
                         hang_trung_vi=x.hang.median(), hang_p75=x.hang.quantile(0.75),
                         top_pct_trung_vi=(x.hang / x.n_don).median(),
                         R50=(x.hang <= 50).mean(), R100=(x.hang <= 100).mean(), R200=(x.hang <= 200).mean()))
    tk = pd.DataFrame(rows)
    md = pd.DataFrame({"Kịch bản": tk.kich_ban, "Nhóm ca": tk.nhom, "Số ca": tk.so_ca,
                       "Recall (cờ cảnh báo)": [vn(v) for v in tk.recall_canh_bao],
                       "Thứ hạng trung vị": [vn(v, 0) for v in tk.hang_trung_vi],
                       "Thứ hạng phân vị 75%": [vn(v, 0) for v in tk.hang_p75],
                       "Trung vị (% đầu danh sách)": [pct(v, 1) for v in tk.top_pct_trung_vi],
                       "Recall@50": [vn(v) for v in tk.R50], "Recall@100": [vn(v) for v in tk.R100],
                       "Recall@200": [vn(v) for v in tk.R200]})
    ghi("m7_thu_hang", tk, md, "Mục 7b. Thứ hạng các ca E4, E5, E8 trong danh sách M4")

    # 7c. phân tích hậu kiểm: biến thể đưa thêm luật lên tầng 1
    rows = []
    for (kb, ts, s), r in kqs.items():
        tap = "Phát triển (A, seed 1–5)" if kb == "A" and s in SEED_DEV else ("Đánh giá A (seed 6–20)" if kb == "A"
                                                                             else "Đánh giá B")
        kq = r["kq"][r["kq"].phuong_phap.isin(["M1", "M4", "M4+a", "M4+b", "M4+ab"])]
        dg = danh_gia(kq, r["nhan"], nat)
        rows.append(dg.assign(tap=tap, kich_ban=kb, tham_so=ts, seed=s))
    hk = pd.concat(rows, ignore_index=True)
    hk["R_E8_kho"] = np.nan
    ca_rows = []
    for (kb, ts, s), r in kqs.items():
        if kb == "B" and ts == "E8" or kb == "A":
            kq = r["kq"][r["kq"].phuong_phap.isin(["M4", "M4+a", "M4+b", "M4+ab"])]
            c = phat_hien_theo_ca(kq, r["nhan"], nat)
            c = c[(c.loai_loi == "E8") & (c.muc_do == "kho")]
            tap = "Phát triển (A, seed 1–5)" if kb == "A" and s in SEED_DEV else ("Đánh giá A (seed 6–20)"
                                                                                 if kb == "A" else "Đánh giá B")
            ca_rows.append(c.assign(tap=tap))
    e8k = pd.concat(ca_rows).groupby(["tap", "phuong_phap"]).phat_hien.mean()
    g = hk.groupby(["tap", "phuong_phap"])[["precision", "recall", "f1", "n_canh_bao", "R_E4", "fp_H1",
                                            "fp_H2"]].mean()
    g["R_E8_kho"] = e8k
    g = g.reset_index()
    # trên kịch bản B: recall theo loại của E4, E5, E8 khó
    bb = hk[hk.kich_ban == "B"]
    for e in ("E4", "E5"):
        v = bb[bb.tham_so == e].groupby("phuong_phap")[f"R_{e}"].mean()
        g.loc[g.tap == "Đánh giá B", f"B_R_{e}"] = g.loc[g.tap == "Đánh giá B", "phuong_phap"].map(v).values
    ten = {"M1": "M1", "M4": "M4 (mô hình chính)", "M4+a": "(a) + gần trùng M5 lên tầng 1",
           "M4+b": "(b) + |z| giá M2 ≥ 10 lên tầng 1", "M4+ab": "(a) + (b)"}
    thu = {"Phát triển (A, seed 1–5)": 0, "Đánh giá A (seed 6–20)": 1, "Đánh giá B": 2}
    g = g.sort_values(["tap", "phuong_phap"], key=lambda x: x.map(thu) if x.name == "tap" else x)
    md = pd.DataFrame({"Tập": g.tap, "Phương án": [ten[p] for p in g.phuong_phap],
                       "Precision": [vn(v) for v in g.precision], "Recall": [vn(v) for v in g.recall],
                       "F1": [vn(v) for v in g.f1], "Số cảnh báo": [vn(v, 1) for v in g.n_canh_bao],
                       "Recall E4": [vn(v) for v in (g.B_R_E4 if "B_R_E4" in g else g.R_E4).fillna(g.R_E4)],
                       "Recall E5 (B)": [vn(v) for v in g.get("B_R_E5", pd.Series(np.nan, index=g.index))],
                       "Recall E8 khó": [vn(v) for v in g.R_E8_kho], "Báo nhầm H1": [vn(v) for v in g.fp_H1]})
    ghi("m7_hau_kiem", g, md, "Mục 7c. Phân tích hậu kiểm – biến thể tầng 1 (A: trung bình 3 tỷ lệ; B: 100 lần chạy)")

    # theo tỷ lệ trên A (tập phát triển và tập đánh giá)
    a = hk[hk.kich_ban == "A"].groupby(["tap", "tham_so", "phuong_phap"])[["precision", "recall", "f1",
                                                                         "R_E4"]].mean().reset_index()
    a = a.sort_values(["tap", "tham_so", "phuong_phap"], key=lambda x: x.map(thu) if x.name == "tap" else x)
    md = pd.DataFrame({"Tập": a.tap, "Tỷ lệ": [TY_LE[t] for t in a.tham_so], "Phương án": [ten[p] for p in a.phuong_phap],
                       "Precision": [vn(v) for v in a.precision], "Recall": [vn(v) for v in a.recall],
                       "F1": [vn(v) for v in a.f1], "Recall E4": [vn(v) for v in a.R_E4]})
    ghi("m7_hau_kiem_theo_ty_le", a, md, "Mục 7d. Hậu kiểm theo tỷ lệ – kịch bản A")
    return t2


def muc7_nen(base, tc):
    """Số cảnh báo thêm trên dữ liệu nền nếu áp dụng các biến thể hậu kiểm."""
    h, d, t = base.header, base.detail, base.trip
    kq = chay_tat_ca(h, d, t, tc)
    zgia = dm.z_dong(h, d, tc).groupby("ma_don").z_gia.apply(lambda z: z.abs().max())
    v = bien_the_m4(kq, zgia)
    nat = set(base.natural.ma_don)
    rows = []
    for pp, g in pd.concat([kq[kq.phuong_phap == "M4"][v.columns], v]).groupby("phuong_phap", sort=False):
        cb = set(g.ma_don[g.canh_bao])
        rows.append(dict(phuong_phap=pp, n_cb=len(cb), ngoai_nhan=len(cb - nat), ty_le=len(cb) / len(g)))
    df = pd.DataFrame(rows)
    ghi("m7_hau_kiem_du_lieu_nen", df, None, "Mục 7e. Biến thể hậu kiểm trên dữ liệu nền (2.164 đơn)")


# ======================================================================= mục 8
def _mashup_lam_moi(raw):
    """Thời điểm làm mới các truy vấn Power Query (customXml DataMashup) và thuộc tính file."""
    import base64
    import re
    import struct
    import zipfile
    z = zipfile.ZipFile(raw)
    core = z.read("docProps/core.xml").decode("utf-8")
    tt = {k: (re.search(f"<{k}[^>]*>([^<]*)</{k}>", core) or [None, None])[1]
          for k in ("dc:creator", "cp:lastModifiedBy", "dcterms:created", "dcterms:modified")}
    for n in z.namelist():
        if n.startswith("customXml/item") and "Props" not in n:
            b = z.read(n)
            x = b.decode("utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8")
            if "DataMashup" not in x:
                continue
            m = base64.b64decode(re.search(r">([A-Za-z0-9+/=\s]+)<", x).group(1))
            plen = struct.unpack("<i", m[4:8])[0]
            rest = m[8 + plen:]
            o = 4 + struct.unpack("<i", rest[:4])[0]
            meta = rest[o + 4:o + 4 + struct.unpack("<i", rest[o:o + 4])[0]].decode("utf-8", "ignore")
            tt["lam_moi"] = sorted(set(re.findall(r'FillLastUpdated" Value="d([^"]+)"', meta)))
            tt["so_dong"] = sorted(set(re.findall(r'FillCount" Value="l(\d+)"', meta)), key=int)
    return tt


def muc8_thoi_diem(cfg, raw, det):
    """Ước thời điểm tạo SO trong Process_Compare từ bộ đếm tăng dần ở đuôi Mã SO.

    Mã SO = 'W-' + mã cửa hàng + số thứ tự toàn hệ thống (tăng đơn điệu theo thời gian tạo – kiểm chứng trên
    2.164 đơn của dữ liệu nền gốc). Báo cáo không có mã cửa hàng nên lấy 8 chữ số cuối (bộ đếm từ 05/2026 đã
    có 8 chữ số). Cận dưới/trên = thời điểm tạo của đơn gốc liền trước/liền sau theo bộ đếm; ước điểm = nội suy.
    """
    from utils import read_dms_excel
    tt = _mashup_lam_moi(raw)
    print("\nThuộc tính Process_Compare:", tt)
    f = cfg["paths"]["raw_sales"] / cfg["files"]["header"]
    if not f.exists():
        return print("Không có dữ liệu đơn gốc – bỏ qua ước thời điểm tạo SO")
    r = read_dms_excel(f)
    so, ch = r["Mã SO"].astype(str), r["Mã cửa hàng"].astype(str)
    ok = np.array([s.startswith("W-" + c) for s, c in zip(so, ch)])
    x = pd.DataFrame({"seq": [int(s[len("W-" + c):]) for s, c in zip(so[ok], ch[ok])],
                      "nt": pd.to_datetime(r["Ngày tạo"][ok], dayfirst=True).values}).sort_values("nt")
    don_dieu = bool((x.seq.diff().dropna() > 0).all())
    w = det[det["Mã SO"].str[:2].isin(["W-", "R-"])].copy()
    w["seq"] = w["Mã SO"].str[-8:].astype("int64")
    sq, t = x.seq.to_numpy(float), x.nt.astype("datetime64[ns]").astype("int64").to_numpy()
    w["nt"] = pd.to_datetime(np.interp(w.seq.to_numpy(float), sq, t))
    i_lo = np.searchsorted(sq, w.seq.min(), side="right") - 1
    i_hi = np.searchsorted(sq, w.seq.max(), side="left")
    lam_moi = pd.Timestamp(tt["lam_moi"][-1][:19]) + pd.Timedelta(hours=7)          # UTC -> giờ Việt Nam
    rows = [dict(chi_so="Bộ đếm đơn gốc tăng đơn điệu theo thời gian tạo", gia_tri=str(don_dieu)),
            dict(chi_so="Số SO có bộ đếm (W-, R-)", gia_tri=f"{len(w):,} / {len(det):,}"),
            dict(chi_so="Cận dưới thời điểm tạo SO sớm nhất", gia_tri=str(x.nt.iloc[i_lo])),
            dict(chi_so="Cận trên thời điểm tạo SO muộn nhất", gia_tri=str(x.nt.iloc[min(i_hi, len(x) - 1)])),
            dict(chi_so="Ước (nội suy) SO sớm nhất / trung vị / muộn nhất",
                 gia_tri=f"{w.nt.min():%d/%m/%Y %H:%M} / {w.nt.median():%d/%m/%Y %H:%M} / {w.nt.max():%d/%m/%Y %H:%M}"),
            dict(chi_so="Tỷ lệ SO ước tạo trong ngày 03/09/2026", gia_tri=pct((w.nt.dt.date.astype(str) == "2026-09-03").mean())),
            dict(chi_so="Làm mới truy vấn (giờ Việt Nam)", gia_tri=f"{lam_moi:%d/%m/%Y %H:%M}")]
    for st, g in w.groupby(w["Trạng thái"]):
        rows.append(dict(chi_so=f"Trạng thái '{st}': số SO, ước tạo ngày 02/09, trung vị",
                         gia_tri=f"{len(g):,}; {(g.nt.dt.date.astype(str) == '2026-09-02').sum()}; "
                                 f"{g.nt.median():%d/%m %H:%M}"))
    cs = w[w["Trạng thái SO NPP"] == "Chưa sync"]
    for st in ("Đã gửi đơn", "Chờ xác nhận"):
        tuoi = (lam_moi - cs[cs["Trạng thái"] == st].nt).dt.total_seconds() / 3600
        rows.append(dict(chi_so=f"Chưa sync – {st}: tuổi ước tính khi làm mới (giờ) trung vị [min; max]",
                         gia_tri=f"{vn(tuoi.median(), 1)} [{vn(tuoi.min(), 1)}; {vn(tuoi.max(), 1)}]"))
    ghi("m8_thoi_diem", pd.DataFrame(rows), None, "Mục 8a. Thời điểm chốt và phạm vi thời gian của Process_Compare")


def muc8(cfg):
    P = cfg["paths"]
    tong = pd.read_csv(P["processed"] / "process_compare_tong_hop.csv")
    raw = P["raw_interk"] / cfg["files"]["process_compare"]
    rows = []
    if raw.exists():
        det = pd.read_excel(raw, sheet_name="Detail")
        cs = det[det["Trạng thái SO NPP"] == "Chưa sync"]
        n_kho = det["Mã kho"].nunique()
        for ten, m in (("Đã gửi đơn (mâu thuẫn trực tiếp)", cs["Trạng thái"] == "Đã gửi đơn"),
                       ("Chờ xác nhận", cs["Trạng thái"] == "Chờ xác nhận"),
                       ("Đã gửi đơn + Chờ xác nhận", cs["Trạng thái"].isin(["Đã gửi đơn", "Chờ xác nhận"])),
                       ("Hủy bởi ĐDKD", cs["Trạng thái"] == "Đã hủy (bởi ĐDKD)"),
                       ("Toàn bộ Chưa sync", pd.Series(True, index=cs.index))):
            vc = cs[m]["Mã kho"].value_counts()
            top20 = int(round(0.2 * n_kho))
            k20 = int(np.ceil(0.2 * len(vc)))
            # số kho nhỏ nhất chiếm >= 73% số SO
            k73 = int((vc.cumsum() / vc.sum() < 0.73).sum() + 1)
            rows.append(dict(nhom=ten, so_so=int(vc.sum()), so_kho=len(vc), ty_le_kho=len(vc) / n_kho,
                             max_kho=int(vc.max()), trung_vi_kho=float(vc.median()),
                             top55_kho=vc.head(top20).sum() / vc.sum(),
                             top20pct_kho_co_so=vc.head(k20).sum() / vc.sum(), k20=k20,
                             top10_kho=vc.head(10).sum() / vc.sum(), so_kho_73=k73))
        dong = det[det["Trạng thái SO NPP"] == "Đã đóng"]["Mã kho"].value_counts()
        print(f"\nĐã đóng: {int(dong.sum())} SO ở {len(dong)} kho; kho lớn nhất {int(dong.iat[0])} SO; "
              f"{(tong['Đã đóng'] > 0).sum()} kho trong Summary có SO Đã đóng")
        muc8_thoi_diem(cfg, raw, det)
    else:
        print("Không có file Process_Compare gốc – bỏ qua phần theo kho của mục 8")
    df = pd.DataFrame(rows)
    if len(df):
        md = pd.DataFrame({"Nhóm SO Chưa sync": df.nhom, "Số SO": df.so_so,
                           "Số kho có SO": [f"{a} ({pct(b)})" for a, b in zip(df.so_kho, df.ty_le_kho)],
                           "Tối đa/kho": df.max_kho, "55 kho nhiều nhất (20% của 273)": [pct(v) for v in df.top55_kho],
                           "20% số kho có SO": [f"{k} kho: {pct(v)}" for k, v in zip(df.k20, df.top20pct_kho_co_so)],
                           "10 kho nhiều nhất": [pct(v) for v in df.top10_kho],
                           "Số kho chiếm ≥ 73% SO": df.so_kho_73})
        ghi("m8_process_compare", df, md, "Mục 8. Mức tập trung SO Chưa sync theo kho")


# ======================================================================= main
def main():
    cache = sys.argv[sys.argv.index("--cache") + 1] if "--cache" in sys.argv else None
    cfg = load_config()
    base = load_base(cfg)
    tc = tao_tham_chieu(base)
    t0 = time.perf_counter()
    kq_csv = pd.read_csv(ROOT / "outputs" / "ket_qua_lan_chay.csv", dtype={"tham_so": str})
    ca = pd.read_csv(ROOT / "outputs" / "ket_qua_theo_ca.csv", dtype={"tham_so": str})

    muc1(kq_csv)
    kqs = cac_lan_chay(base, cfg, tc, cache)
    print(f"Các lần chạy: {time.perf_counter() - t0:.0f} giây", flush=True)
    hs = ho_so_thoi_gian(base, cfg)
    print({k: v for k, v in hs.items() if k != "theo_thang"}, "\n", hs["theo_thang"].to_string())
    tong3, s1 = muc3(base, tc, kqs)
    print("Ảnh dashboard (A 3% seed 1, M4):", s1)
    r = tong3.set_index(["du_lieu", "phuong_phap"]).ty_le
    ty_le_vh = {"Dữ liệu nền": r[("Dữ liệu nền (chưa chèn)", "M4")], "A 3%": r[("A 3%", "M4")]}
    muc2(kq_csv, hs, ty_le_vh)
    recall_m4 = kq_csv[(kq_csv.kich_ban == "A") & (kq_csv.tham_so == "0.03") & (kq_csv.phuong_phap == "M4")].recall.mean()
    muc4(cfg, hs, ty_le_vh, recall_m4)
    muc5(ca)
    info6 = muc6(base, cfg, tc, cache)
    print("Độ nhạy:", info6)
    muc7(base, kqs)
    muc7_nen(base, tc)
    muc8(cfg)
    (OUT / "bang_tu_dong.md").write_text("# Bảng tự động – 07_bo_sung.py\n\n" + "\n".join(MD), encoding="utf-8")
    print(f"\nTổng thời gian bước 07: {time.perf_counter() - t0:.0f} giây")


if __name__ == "__main__":
    main()
