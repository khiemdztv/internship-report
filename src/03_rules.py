"""Bước 3 – Chạy M1 (bộ quy tắc nghiệp vụ) trên dữ liệu nền và trên tập phát triển.

(a) Dữ liệu nền (chưa chèn lỗi): mọi cảnh báo phải thuộc đơn có lỗi tự nhiên; cảnh báo ngoài tập này được
    liệt kê và phân tích, không che giấu. Ghi outputs/m1_du_lieu_nen.csv (vi phạm cấp dòng).
(b) Tập phát triển: kịch bản A, seed 1–5 (seed 6–20 và kịch bản B để dành cho đánh giá cuối, không dùng để
    chỉnh quy tắc). Đánh giá cấp đơn: loại đơn có lỗi tự nhiên; E8 chấp nhận đánh dấu đơn gốc (gia_tri_goc).
"""
import sys
import time

import pandas as pd

from inject import LOI, TEN_LOI, chay, load_base
from rules import BANG_QUY_TAC, chi_tiet_vi_pham_m1, phat_hien_m1
from tham_chieu import tao_tham_chieu
from utils import ROOT, load_config

sys.stdout.reconfigure(encoding="utf-8")
pd.set_option("display.width", 200)
SEED_PHAT_TRIEN = range(1, 6)


def du_lieu_nen(base, tc, out):
    h, d, t = base.header, base.detail, base.trip
    t0 = time.perf_counter()
    kq = phat_hien_m1(h, d, t, tc)
    tg = time.perf_counter() - t0
    v = chi_tiet_vi_pham_m1(h, d, t, tc)

    nat = base.natural.groupby("ma_don").loai_loi.agg(lambda s: ";".join(sorted(set(s))))
    qt = BANG_QUY_TAC.set_index("ma")
    v = v.assign(ten_quy_tac=v.ma_quy_tac.map(qt.ten), muc=v.ma_quy_tac.map(qt.muc),
                 loai_loi_muc_tieu=v.ma_quy_tac.map(qt.loai_loi), loi_tu_nhien=v.ma_don.map(nat).fillna(""))
    v["nhan_xet"] = v.loi_tu_nhien.ne("").map({True: "Lỗi tự nhiên đã ghi nhận",
                                                 False: "Ngoài tập lỗi tự nhiên"})
    v.loc[v.nhan_xet.eq("Ngoài tập lỗi tự nhiên") & v.ma_quy_tac.eq("R19"), "nhan_xet"] = \
        "Đơn lặp trong dữ liệu nền – đề nghị bổ sung nhãn tự nhiên E8"
    v.to_csv(out / "m1_du_lieu_nen.csv", index=False, encoding="utf-8-sig")

    canh_bao = set(kq.ma_don[kq.canh_bao])
    print(f"(a) DỮ LIỆU NỀN: {len(h):,} đơn, {kq.canh_bao.sum()} đơn bị cảnh báo, {len(v)} vi phạm cấp dòng, "
          f"{tg:.3f} giây")
    rows = []
    for e, g in base.natural.groupby("loai_loi"):
        don = set(g.ma_don)
        ma_qt = set(qt.index[qt.loai_loi == e])
        dung = set(v.ma_don[v.ma_quy_tac.isin(ma_qt)])
        rows.append(dict(loai=e, ten=TEN_LOI[e], so_don=len(don), bat_duoc=len(don & canh_bao),
                         bat_dung_loai=len(don & dung)))
    tat_ca = set(base.natural.ma_don)
    rows.append(dict(loai="Tổng", ten="", so_don=len(tat_ca), bat_duoc=len(tat_ca & canh_bao), bat_dung_loai=None))
    print(pd.DataFrame(rows).to_string(index=False))
    ngoai = canh_bao - tat_ca
    print(f"Cảnh báo ngoài tập lỗi tự nhiên: {len(ngoai)} đơn")
    if ngoai:
        x = v[v.ma_don.isin(ngoai)]
        print(x.groupby("ma_quy_tac").ma_don.nunique().rename("so_don").to_string())
        print("Ví dụ:")
        print(x.head(8)[["ma_don", "ma_quy_tac", "mo_ta"]].to_string(index=False))
    trung_nen = set(v.ma_don[v.ma_quy_tac.eq("R19")]) - tat_ca
    return trung_nen


