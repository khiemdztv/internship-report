"""Bước 2 – Chạy chèn lỗi cho toàn bộ thiết kế thực nghiệm và tự kiểm tra.

- Sinh bảng nhãn cho mọi lần chạy (kịch bản A: tỷ lệ × seed; kịch bản B: loại lỗi × seed).
- Kiểm tra mỗi lần chạy: lỗi chỉ nằm đúng ở đơn được gán nhãn, đơn không bị chèn giữ nguyên,
  E2/E4/E5/E8/E9/H1/H2 không làm sai số học, E1/E2/E3 thì có.
- Lưu một bộ dữ liệu mẫu đầy đủ (A, 3%, seed 1) để xem bằng mắt.
Dữ liệu các lần chạy không lưu ra đĩa: các bước sau gọi lại inject.chay() với cùng seed.
"""
import sys
import time

import pandas as pd

from inject import LOI, TEN_LOI, TIEN, chay, danh_sach_lan_chay, load_base
from utils import load_config

sys.stdout.reconfigure(encoding="utf-8")


def vi_pham(h, d, t):
    """Tập mã đơn vi phạm từng nhóm kiểm tra nhất quán."""
    line = ((d.don_gia * d.tong_le - d.tien_truoc_ck).abs() > 1) | \
           ((d.tien_truoc_ck - d.chiet_khau - d.tien_sau_ck).abs() > 1)
    g = d.groupby("ma_don")[TIEN].sum()
    hh = h.set_index("ma_don").reindex(g.index)
    hdr = ((hh.tien_san_pham - g.tien_truoc_ck).abs() > 1) | ((hh.tong_tien - g.tien_sau_ck).abs() > 1)
    conv = (d.sl_chan * d.he_so + d.sl_le - d.tong_le).abs() > 1e-6
    a = d.groupby(["ma_don", "ma_sp"])[["sl_chan", "sl_le"]].sum()
    b = t.groupby(["ma_don", "ma_sp"])[["sl_chan", "sl_le"]].sum()
    j = a.join(b, how="outer", lsuffix="_d", rsuffix="_t").fillna(0)
    cx = ((j.sl_chan_d - j.sl_chan_t).abs() > 1e-6) | ((j.sl_le_d - j.sl_le_t).abs() > 1e-6)
    return {"so_hoc": set(d.ma_don[line]) | set(hdr[hdr].index), "quy_doi": set(d.ma_don[conv]),
            "don_cx": set(j[cx].index.get_level_values(0))}


def kiem_tra(base, h, d, t, nhan, nat):
    loi = []
    if nhan.ma_don.duplicated().any():
        loi.append("một đơn bị chèn nhiều lỗi")
    v = vi_pham(h, d, t)
    for nhom, e in (("so_hoc", "E3"), ("quy_doi", "E2"), ("don_cx", "E1")):
        co_nhan = set(nhan.ma_don[nhan.loai_loi == e])
        if not co_nhan <= v[nhom]:
            loi.append(f"{e}: {len(co_nhan - v[nhom])} ca không tạo ra vi phạm {nhom}")
        thua = v[nhom] - co_nhan - nat
        if thua:
            loi.append(f"{nhom}: {len(thua)} đơn vi phạm nhưng không có nhãn {e}, ví dụ {sorted(thua)[:3]}")
    cham = set(nhan.ma_don)
    for ten, new, old in (("dau_don", h, base.header), ("chi_tiet", d, base.detail), ("bang_ke", t, base.trip)):
        a = new[~new.ma_don.isin(cham)].reset_index(drop=True)
        b = old[~old.ma_don.isin(cham)].reset_index(drop=True)
        if not a.equals(b):
            loi.append(f"{ten}: dữ liệu của đơn không bị chèn lỗi đã thay đổi")
    return loi


def main():
    cfg = load_config()
    out = cfg["paths"]["experiments"]
    out.mkdir(parents=True, exist_ok=True)
    base = load_base(cfg)
    nat = set(base.natural.ma_don)
    base.natural.to_csv(out / "nhan_tu_nhien.csv", index=False, encoding="utf-8-sig")

    t0, all_nhan, n_loi = time.time(), [], 0
    runs = danh_sach_lan_chay(cfg)
    for kb, ts, seed in runs:
        h, d, t, nhan = chay(base, cfg, kb, ts, seed)
        for msg in kiem_tra(base, h, d, t, nhan, nat):
            n_loi += 1
            print(f"[LỖI] {kb}/{ts}/seed {seed}: {msg}")
        all_nhan.append(nhan)
        if (kb, ts, seed) == ("A", 0.03, 1):
            mau = out / "mau_A_0.03_s01"
            mau.mkdir(exist_ok=True)
            for name, df in (("dau_don", h), ("chi_tiet_don", d), ("bang_ke_cx", t), ("nhan", nhan)):
                df.to_csv(mau / f"{name}.csv", index=False, encoding="utf-8-sig")
    nhan = pd.concat(all_nhan, ignore_index=True)
    nhan.to_csv(out / "nhan_tat_ca.csv", index=False, encoding="utf-8-sig")

    # ---------- Tóm tắt ----------
    print(f"{len(runs)} lần chạy, {time.time() - t0:.0f} giây, {n_loi} lỗi kiểm tra")
    print(f"Lỗi tự nhiên (cấp đơn): {len(nat)} đơn ->", base.natural.loai_loi.value_counts().to_dict())
    tb = nhan.groupby(["kich_ban", "tham_so", "seed"]).size().groupby(level=[0, 1]).mean()
    print("Số ca trung bình mỗi lần chạy (kể cả hợp lệ):", tb.round(1).to_dict())
    a = nhan[nhan.kich_ban == "A"]
    print("Kịch bản A – số ca trung bình/lần chạy theo loại:")
    print(a.groupby(["tham_so", "loai_loi"]).size().div(cfg["inject"]["so_seed_a"]).unstack(0)
          .reindex(LOI + ["H1", "H2"]).round(1).to_string())

    mau = pd.read_csv(out / "mau_A_0.03_s01" / "nhan.csv")
    print("\nMẫu A/3%/seed 1 – mỗi loại 2 ca để kiểm tra bằng mắt:")
    for e, g in mau.groupby("loai_loi", sort=False):
        for r in g.head(2).itertuples():
            print(f"  {e:<4} {TEN_LOI[e]:<32} {r.muc_do:<7} {r.ma_don} {r.ma_sp if isinstance(r.ma_sp, str) else '':<10}"
                  f" {r.cot_bi_sua}: {r.gia_tri_goc} -> {r.gia_tri_moi}")


if __name__ == "__main__":
    main()
