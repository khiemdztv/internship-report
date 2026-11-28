"""M4 – Mô hình kết hợp hai tầng và hàm chạy toàn bộ các bộ phát hiện.

Tầng 1 – đơn vi phạm ít nhất một quy tắc M1: cảnh báo chắc chắn, xếp trước, theo tổng mức nghiêm trọng.
Tầng 2 – các đơn còn lại: điểm của mỗi phương pháp con (M2, M3-IF, M3-LOF, M5) được quy về thứ hạng phần trăm
trong lần chạy (0–1, cao = đáng ngờ hơn mọi đơn khác), rồi gộp bằng `cach_gop` (max hoặc trung bình có trọng số);
cảnh báo khi điểm gộp >= `nguong_tang2`. Tham số trong config.yaml (ml.m4), chọn trên tập phát triển
(outputs/dev_m4_log.md).

Thang `diem` của M4 (càng cao càng đáng ngờ, cho đúng thứ tự xử lý):
- tầng 1: diem = 1 + điểm M1 + s, với điểm M1 = tổng mức nghiêm trọng (>= 1) và s = điểm gộp tầng 2 (0–1) để
  phân xử các đơn cùng điểm M1 -> diem >= 2;
- tầng 2 và đơn không cảnh báo: diem = s thuộc [0, 1].
Vì vậy tang = 1 khi diem >= 2 (xem `tang_m4`).

Giao diện (QUY_UOC mục 6):
- phat_hien_m4(h, d, t, tham_chieu, ket_qua=None) -> DataFrame ma_don, phuong_phap='M4', diem, canh_bao, ly_do
- chay_tat_ca(h, d, t, tham_chieu, thoi_gian=None) -> DataFrame gộp dọc M1, M2, M3-IF, M3-LOF, M5, M4
"""
import time

import numpy as np
import pandas as pd

import detect_ml as dm
from rules import phat_hien_m1
from utils import load_config

_CFG = load_config()["ml"]["m4"]
THANH_PHAN = list(_CFG["thanh_phan"])
TRONG_SO = dict(_CFG["trong_so"])
CACH_GOP = _CFG["cach_gop"]
NGUONG_TANG2 = float(_CFG["nguong_tang2"])
HANG_TRONG_TANG2 = bool(_CFG["hang_trong_tang2"])

PHUONG_PHAP_CON = {"M1": phat_hien_m1, **dm.PHUONG_PHAP}      # M1, M2, M3-IF, M3-LOF, M5
THU_TU = ["M1", "M2", "M3-IF", "M3-LOF", "M5", "M4"]
COLS = ["ma_don", "phuong_phap", "diem", "canh_bao", "ly_do"]


def _tach(ket_qua):
    """ket_qua (DataFrame dài hoặc dict tên -> DataFrame) -> dict tên -> DataFrame index ma_don."""
    if ket_qua is None:
        return {}
    if isinstance(ket_qua, dict):
        return {k: v.set_index("ma_don") for k, v in ket_qua.items()}
    return {k: g.set_index("ma_don") for k, g in ket_qua.groupby("phuong_phap", sort=False)}


def thu_hang_phan_tram(diem):
    """Thứ hạng phần trăm trong lần chạy: (thứ hạng trung bình khi hòa) / n, thuộc (0, 1]."""
    return diem.rank(method="average", pct=True)


def diem_tang2(con, thanh_phan=None, trong_so=None, cach_gop=None, pham_vi=None):
    """Điểm gộp (0–1) từ thứ hạng phần trăm của các phương pháp con; trả về (s, bảng thứ hạng).

    pham_vi: mặt nạ bool các đơn dùng để xếp hạng (mặc định: mọi đơn). Đơn ngoài phạm vi nhận thứ hạng tính
    như thể được chèn vào phạm vi (= tỷ lệ đơn trong phạm vi có điểm <= điểm của nó).
    """
    thanh_phan = thanh_phan or THANH_PHAN
    trong_so = trong_so or TRONG_SO
    cach_gop = cach_gop or CACH_GOP
    if pham_vi is None or pham_vi.all():
        R = pd.DataFrame({m: thu_hang_phan_tram(con[m].diem) for m in thanh_phan})
    else:
        R = {}
        for m in thanh_phan:
            x = con[m].diem.fillna(0.0)
            r = thu_hang_phan_tram(x[pham_vi])
            ref = np.sort(x[pham_vi].to_numpy())
            ngoai = np.searchsorted(ref, x[~pham_vi].to_numpy(), side="right") / max(len(ref), 1)
            R[m] = pd.concat([r, pd.Series(ngoai, index=x.index[~pham_vi])]).reindex(x.index)
        R = pd.DataFrame(R)
    if cach_gop == "max":
        s = R.max(axis=1)
    elif cach_gop == "tb":
        w = pd.Series({m: trong_so.get(m, 1.0) for m in thanh_phan})
        s = (R * w).sum(axis=1) / w.sum()
    else:
        raise ValueError(f"cach_gop không hợp lệ: {cach_gop}")
    return s, R


