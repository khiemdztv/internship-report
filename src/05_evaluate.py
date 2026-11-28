"""Bước 5 – Đánh giá cuối trên TẬP ĐÁNH GIÁ (không chỉnh tham số sau khi xem kết quả ở đây).

Tập đánh giá: kịch bản A, tỷ lệ 1%/3%/5%, seed 6–20 (45 lần chạy) + toàn bộ kịch bản B (10 loại × 10 seed).
Mọi tham số lấy từ config.yaml (đã chốt trên tập phát triển seed 1–5, xem outputs/dev_ml_log.md, dev_m4_log.md).

Kết quả thô (outputs/):
- ket_qua_lan_chay.csv  : một dòng / (lần chạy × phương pháp): chỉ số metrics.danh_gia + P@k, R@k + thời gian
- ket_qua_theo_ca.csv   : một dòng / (lần chạy × phương pháp × ca trong nhãn) – metrics.phat_hien_theo_ca
- do_nhay.csv           : độ nhạy tham số trên A 3% seed 6–15 (ngưỡng z M2, contamination M3, ngưỡng tầng 2 M4)
- thoi_gian_quy_mo.csv  : thời gian chạy theo quy mô ≈ 1.000 / 10.000 / 50.000 dòng chi tiết
- tu_nhien_tong_hop.csv, tu_nhien_canh_bao_ngoai_nhan.csv : chạy trên dữ liệu nền (lỗi tự nhiên)

    python -W ignore 05_evaluate.py            # toàn bộ (≈ 5–8 phút)
    python -W ignore 05_evaluate.py --nhanh    # bỏ phần chính, chỉ chạy độ nhạy/thời gian/lỗi tự nhiên
"""
import sys
import time

import numpy as np
import pandas as pd

import detect_ml as dm
from combine import chay_tat_ca, phat_hien_m4
from inject import LOI, chay, load_base
from metrics import danh_gia, phat_hien_theo_ca, theo_k
from rules import chi_tiet_vi_pham_m1, phat_hien_m1
from tham_chieu import ThamChieu, tao_tham_chieu
from utils import ROOT, load_config

sys.stdout.reconfigure(encoding="utf-8")
OUT = ROOT / "outputs"
SEED_A = range(6, 21)
SEED_DO_NHAY = range(6, 16)
KS = (25, 50, 100, 200)
COT_CHINH = ["precision", "recall", "f1", "pr_auc", "n_canh_bao", "fp_H1", "fp_H2"]


def lan_chay_danh_gia(cfg):
    c = cfg["inject"]
    runs = [("A", ts, s) for ts in c["ty_le"] for s in SEED_A]
    runs += [("B", e, s) for e in LOI for s in range(1, c["so_seed_b"] + 1)]
    return runs


def _k_rong(kq, nhan, nat):
    k = theo_k(kq, nhan, nat, KS).pivot(index="phuong_phap", columns="k", values=["precision_k", "recall_k"])
    k.columns = [f"{'P' if a.startswith('p') else 'R'}@{b}" for a, b in k.columns]
    return k.reset_index()


# ======================================================================= 1. đánh giá chính
def danh_gia_chinh(base, cfg, tc):
    nat = set(base.natural.ma_don)
    runs = lan_chay_danh_gia(cfg)
    rows, ca_rows = [], []
    t_all = time.perf_counter()
    for i, (kb, ts, s) in enumerate(runs, 1):
        h, d, t, nhan = chay(base, cfg, kb, ts, s)
        tg = {}
        kq = chay_tat_ca(h, d, t, tc, tg)
        r = danh_gia(kq, nhan, nat).merge(_k_rong(kq, nhan, nat), on="phuong_phap")
        r["thoi_gian_s"] = r.phuong_phap.map(tg)
        rows.append(r.assign(kich_ban=kb, tham_so=str(ts), seed=s))
        ca_rows.append(phat_hien_theo_ca(kq, nhan, nat).assign(kich_ban=kb, tham_so=str(ts), seed=s))
        if i % 15 == 0:
            print(f"  {i}/{len(runs)} lần chạy, {time.perf_counter() - t_all:.0f} giây", flush=True)
    df = pd.concat(rows, ignore_index=True)
    lead = ["kich_ban", "tham_so", "seed", "phuong_phap"]
    df = df[lead + [c for c in df.columns if c not in lead]]
    ca = pd.concat(ca_rows, ignore_index=True)
    df.to_csv(OUT / "ket_qua_lan_chay.csv", index=False, encoding="utf-8-sig")
    ca.to_csv(OUT / "ket_qua_theo_ca.csv", index=False, encoding="utf-8-sig")
    print(f"Đánh giá chính: {len(runs)} lần chạy, {time.perf_counter() - t_all:.0f} giây")
    a = df[df.kich_ban == "A"]
    print(a.groupby(["tham_so", "phuong_phap"], sort=False)[COT_CHINH + ["P@50", "R@50"]].mean().round(3)
          .to_string())
    return df, ca


