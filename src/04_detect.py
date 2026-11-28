"""Bước 4 – Đánh giá phát triển M2, M3 (IF, LOF), M5 trên tập phát triển.

Tập phát triển: kịch bản A, tỷ lệ 3% và 5%, seed 1–5. Seed 6–20 và kịch bản B dành cho đánh giá cuối (bước 05),
KHÔNG dùng để tinh chỉnh.

    python -W ignore 04_detect.py              # cấu hình mặc định -> outputs/dev_ml.csv
    python -W ignore 04_detect.py --cau-hinh   # so sánh các cấu hình đặc trưng/tham số đã thử (in ra màn hình)
"""
import sys
import time

import numpy as np
import pandas as pd

import detect_ml as dm
from inject import chay, load_base
from metrics import LOI, danh_gia
from tham_chieu import tao_tham_chieu
from utils import ROOT, load_config

sys.stdout.reconfigure(encoding="utf-8")

TY_LE_DEV = [0.03, 0.05]
SEED_DEV = [1, 2, 3, 4, 5]
COT_IN = ["precision", "recall", "f1", "pr_auc"] + [f"R_{e}" for e in LOI] + ["R_de", "R_kho", "fp_H1", "fp_H2",
                                                                            "n_canh_bao"]


def tap_phat_trien(base, cfg):
    for ts in TY_LE_DEV:
        for s in SEED_DEV:
            yield ts, s, chay(base, cfg, "A", ts, s)


def chay_cau_hinh(base, cfg, tc, cau_hinh, du_lieu=None):
    """cau_hinh: {tên: hàm(h, d, t, tc) -> DataFrame}. Trả về bảng chỉ số theo lần chạy và thời gian chạy."""
    rows, tg = [], {k: [] for k in cau_hinh}
    nat = set(base.natural.ma_don)
    for ts, s, (h, d, t, nhan) in (du_lieu or tap_phat_trien(base, cfg)):
        kq = []
        for ten, f in cau_hinh.items():
            t0 = time.perf_counter()
            r = f(h, d, t, tc)
            tg[ten].append(time.perf_counter() - t0)
            kq.append(r.assign(phuong_phap=ten))
        rows.append(danh_gia(pd.concat(kq, ignore_index=True), nhan, nat).assign(tham_so=ts, seed=s))
    return pd.concat(rows, ignore_index=True), {k: float(np.mean(v)) for k, v in tg.items()}


def tom_tat(df, cot=COT_IN):
    return df.groupby(["tham_so", "phuong_phap"], sort=False)[cot].mean()


def mac_dinh():
    return {"M2": dm.phat_hien_m2, "M3-IF": dm.phat_hien_m3_if, "M3-LOF": dm.phat_hien_m3_lof, "M5": dm.phat_hien_m5}


def thu_cau_hinh(base, cfg, tc):
    """Các cấu hình đã thử trên tập phát triển (ghi lại trong outputs/dev_ml_log.md)."""
    du_lieu = list(tap_phat_trien(base, cfg))
    from functools import partial as P
    gia_sl = ["gia_lech_max", "sl_lech_max", "sl_lech_noi_bo", "gia_tri_ch", "so_dong"]
    nghiep_vu = gia_sl + ["ty_le_ck", "ty_le_dong_km", "gio_tao_giao", "kg_tren_gia_tri"]
    day_du = nghiep_vu + ["cx_lech", "so_hoc_lech"]
    ch = {
        # M2: từng bước điều chỉnh (dữ liệu nền cho thấy đuôi SL rất dài, có SKU 2 mức giá)
        "M2 v0 hai phia, gia lui nhom": P(dm.phat_hien_m2, mot_phia=False, gia_nhom=True, gia_lap_min=0),
        "M2 v1 +mot phia": P(dm.phat_hien_m2, gia_nhom=True, gia_lap_min=0),
        "M2 v2 +bo lui nhom gia": P(dm.phat_hien_m2, gia_lap_min=0),
        "M2 v3 +muc gia lap *": dm.phat_hien_m2,
        "M2 v3 san(gia .01,sl .1)": P(dm.phat_hien_m2, mad_min_gia=.01, mad_min_sl=.1, mad_min_gt=.1),
        "M2 v3 san(gia .04,sl .3)": P(dm.phat_hien_m2, mad_min_gia=.04, mad_min_sl=.3, mad_min_gt=.3),
        "M2 v3 nguong 3.0": P(dm.phat_hien_m2, nguong=3.0),
        "M2 v3 nguong 5.0": P(dm.phat_hien_m2, nguong=5.0),
    }
    for ten, bo in (("C1 gia-SL", gia_sl), ("C2 +nghiep vu", nghiep_vu), ("C3 +doi soat", day_du)):
        for z in (False, True):
            tz = "z" if z else "log"
            ch[f"IF {ten} ({tz})"] = P(dm.phat_hien_m3_if, dac_trung=bo, dung_z=z, max_samples=256)
            ch[f"LOF {ten} ({tz})"] = P(dm.phat_hien_m3_lof, dac_trung=bo, dung_z=z)
    ch["LOF C3 (z) k=35"] = P(dm.phat_hien_m3_lof, dac_trung=day_du, dung_z=True, n_neighbors=35)
    ch["LOF C3 (z) k=10"] = P(dm.phat_hien_m3_lof, dac_trung=day_du, dung_z=True, n_neighbors=10)
    ch["IF C3 (z) cont .05"] = P(dm.phat_hien_m3_if, dac_trung=day_du, dung_z=True, contamination=.05,
                                 max_samples=256)
    gia_sl_ds = gia_sl + ["cx_lech", "so_hoc_lech"]
    gia_sl_ds_km = gia_sl_ds + ["ty_le_ck", "ty_le_dong_km"]
    for ten, bo in (("C4 gia-SL+doi soat", gia_sl_ds), ("C5 C4+CK/KM", gia_sl_ds_km)):
        ch[f"IF {ten} (z)"] = P(dm.phat_hien_m3_if, dac_trung=bo, dung_z=True, max_samples=256)
        ch[f"LOF {ten} (z)"] = P(dm.phat_hien_m3_lof, dac_trung=bo, dung_z=True)
    ch["LOF C4 (z) k=20 *"] = ch.pop("LOF C4 gia-SL+doi soat (z)")
    ch["IF C3 (z) max_samples 1024"] = P(dm.phat_hien_m3_if, dac_trung=day_du, dung_z=True, max_samples=1024)
    ch["IF C4 (z) max_samples 1024 *"] = P(dm.phat_hien_m3_if, dac_trung=gia_sl_ds, dung_z=True, max_samples=1024)
    ch["M5 jac .8 cos .9 *"] = dm.phat_hien_m5
    ch["M5 jac 1 cos .95"] = P(dm.phat_hien_m5, nguong_jaccard=1.0, nguong_cosine=.95)
    ch["M5 jac .6 cos .8"] = P(dm.phat_hien_m5, nguong_jaccard=.6, nguong_cosine=.8)
    df, tg = chay_cau_hinh(base, cfg, tc, ch, du_lieu)
    cot = ["precision", "recall", "f1", "pr_auc", "R_E1", "R_E3", "R_E4", "R_E5", "R_E8", "R_E10", "fp_H1", "fp_H2"]
    pd.set_option("display.width", 250)
    for ts, g in df.groupby("tham_so"):
        print(f"\n=== Tỷ lệ {ts:.0%} – trung bình seed 1–5 ===")
        print(g.groupby("phuong_phap", sort=False)[cot].mean().round(3).to_string())
    print("\nThời gian TB/lần chạy (giây):", {k: round(v, 2) for k, v in tg.items()})


