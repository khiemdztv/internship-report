"""Bước 4b – Chọn cấu hình M4 (mô hình kết hợp) và cửa sổ đơn trùng của M5 trên TẬP PHÁT TRIỂN.

Tập phát triển: kịch bản A, tỷ lệ 1%, 3%, 5%, seed 1–5 (15 lần chạy). Không dùng seed 6–20 hay kịch bản B.
Kết quả: outputs/dev_m4.csv (chỉ số theo lần chạy × cấu hình); nhật ký lựa chọn: outputs/dev_m4_log.md.

    python -W ignore 04b_dev_m4.py
"""
import sys
from functools import partial

import numpy as np
import pandas as pd

import detect_ml as dm
from combine import phat_hien_m4
from inject import chay, load_base
from metrics import danh_gia, theo_k
from rules import phat_hien_m1
from tham_chieu import tao_tham_chieu
from utils import ROOT, load_config

sys.stdout.reconfigure(encoding="utf-8")
SEED_DEV = [1, 2, 3, 4, 5]
TP4 = ["M2", "M3-IF", "M3-LOF", "M5"]
TP3 = ["M2", "M3-LOF", "M5"]


def m4_hoac(con, h, d, t, tc, thanh_phan=TP4):
    """Phương án 'hoặc': tầng 2 cảnh báo khi BẤT KỲ phương pháp con nào tự cảnh báo theo ngưỡng mặc định."""
    out = phat_hien_m4(h, d, t, tc, ket_qua=con, thanh_phan=thanh_phan, cach_gop="max", nguong_tang2=2.0)
    hoac = np.zeros(len(h), bool)
    for m in thanh_phan:
        hoac |= con[m].set_index("ma_don").canh_bao.reindex(h.ma_don).fillna(False).to_numpy()
    out["canh_bao"] = out.canh_bao.to_numpy() | hoac
    return out


def cau_hinh_m4():
    """P1 max 4 PP con; P2 max 3 PP con (bỏ M3-IF); P3 trung bình đều 4 PP con.

    Hậu tố 'TC' = thứ hạng phần trăm trên mọi đơn; 'T2' = chỉ trên các đơn không vi phạm M1 (tầng 2).
    """
    ch = {}
    for pv, t2 in (("TC", False), ("T2", True)):
        for ng in (0.97, 0.98, 0.99, 0.995):
            ch[f"P1 max4 {pv} >= {ng}"] = dict(thanh_phan=TP4, cach_gop="max", nguong_tang2=ng, hang_trong_tang2=t2)
        for ng in (0.97, 0.98, 0.99, 0.995):
            ch[f"P2 max3 {pv} >= {ng}"] = dict(thanh_phan=TP3, cach_gop="max", nguong_tang2=ng, hang_trong_tang2=t2)
        for ng in (0.85, 0.90, 0.95):
            ch[f"P3 tb4 {pv} >= {ng}"] = dict(thanh_phan=TP4, cach_gop="tb", nguong_tang2=ng, hang_trong_tang2=t2)
    return ch


def main():
    cfg = load_config()
    base = load_base(cfg)
    tc = tao_tham_chieu(base)
    nat = set(base.natural.ma_don)
    rows, rows_k = [], []
    for ts in cfg["inject"]["ty_le"]:
        for s in SEED_DEV:
            h, d, t, nhan = chay(base, cfg, "A", ts, s)
            con = {"M1": phat_hien_m1(h, d, t, tc), "M2": dm.phat_hien_m2(h, d, t, tc),
                   "M3-IF": dm.phat_hien_m3_if(h, d, t, tc), "M3-LOF": dm.phat_hien_m3_lof(h, d, t, tc)}
            kq = []
            # (a) cửa sổ đơn trùng của M5: 15 hay 30 phút (M5 đơn lẻ và M4 cấu hình đang đặt trong config)
            for cs in (15, 30):
                c = dict(con, M5=dm.phat_hien_m5(h, d, t, tc, cua_so_phut=cs))
                kq.append(c["M5"].assign(phuong_phap=f"M5 cửa sổ {cs}'"))
                kq.append(phat_hien_m4(h, d, t, tc, ket_qua=c).assign(phuong_phap=f"M4 (config) | M5 {cs}'"))
            # (b) cách gộp và ngưỡng tầng 2 (cửa sổ M5 = 15 phút)
            c = dict(con, M5=dm.phat_hien_m5(h, d, t, tc, cua_so_phut=15))
            for ten, p in cau_hinh_m4().items():
                kq.append(phat_hien_m4(h, d, t, tc, ket_qua=c, **p).assign(phuong_phap=ten))
            kq.append(m4_hoac(c, h, d, t, tc).assign(phuong_phap="P4 hoac (4 PP con tự cảnh báo)"))
            kq.append(c["M1"])
            kq = pd.concat(kq, ignore_index=True)
            rows.append(danh_gia(kq, nhan, nat).assign(tham_so=ts, seed=s))
            rows_k.append(theo_k(kq, nhan, nat, ks=(50, 100)).assign(tham_so=ts, seed=s))
            print(f"xong {ts} seed {s}", flush=True)
    df = pd.concat(rows, ignore_index=True)
    k = pd.concat(rows_k, ignore_index=True).pivot_table(index=["tham_so", "seed", "phuong_phap"], columns="k",
                                                         values=["precision_k", "recall_k"])
    k.columns = [f"{a.split('_')[0][0].upper()}@{b}" for a, b in k.columns]
    df = df.merge(k.reset_index(), on=["tham_so", "seed", "phuong_phap"])
    df.to_csv(ROOT / "outputs" / "dev_m4.csv", index=False, encoding="utf-8-sig")

    cot = ["precision", "recall", "f1", "pr_auc", "P@50", "R@50", "P@100", "R@100", "R_E4", "R_E5", "R_E8",
           "fp_H1", "fp_H2", "n_canh_bao"]
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 200)
    for ts, g in df.groupby("tham_so"):
        print(f"\n=== Tỷ lệ {ts:.0%} – trung bình seed 1–5 ===")
        print(g.groupby("phuong_phap", sort=False)[cot].mean().round(3).to_string())
    print("\n=== Trung bình 3 tỷ lệ ===")
    print(df.groupby("phuong_phap", sort=False)[cot].mean().round(3).to_string())
    print("\n=== Độ lệch chuẩn F1 theo seed (TB 3 tỷ lệ) ===")
    print(df.groupby(["phuong_phap", "tham_so"], sort=False).f1.std().groupby(level=0, sort=False).mean().round(3)
          .to_string())


if __name__ == "__main__":
    main()