def danh_gia(base, cfg, tc, trung_nen):
    nat = set(base.natural.ma_don)
    ket_qua, loai_rows, fp_rows, tg = [], [], [], []
    for ty_le in cfg["inject"]["ty_le"]:
        for seed in SEED_PHAT_TRIEN:
            h, d, t, nhan = chay(base, cfg, "A", ty_le, seed)
            t0 = time.perf_counter()
            kq = phat_hien_m1(h, d, t, tc)
            tg.append(time.perf_counter() - t0)
            kq = kq[~kq.ma_don.isin(nat)]
            cb = set(kq.ma_don[kq.canh_bao])

            loi = nhan[nhan.la_loi == 1]
            goc = set(loi.gia_tri_goc[loi.loai_loi == "E8"])
            bat = loi.ma_don.isin(cb) | (loi.loai_loi.eq("E8") & loi.gia_tri_goc.isin(cb))
            loai_rows.append(loi.assign(bat=bat, ty_le=ty_le, seed=seed)[["ty_le", "seed", "loai_loi", "muc_do", "bat"]])

            dung = cb & (set(loi.ma_don) | goc)
            sai = cb - dung
            hl = nhan[nhan.la_loi == 0]
            ket_qua.append(dict(ty_le=ty_le, seed=seed, so_loi=len(loi), canh_bao=len(cb), dung=len(dung),
                                sai=len(sai), sai_trung_nen=len(sai & trung_nen),
                                h1=len(hl[hl.loai_loi == "H1"]), h1_cb=hl.ma_don[hl.loai_loi == "H1"].isin(cb).sum(),
                                h2=len(hl[hl.loai_loi == "H2"]), h2_cb=hl.ma_don[hl.loai_loi == "H2"].isin(cb).sum()))
            fp = kq[kq.ma_don.isin(sai - trung_nen)]
            if len(fp):
                fp_rows.append(fp.assign(ty_le=ty_le, seed=seed))
    return pd.DataFrame(ket_qua), pd.concat(loai_rows, ignore_index=True), fp_rows, tg


def in_danh_gia(kq, lo, fp_rows, tg):
    print(f"\n(b) TẬP PHÁT TRIỂN – kịch bản A, seed {SEED_PHAT_TRIEN.start}–{SEED_PHAT_TRIEN.stop - 1} "
          f"({len(kq)} lần chạy; thời gian M1 trung bình {sum(tg) / len(tg):.3f} giây/lần, tối đa {max(tg):.3f})")
    # Recall theo loại lỗi × tỷ lệ (gộp các seed)
    r = lo.groupby(["loai_loi", "ty_le"]).bat.mean().unstack()
    r["Tổng"] = lo.groupby("loai_loi").bat.mean()
    r["n"] = lo.groupby("loai_loi").size()
    r = r.reindex(LOI)
    r.index = [f"{e} {TEN_LOI[e]}" for e in r.index]
    tong = lo.groupby("ty_le").bat.mean()
    tong["Tổng"], tong["n"] = lo.bat.mean(), len(lo)
    r.loc["Tất cả loại"] = tong
    print("Recall theo loại lỗi (cột = tỷ lệ chèn lỗi):")
    print(r.round(3).to_string())

    print("\nRecall theo mức độ khó (gộp 3 tỷ lệ):")
    m = lo.groupby(["loai_loi", "muc_do"]).bat.mean().unstack().reindex(LOI)
    print(m.round(3).to_string())

    s = kq.groupby("ty_le")[["so_loi", "canh_bao", "dung", "sai", "sai_trung_nen", "h1", "h1_cb", "h2", "h2_cb"]].sum()
    s.loc["Tổng"] = s.sum()
    s["precision"] = s.dung / s.canh_bao
    s["precision_bo_trung_nen"] = s.dung / (s.canh_bao - s.sai_trung_nen)
    s["recall"] = (lo.groupby("ty_le").bat.mean().tolist() + [lo.bat.mean()])
    s["ty_le_cb_H1"] = s.h1_cb / s.h1
    s["ty_le_cb_H2"] = s.h2_cb / s.h2
    print("\nPrecision, recall tổng và tỷ lệ cảnh báo trên bất thường hợp lệ (gộp seed):")
    print(s.round(3).to_string())
    if fp_rows:
        fp = pd.concat(fp_rows)
        print(f"\nBáo động giả ngoài nhóm đơn lặp nền: {len(fp)} lượt; theo lý do:")
        print(fp.ly_do.value_counts().to_string())
    else:
        print("\nKhông có báo động giả nào ngoài nhóm đơn lặp sẵn có trong dữ liệu nền.")


def main():
    cfg = load_config()
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    base = load_base(cfg)
    tc = tao_tham_chieu(base)
    print(f"M1: {len(BANG_QUY_TAC)} quy tắc\n" + BANG_QUY_TAC[["ma", "loai_loi", "muc", "ten"]].to_string(index=False))
    print()
    trung_nen = du_lieu_nen(base, tc, out)
    kq, lo, fp_rows, tg = danh_gia(base, cfg, tc, trung_nen)
    in_danh_gia(kq, lo, fp_rows, tg)


if __name__ == "__main__":
    main()