def main():
    cfg = load_config()
    base = load_base(cfg)
    tc = tao_tham_chieu(base)
    if "--cau-hinh" in sys.argv:
        return thu_cau_hinh(base, cfg, tc)

    df, tg = chay_cau_hinh(base, cfg, tc, mac_dinh())
    tb = df.groupby(["tham_so", "phuong_phap"], sort=False).mean(numeric_only=True).reset_index().assign(seed="tb")
    sd = df.groupby(["tham_so", "phuong_phap"], sort=False).std(numeric_only=True).reset_index().assign(seed="sd")
    out = pd.concat([df, tb, sd], ignore_index=True)
    out = out[["tham_so", "seed"] + [c for c in out.columns if c not in ("tham_so", "seed")]]
    (ROOT / "outputs").mkdir(exist_ok=True)
    out.to_csv(ROOT / "outputs" / "dev_ml.csv", index=False, encoding="utf-8-sig")

    pd.set_option("display.width", 250)
    for ts, g in df.groupby("tham_so"):
        print(f"\n=== Kịch bản A, tỷ lệ {ts:.0%} – trung bình seed {SEED_DEV[0]}–{SEED_DEV[-1]} ===")
        print(g.groupby("phuong_phap", sort=False)[COT_IN].mean().T.round(3).to_string())
    print("\nThời gian TB/lần chạy (giây):", {k: round(v, 2) for k, v in tg.items()})

    # Dữ liệu nền (không chèn lỗi): số cảnh báo và tỷ lệ bắt lỗi tự nhiên – để báo cáo trung thực
    h, d, t = base.header, base.detail, base.trip
    h = h.assign(trang_thai_npp=h.trang_thai)
    nat = base.natural.drop_duplicates("ma_don")
    nat = nat[nat.ma_don.isin(h.ma_don)]          # bỏ nhãn của đơn chỉ có trong bảng kê
    print("\n=== Dữ liệu nền (không chèn lỗi) ===")
    print("Số đơn có lỗi tự nhiên theo loại:", nat.loai_loi.value_counts().to_dict())
    for ten, f in mac_dinh().items():
        r = f(h, d, t, tc).set_index("ma_don")
        bat = r.canh_bao.reindex(nat.ma_don).fillna(False).groupby(nat.loai_loi.values).mean().round(2).to_dict()
        ngoai = r.canh_bao[~r.index.isin(nat.ma_don)].sum()
        print(f"{ten:7} cảnh báo {int(r.canh_bao.sum()):4d} đơn; trên đơn không có lỗi tự nhiên: {int(ngoai)};"
              f" tỷ lệ bắt lỗi tự nhiên theo loại: {bat}")
    print(f"\nĐã lưu {ROOT / 'outputs' / 'dev_ml.csv'}")


if __name__ == "__main__":
    main()