def duong_k(base, cfg, tc, k_max=300):
    """Đường Precision@k / Recall@k (k = 1..k_max) cho kịch bản A seed 6–20 -> outputs/duong_k.csv."""
    nat = set(base.natural.ma_don)
    ks = tuple(range(1, k_max + 1))
    rows = []
    for ts in cfg["inject"]["ty_le"]:
        for s in SEED_A:
            h, d, t, nhan = chay(base, cfg, "A", ts, s)
            kq = chay_tat_ca(h, d, t, tc)
            rows.append(theo_k(kq, nhan, nat, ks).assign(tham_so=ts, seed=s))
    df = pd.concat(rows, ignore_index=True)
    df.to_csv(OUT / "duong_k.csv", index=False, encoding="utf-8-sig")
    return df


# ======================================================================= 2. độ nhạy
def do_nhay(base, cfg, tc):
    nat = set(base.natural.ma_don)
    rows = []
    for s in SEED_DO_NHAY:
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
            # M4 dùng điểm (thứ hạng) của LOF, không dùng cờ -> kiểm tra M4 không đổi theo contamination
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
    df = df.drop(columns="phuong_phap").rename(columns={"pp": "phuong_phap"})
    df.to_csv(OUT / "do_nhay.csv", index=False, encoding="utf-8-sig")
    print("\nĐộ nhạy (A 3%, seed 6–15):")
    print(df.groupby(["tham_so_do_nhay", "phuong_phap", "gia_tri"])[["precision", "recall", "f1", "pr_auc", "fp_H1",
                                                                     "n_canh_bao"]].mean().round(3).to_string())
    return df


# ======================================================================= 3. thời gian theo quy mô
def nhan_ban(h, d, t, tc, n_dong):
    """Bộ dữ liệu ≈ n_dong dòng chi tiết: lấy các đơn theo thứ tự, nhân bản (đổi mã đơn, cửa hàng, CX) khi cần."""
    so_ban = int(np.ceil(n_dong / len(d)))
    H, D, T = [], [], []
    for i in range(so_ban):
        sf = "" if i == 0 else f"_b{i}"
        H.append(h.assign(ma_don=h.ma_don + sf, ma_ch=h.ma_ch + sf, ma_cx=h.ma_cx.where(h.ma_cx.isna(), h.ma_cx + sf)))
        D.append(d.assign(ma_don=d.ma_don + sf, ma_ch=d.ma_ch + sf) if "ma_ch" in d else d.assign(ma_don=d.ma_don + sf))
        T.append(t.assign(ma_don=t.ma_don + sf))
    H, D, T = (pd.concat(x, ignore_index=True) for x in (H, D, T))
    so_dong = D.groupby("ma_don", sort=False).size().reindex(H.ma_don).fillna(0)
    giu = set(H.ma_don[(so_dong.cumsum() <= n_dong).to_numpy()])
    H, D, T = H[H.ma_don.isin(giu)], D[D.ma_don.isin(giu)], T[T.ma_don.isin(giu)]
    goc = H.ma_ch.str.replace(r"_b\d+$", "", regex=True)
    dk = pd.Series(goc.map(tc.dia_chi_dang_ky).values, index=H.ma_ch.values)
    tc2 = ThamChieu(tc.he_so, tc.sku, tc.pct_km_hop_le, tc.cap_trang_thai_hop_le, dk[~dk.index.duplicated()])
    return H.reset_index(drop=True), D.reset_index(drop=True), T.reset_index(drop=True), tc2


def thoi_gian(base, cfg, tc, lap=3):
    h, d, t, _ = chay(base, cfg, "A", 0.03, 6)
    rows = []
    for n in (1_000, 10_000, 50_000):
        H, D, T, tc2 = nhan_ban(h, d, t, tc, n)
        for r in range(lap):
            tg = {}
            t0 = time.perf_counter()
            chay_tat_ca(H, D, T, tc2, tg)
            tg["Toàn bộ (M1–M5 + M4)"] = time.perf_counter() - t0
            for pp, v in tg.items():
                rows.append(dict(quy_mo=n, so_dong=len(D), so_don=len(H), lan=r, phuong_phap=pp, giay=v))
        print(f"  quy mô {n:,}: {len(D):,} dòng, {len(H):,} đơn", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "thoi_gian_quy_mo.csv", index=False, encoding="utf-8-sig")
    print(df.groupby(["quy_mo", "phuong_phap"], sort=False).giay.median().unstack(0).round(3).to_string())
    return df


# ======================================================================= 4. lỗi tự nhiên trên dữ liệu nền
def _nhom_ngoai_nhan(r, d, m1_vp):
    """Phân loại một đơn bị cảnh báo ngoài tập nhãn tự nhiên (nghi vấn cần NPP xác nhận)."""
    ld = r.ly_do_tat_ca
    if r.gia_2304:
        return "Đơn giá 2.304 đ (thấp hơn ~97% mức thường)"
    if r.ma_don in m1_vp:
        return "Vi phạm quy tắc M1"
    if "TRUNG:" in ld:
        return "Đơn gần trùng (cùng cửa hàng, ≤ 15 phút, giỏ hàng gần giống)"
    if "DC_" in ld:
        return "Địa chỉ giao khác địa chỉ đăng ký"
    if "M2:" in ld and "gia:" in ld:
        return "Đơn giá lệch mức thường của SKU"
    if "M2:" in ld:
        return "Số lượng / giá trị đơn lớn bất thường so với thói quen cửa hàng"
    return "Tổ hợp đặc trưng bất thường (chỉ M3)"


