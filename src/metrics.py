"""Đánh giá bộ phát hiện ở cấp đơn (dùng chung cho bước 04 và 05).

Quy tắc (QUY_UOC mục 6):
- Dương = đơn có nhãn la_loi == 1; H1/H2 (la_loi == 0) là âm có chủ đích, đo tỷ lệ báo động giả riêng.
- Loại khỏi tính toán các đơn có lỗi tự nhiên.
- E8 (đơn trùng): nhãn gắn vào đơn tạo sau; nếu bộ phát hiện đánh dấu đơn gốc (gia_tri_goc) thì cũng tính là
  phát hiện đúng ca đó và đơn gốc không bị tính là báo động giả. Cách làm: gộp đơn gốc vào đơn trùng
  (canh_bao = OR, diem = max) rồi bỏ đơn gốc khỏi tập đánh giá.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

LOI = ["E1", "E2", "E3", "E4", "E5", "E6", "E7", "E8", "E9", "E10"]


def _gop_e8(kq, nhan):
    """Gộp điểm/cảnh báo của đơn gốc E8 vào đơn trùng; trả về kq đã bỏ đơn gốc."""
    e8 = nhan[nhan.loai_loi == "E8"]
    if e8.empty:
        return kq
    goc = dict(zip(e8.gia_tri_goc.astype(str), e8.ma_don))      # đơn gốc -> đơn trùng
    kq = kq.copy()
    kq["_dich"] = kq.ma_don.map(goc).fillna(kq.ma_don)
    out = kq.groupby(["phuong_phap", "_dich"], sort=False).agg(diem=("diem", "max"), canh_bao=("canh_bao", "max"))
    return out.reset_index().rename(columns={"_dich": "ma_don"})


def phat_hien_theo_ca(ket_qua, nhan, natural_orders):
    """Một dòng cho mỗi (phương pháp, ca trong nhãn): loai_loi, muc_do, la_loi, phat_hien (bool), diem.

    Dùng để tổng hợp Recall theo loại lỗi × mức độ, hoặc tỷ lệ cảnh báo trên H1/H2.
    """
    nat = set(natural_orders)
    kq = _gop_e8(ket_qua[~ket_qua.ma_don.isin(nat)], nhan)
    ca = nhan[~nhan.ma_don.isin(nat)][["ma_don", "loai_loi", "muc_do", "la_loi"]]
    out = ca.merge(kq, on="ma_don", how="left")
    out["phat_hien"] = out.canh_bao.fillna(False).astype(bool)
    return out[["phuong_phap", "ma_don", "loai_loi", "muc_do", "la_loi", "phat_hien", "diem"]]


def theo_k(ket_qua, nhan, natural_orders, ks=(25, 50, 100, 200)):
    """Precision@k, Recall@k cho mỗi phương pháp: k đơn có điểm cao nhất (hòa điểm: theo ma_don).

    Cùng quy tắc như danh_gia (bỏ đơn lỗi tự nhiên, gộp đơn gốc E8). Trả về DataFrame phuong_phap, k, tp_k,
    precision_k, recall_k.
    """
    nat = set(natural_orders)
    kq = _gop_e8(ket_qua[~ket_qua.ma_don.isin(nat)], nhan)
    lab = nhan[~nhan.ma_don.isin(nat)]
    duong = set(lab.ma_don[lab.la_loi == 1])
    rows = []
    for pp, g in kq.groupby("phuong_phap", sort=False):
        y = g.sort_values(["diem", "ma_don"], ascending=[False, True]).ma_don.isin(duong).to_numpy()
        cs = np.cumsum(y)
        for k in ks:
            tp = int(cs[min(k, len(y)) - 1])
            rows.append(dict(phuong_phap=pp, k=k, tp_k=tp, precision_k=tp / k,
                             recall_k=tp / len(duong) if duong else np.nan))
    return pd.DataFrame(rows)


def danh_gia(ket_qua, nhan, natural_orders):
    """Chỉ số cấp đơn cho MỘT lần chạy; trả về DataFrame một dòng cho mỗi phuong_phap trong ket_qua.

    ket_qua: kết quả của một hoặc nhiều bộ phát hiện (cột ma_don, phuong_phap, diem, canh_bao, ...) trên h.
    nhan: bảng nhãn của lần chạy (inject.chay). natural_orders: tập mã đơn có lỗi tự nhiên (base.natural.ma_don).
    Cột: n_don, n_duong, n_canh_bao, tp, fp, precision, recall, f1, pr_auc, R_E1..R_E10 (NaN nếu không có ca),
    R_de, R_kho, n_H1, fp_H1, n_H2, fp_H2 (tỷ lệ cảnh báo trên H1/H2), ty_le_canh_bao.
    """
    nat = set(natural_orders)
    kq = _gop_e8(ket_qua[~ket_qua.ma_don.isin(nat)], nhan)
    lab = nhan[~nhan.ma_don.isin(nat)]
    duong = set(lab.ma_don[lab.la_loi == 1])
    ca = phat_hien_theo_ca(ket_qua, nhan, natural_orders)
    rows = []
    for pp, g in kq.groupby("phuong_phap", sort=False):
        y = g.ma_don.isin(duong).to_numpy()
        a = g.canh_bao.astype(bool).to_numpy()
        tp, fp = int((y & a).sum()), int((~y & a).sum())
        p = tp / (tp + fp) if tp + fp else np.nan
        r = tp / y.sum() if y.sum() else np.nan
        row = dict(phuong_phap=pp, n_don=len(g), n_duong=int(y.sum()), n_canh_bao=int(a.sum()), tp=tp, fp=fp,
                   precision=p, recall=r, f1=2 * p * r / (p + r) if p and r and p + r else 0.0,
                   pr_auc=average_precision_score(y, g.diem.to_numpy()) if 0 < y.sum() < len(y) else np.nan)
        c = ca[ca.phuong_phap == pp]
        for e in LOI:
            ce = c[c.loai_loi == e]
            row[f"R_{e}"] = ce.phat_hien.mean() if len(ce) else np.nan
        for m in ("de", "kho"):
            cm = c[(c.la_loi == 1) & (c.muc_do == m)]
            row[f"R_{m}"] = cm.phat_hien.mean() if len(cm) else np.nan
        for hl in ("H1", "H2"):
            ch = c[c.loai_loi == hl]
            row[f"n_{hl}"], row[f"fp_{hl}"] = len(ch), (ch.phat_hien.mean() if len(ch) else np.nan)
        row["ty_le_canh_bao"] = a.mean()
        rows.append(row)
    return pd.DataFrame(rows)