def phat_hien_m4(h, d, t, tham_chieu, ket_qua=None, thanh_phan=None, trong_so=None, cach_gop=None,
                 nguong_tang2=None, hang_trong_tang2=None):
    """M4: một dòng cho mỗi đơn trong h. `ket_qua`: kết quả các phương pháp con đã tính (tái dùng nếu có)."""
    thanh_phan = thanh_phan or THANH_PHAN
    nguong = NGUONG_TANG2 if nguong_tang2 is None else nguong_tang2
    hang_t2 = HANG_TRONG_TANG2 if hang_trong_tang2 is None else hang_trong_tang2
    con = _tach(ket_qua)
    for m in ["M1"] + thanh_phan:
        if m not in con:
            con[m] = PHUONG_PHAP_CON[m](h, d, t, tham_chieu).set_index("ma_don")
    idx = pd.Index(h.ma_don.values)
    con = {m: v.reindex(idx) for m, v in con.items()}

    m1 = con["M1"]
    t1 = m1.canh_bao.fillna(False).astype(bool)
    s, R = diem_tang2(con, thanh_phan, trong_so, cach_gop, pham_vi=~t1 if hang_t2 else None)
    t2 = ~t1 & (s >= nguong)
    diem = np.where(t1, 1.0 + m1.diem.fillna(0.0) + s, s)

    # Lý do: quy tắc M1 (tầng 1) + phương pháp con tự cảnh báo hoặc có thứ hạng vượt ngưỡng tầng 2
    phan = [np.where(t1, "M1:" + m1.ly_do.fillna("").astype(str), "")]
    for m in thanh_phan:
        c = con[m]
        noi = c.canh_bao.fillna(False).astype(bool) | (R[m] >= nguong)
        ld = c.ly_do.fillna("").astype(str)
        phan.append(np.where(noi, m + ":" + np.where(ld == "", "điểm cao", ld), ""))
    ly_do = [" | ".join(p for p in parts if p) for parts in zip(*phan)]
    out = pd.DataFrame({"ma_don": idx, "phuong_phap": "M4", "diem": diem.astype(float),
                        "canh_bao": (t1 | t2).to_numpy(), "ly_do": ly_do})
    out.loc[~out.canh_bao, "ly_do"] = ""
    return out[COLS].reset_index(drop=True)


def tang_m4(diem):
    """Tầng của đơn theo điểm M4: 1 nếu diem >= 2 (vi phạm quy tắc), còn lại 2 (cần xét thêm cờ canh_bao)."""
    return np.where(np.asarray(diem) >= 2, 1, 2)


def chay_tat_ca(h, d, t, tham_chieu, thoi_gian=None):
    """Chạy M1, M2, M3-IF, M3-LOF, M5 rồi M4 (tái dùng kết quả con); trả về DataFrame gộp dọc (cột COLS).

    thoi_gian: dict tùy chọn, được ghi số giây chạy của từng phương pháp (M4 = chỉ phần gộp).
    """
    kq = {}
    for ten, f in PHUONG_PHAP_CON.items():
        t0 = time.perf_counter()
        kq[ten] = f(h, d, t, tham_chieu)
        if thoi_gian is not None:
            thoi_gian[ten] = time.perf_counter() - t0
    t0 = time.perf_counter()
    kq["M4"] = phat_hien_m4(h, d, t, tham_chieu, ket_qua=kq)
    if thoi_gian is not None:
        thoi_gian["M4"] = time.perf_counter() - t0
    return pd.concat([kq[m][COLS] for m in THU_TU], ignore_index=True)