def loi_tu_nhien(base, tc):
    h, d, t = base.header, base.detail, base.trip
    kq = chay_tat_ca(h, d, t, tc)
    nat = base.natural
    nhan_don = nat.groupby("ma_don").loai_loi.agg(lambda s: ";".join(sorted(set(s))))
    da_biet = set(nat.ma_don[nat.loai_loi != "E8"])            # 33 sai lệch đã biết -> 97 đơn
    lap = set(nat.ma_don[nat.loai_loi == "E8"])                # 45 đơn lặp do R19 phát hiện
    tat_ca = da_biet | lap
    gia_2304 = set(d.ma_don[(d.don_gia - 2304).abs() < 0.5])
    rows = []
    for pp, g in kq.groupby("phuong_phap", sort=False):
        cb = set(g.ma_don[g.canh_bao])
        row = dict(phuong_phap=pp, so_canh_bao=len(cb), bat_97=len(cb & da_biet), bat_45_lap=len(cb & lap),
                   bat_136=len(cb & tat_ca), ngoai_nhan=len(cb - tat_ca), bat_gia_2304=len(cb & gia_2304))
        for e in ("E1", "E2", "E6", "E10"):
            don = set(nat.ma_don[nat.loai_loi == e])
            row[f"bat_{e}"] = f"{len(cb & don)}/{len(don)}"
        rows.append(row)
    tong = pd.DataFrame(rows)
    tong.attrs = dict(n_97=len(da_biet), n_45=len(lap), n_136=len(tat_ca), n_2304=len(gia_2304))
    tong.to_csv(OUT / "tu_nhien_tong_hop.csv", index=False, encoding="utf-8-sig")

    # Đơn bị cảnh báo ngoài tập nhãn: gộp mọi phương pháp
    cb = kq[kq.canh_bao & ~kq.ma_don.isin(tat_ca)]
    w = cb.groupby("ma_don").agg(phuong_phap=("phuong_phap", lambda s: ",".join(s)),
                                 ly_do_tat_ca=("ly_do", lambda s: " || ".join(f"{p}:{l}" for p, l in
                                                                               zip(cb.loc[s.index, "phuong_phap"], s))))
    w = w.reset_index()
    w["gia_2304"] = w.ma_don.isin(gia_2304)
    m1_vp = set(chi_tiet_vi_pham_m1(h, d, t, tc).ma_don)
    w["nhom"] = [_nhom_ngoai_nhan(r, d, m1_vp) for r in w.itertuples(index=False)]
    w["m4_canh_bao"] = w.phuong_phap.str.contains("M4")
    hh = h.set_index("ma_don")
    w["ma_ch"] = w.ma_don.map(hh.ma_ch)
    w["ngay_tao"] = w.ma_don.map(hh.ngay_tao)
    w["trang_thai"] = w.ma_don.map(hh.trang_thai)
    w["tong_tien"] = w.ma_don.map(hh.tong_tien)
    w = w.sort_values(["m4_canh_bao", "nhom", "ma_don"], ascending=[False, True, True])
    w.to_csv(OUT / "tu_nhien_canh_bao_ngoai_nhan.csv", index=False, encoding="utf-8-sig")
    print(f"\nDữ liệu nền: {len(h):,} đơn; 97 đơn đã biết = {len(da_biet)}, đơn lặp = {len(lap)}, "
          f"tổng nhãn = {len(tat_ca)}, đơn có giá 2.304 đ = {len(gia_2304)} ({sorted(gia_2304)})")
    print(tong.to_string(index=False))
    print("Cảnh báo ngoài tập nhãn theo nhóm (mọi PP / M4):")
    print(w.groupby("nhom").agg(so_don=("ma_don", "size"), m4=("m4_canh_bao", "sum")).to_string())
    return tong, w


def main():
    cfg = load_config()
    base = load_base(cfg)
    tc = tao_tham_chieu(base)
    OUT.mkdir(exist_ok=True)
    t0 = time.perf_counter()
    if "--duong-k" in sys.argv:
        duong_k(base, cfg, tc)
        return print(f"Đường P@k/R@k: {time.perf_counter() - t0:.0f} giây")
    if "--nhanh" not in sys.argv:
        danh_gia_chinh(base, cfg, tc)
    duong_k(base, cfg, tc)
    do_nhay(base, cfg, tc)
    thoi_gian(base, cfg, tc)
    loi_tu_nhien(base, tc)
    print(f"\nTổng thời gian bước 05: {time.perf_counter() - t0:.0f} giây")


if __name__ == "__main__":
    main()
