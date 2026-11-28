"""Bước 8 – Phạm vi của quy tắc đối soát đơn – bảng kê (R08–R10) với đơn đã hủy (theo góp ý của GVHD).

Đếm số cảnh báo đối soát rơi vào đơn "Đã hủy" trên dữ liệu nền và trên tập đánh giá (kịch bản A, tỷ lệ 3%,
seed 6–20), và tỷ lệ sai lệch E1 mô phỏng được chèn vào đơn đã hủy. Không thay đổi mô hình hay kết quả chính.
"""
import sys

import pandas as pd

from inject import chay, load_base
from rules import phat_hien_m1
from tham_chieu import tao_tham_chieu
from utils import ROOT, load_config

sys.stdout.reconfigure(encoding="utf-8")

DOI_SOAT = {"R08", "R09", "R10"}
DA_HUY = "Đã hủy"


def dem(h, d, t, tc):
    m1 = phat_hien_m1(h, d, t, tc)
    cb = m1[m1.canh_bao].merge(h[["ma_don", "trang_thai"]], on="ma_don")
    qt = cb.ly_do.str.split(";").apply(set)
    ds = qt.apply(lambda s: bool(s & DOI_SOAT))
    huy = cb.trang_thai == DA_HUY
    return dict(canh_bao_m1=len(cb), co_doi_soat=int(ds.sum()), doi_soat_don_huy=int((ds & huy).sum()),
                chi_doi_soat_don_huy=int((qt.apply(lambda s: s <= DOI_SOAT) & huy).sum()))


def main():
    cfg = load_config()
    base = load_base(cfg)
    tc = tao_tham_chieu(base)
    rows = [dict(du_lieu="nền", seed="", **dem(base.header, base.detail, base.trip, tc), e1=0, e1_don_huy=0)]
    for seed in range(6, cfg["inject"]["so_seed_a"] + 1):
        h, d, t, nhan = chay(base, cfg, "A", 0.03, seed)
        e1 = nhan[nhan.loai_loi == "E1"].merge(h[["ma_don", "trang_thai"]], on="ma_don")
        rows.append(dict(du_lieu="A 3%", seed=seed, **dem(h, d, t, tc), e1=len(e1),
                         e1_don_huy=int((e1.trang_thai == DA_HUY).sum())))
    r = pd.DataFrame(rows)
    out = ROOT / "outputs" / "bo_sung"
    out.mkdir(parents=True, exist_ok=True)
    r.to_csv(out / "m9_doi_soat_don_huy.csv", index=False, encoding="utf-8-sig")

    a = r[r.du_lieu == "A 3%"]
    print(f"Tỷ lệ đơn đã hủy trong dữ liệu nền: {(base.header.trang_thai == DA_HUY).mean():.1%}")
    print("Dữ liệu nền:", r.iloc[0].drop(["du_lieu", "seed", "e1", "e1_don_huy"]).to_dict())
    print("A 3%, trung bình mỗi lần chạy:", a.drop(columns=["du_lieu", "seed"]).mean().round(2).to_dict())
    print(f"Cảnh báo đối soát trên đơn đã hủy: {a.doi_soat_don_huy.sum() / a.co_doi_soat.sum():.1%}")
    print(f"E1 mô phỏng chèn vào đơn đã hủy: {a.e1_don_huy.sum()}/{a.e1.sum()} = {a.e1_don_huy.sum() / a.e1.sum():.1%}")


if __name__ == "__main__":
    main()
