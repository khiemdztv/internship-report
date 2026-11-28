"""Bộ phát hiện M2 (thống kê), M3 (học máy không giám sát), M5 (so khớp gần đúng).

Giao diện chung (QUY_UOC mục 6): phat_hien_*(h, d, t, tham_chieu) -> DataFrame một dòng cho mỗi đơn trong h,
cột ma_don, phuong_phap, diem (càng cao càng đáng ngờ), canh_bao (bool), ly_do.

Nguyên tắc: chỉ học trên chính dữ liệu (h, d, t) của lần chạy, không dùng nhãn, không dùng bảng giá.
Từ `tham_chieu` chỉ dùng danh mục: hệ số quy đổi, trọng lượng/đơn vị lẻ, địa chỉ đăng ký của cửa hàng.
"""
import re

import numpy as np
import pandas as pd
from rapidfuzz import fuzz
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor

from utils import load_config, normalize_address

# ======================================================================= tham số mặc định (config.yaml: ml)
_CFG = load_config()["ml"]
_M2, _M3, _M5 = _CFG["m2"], _CFG["m3"], _CFG["m5"]
# M2 – robust z-score (Iglewicz & Hoaglin, 1993): z = 0.6745 (x − median) / MAD
M2_NGUONG_Z = _M2["nguong_z"]           # ngưỡng |z| khuyến nghị của Iglewicz & Hoaglin (3,5)
M2_MIN_QS_GIA = _M2["min_qs_gia"]       # SKU cần ≥ 3 dòng bán để lấy trung vị giá (trung vị của 3 chịu được 1 giá trị lạ)
M2_MIN_QS_SL = _M2["min_qs_sl"]         # nhóm (cửa hàng, SKU) / SKU / nhóm SKU cần ≥ 5 quan sát
M2_MIN_QS_GT = _M2["min_qs_gt"]         # cửa hàng cần ≥ 5 đơn để lấy trung vị giá trị đơn
# Sàn MAD (trên thang log). 99% SKU chỉ có một mức giá -> MAD = 0; khi đó dùng sàn để z có nghĩa:
#   giá: 0.02 -> |z| = 3.5 khi lệch ≈ 10% (log 0.104); chênh lệch giữa các mức giá hợp lệ trong dữ liệu nền
#        phần lớn 1–8% (trung vị 5,5%), nên dưới ngưỡng.
#   SL, giá trị đơn: 0.20 -> |z| = 3.5 khi gấp/giảm ≈ 2,8 lần mức điển hình.
M2_MAD_MIN_GIA = _M2["mad_min_gia"]
M2_MAD_MIN_SL = _M2["mad_min_sl"]
M2_MAD_MIN_GT = _M2["mad_min_gt"]
# Mức giá lặp lại ở ≥ 3 đơn khác nhau của cùng SKU được xem là một mức giá của bảng giá (khác vùng/thời kỳ,
# ví dụ 04HP00499 có 2 mức 114.400 và 131.600 dùng ở 53 và 71 dòng) -> không tính là bất thường. 0 = tắt.
M2_GIA_LAP_MIN = _M2["gia_lap_min"]
M2_GIA_NHOM = bool(_M2["gia_nhom"])     # SKU < 3 dòng: không lùi về giá/kg của nhóm SKU (dữ liệu nền: 13/49 dòng báo sai)
M2_SL_MOT_PHIA = bool(_M2["sl_mot_phia"])   # SL và giá trị đơn: chỉ cảnh báo phía LỚN (SL nhỏ = đơn bổ sung lẻ)

# M3 – Isolation Forest (Liu và cộng sự, 2008) và LOF (Breunig và cộng sự, 2000)
M3_CONTAMINATION = _M3["contamination"]
M3_IF_N_ESTIMATORS = _M3["if_n_estimators"]
M3_IF_MAX_SAMPLES = _M3["if_max_samples"]   # 1024 tốt hơn 256 (mặc định của Liu và cộng sự) trên tập phát triển
M3_LOF_K = _M3["lof_k"]
M3_RANDOM_STATE = _M3["random_state"]
# Bộ đặc trưng C4 (chọn trên tập phát triển, xem outputs/dev_ml_log.md): chỉ giữ đặc trưng gắn với rủi ro dữ liệu;
# bỏ các đặc trưng có biến động tự nhiên lớn (giờ tạo→giao, kg/giá trị, tỷ lệ CK, % dòng KM) vì chúng "che" bất thường.
M3_DAC_TRUNG = list(_M3["dac_trung"])

# M5 – so khớp gần đúng
M5_NGUONG_DC = _M5["nguong_dc"]             # token_sort_ratio ≥ 85 -> cùng địa chỉ, khác cách viết
M5_CUA_SO_PHUT = _M5["cua_so_phut"]         # đơn trùng: cùng cửa hàng, tạo cách nhau ≤ cửa sổ (phút)
M5_NGUONG_JACCARD = _M5["nguong_jaccard"]   # Jaccard tập SKU (kể cả cờ hàng KM)
M5_NGUONG_COSINE = _M5["nguong_cosine"]     # cosine vector số lượng lẻ

# Viết tắt địa chỉ phổ biến (áp dụng sau khi bỏ dấu, chữ thường)
VIET_TAT_DC = [(r"\bphuong\b", "p"), (r"\bquan\b", "q"), (r"\bthanh pho\b", "tp"), (r"\bho chi minh\b", "hcm"),
               (r"\btp hcm\b", "hcm"), (r"\bhcm hcm\b", "hcm")]

COLS = ["ma_don", "phuong_phap", "diem", "canh_bao", "ly_do"]


# ======================================================================= tiện ích
def _dong_ban(d):
    """Dòng hàng bán có đơn giá và số lượng dương (không phải hàng KM)."""
    return d[(d.hang_km == "N") & (d.don_gia > 0) & (d.tong_le > 0)]


def _robust_z(cap, mad_min, min_n):
    """Robust z theo chuỗi mức nhóm lùi dần.

    cap: list (tên mức, giá trị x, khóa nhóm) – các Series cùng index; mức đầu chi tiết nhất.
    Mỗi quan sát lấy mức đầu tiên mà nhóm của nó có ≥ min_n quan sát; mức cuối luôn được dùng.
    MAD hiệu dụng = max(MAD, mad_min). Trả về (z, tên mức).
    """
    idx = cap[0][1].index
    z = pd.Series(np.nan, index=idx)
    muc = pd.Series("", index=idx, dtype=object)
    for k, (ten, x, key) in enumerate(cap):
        g = x.groupby(key)
        n, med = g.transform("size"), g.transform("median")
        mad = (x - med).abs().groupby(key).transform("median")
        ok = z.isna() & x.notna() & ((n >= min_n) | (k == len(cap) - 1))
        z[ok] = 0.6745 * (x - med)[ok] / np.maximum(mad[ok], mad_min)
        muc[ok] = ten
    return z.fillna(0.0), muc


def _ket_qua(h, phuong_phap, diem, canh_bao, ly_do):
    out = pd.DataFrame({"ma_don": h.ma_don.values})
    out["phuong_phap"] = phuong_phap
    out["diem"] = out.ma_don.map(diem).fillna(0.0).astype(float)
    out["canh_bao"] = out.ma_don.map(canh_bao).fillna(False).astype(bool)
    out["ly_do"] = out.ma_don.map(ly_do).fillna("").astype(str)
    return out[COLS]


def z_dong(h, d, tham_chieu, mad_min_gia=M2_MAD_MIN_GIA, mad_min_sl=M2_MAD_MIN_SL,
           gia_lap_min=M2_GIA_LAP_MIN, gia_nhom=M2_GIA_NHOM):
    """Robust z cấp dòng: đơn giá (log, theo SKU) và số lượng (log tổng lẻ, cửa hàng–SKU → SKU → nhóm SKU)."""
    b = _dong_ban(d).copy()
    lg = np.log(b.don_gia)
    cap = [("sku", lg, b.ma_sp)]
    if gia_nhom:
        kg = b.ma_sp.map(tham_chieu.sku["kg_moi_le"])
        lg_kg = np.log(b.don_gia / kg.where(kg > 0))          # giá/kg: so được giữa các SKU cùng nhóm
        cap += [("nhom", lg_kg, b.group_sku), ("nganh", lg_kg, b.sub_division)]
    else:
        cap += [("it_dong", lg.where(lg.isna()), b.ma_sp)]    # mức cuối rỗng -> z = 0
    b["z_gia"], b["muc_gia"] = _robust_z(cap, mad_min_gia, M2_MIN_QS_GIA)
    if gia_lap_min:
        so_don = b.groupby(["ma_sp", b.don_gia.round(2)]).ma_don.transform("nunique")
        b.loc[so_don >= gia_lap_min, "z_gia"] = 0.0
    lq = np.log(b.tong_le)
    lq_chan = np.log(b.tong_le / b.ma_sp.map(tham_chieu.he_so).fillna(b.he_so))   # nhóm SKU: quy về thùng
    b["z_sl"], b["muc_sl"] = _robust_z(
        [("ch_sku", lq, b.ma_ch + "|" + b.ma_sp), ("sku", lq, b.ma_sp), ("nhom", lq_chan, b.group_sku),
         ("nganh", lq_chan, b.sub_division)],
        mad_min_sl, M2_MIN_QS_SL)
    return b


def z_gia_tri_don(h, mad_min=M2_MAD_MIN_GT):
    lv = np.log(h.tong_tien.clip(lower=1.0))
    z, _ = _robust_z([("ch", lv, h.ma_ch), ("tat_ca", lv, pd.Series("all", index=h.index))], mad_min, M2_MIN_QS_GT)
    return z


# ======================================================================= M2
def phat_hien_m2(h, d, t, tham_chieu, nguong=M2_NGUONG_Z, mad_min_gia=M2_MAD_MIN_GIA,
                 mad_min_sl=M2_MAD_MIN_SL, mad_min_gt=M2_MAD_MIN_GT, gia_lap_min=M2_GIA_LAP_MIN,
                 gia_nhom=M2_GIA_NHOM, mot_phia=M2_SL_MOT_PHIA):
    """Robust z-score: đơn giá theo SKU, số lượng theo (cửa hàng, SKU), giá trị đơn theo cửa hàng.

    Điểm đơn = max z (giá: |z|; SL, giá trị đơn: z dương nếu mot_phia) của các dòng và của giá trị đơn;
    ly_do liệt kê đặc trưng vượt ngưỡng, ví dụ "gia:04HP00392;sl:02KK00314;gt".
    """
    b = z_dong(h, d, tham_chieu, mad_min_gia, mad_min_sl, gia_lap_min, gia_nhom)
    zt = pd.Series(z_gia_tri_don(h, mad_min_gt).values, index=h.ma_don.values)
    phia = (lambda z: z.clip(lower=0)) if mot_phia else (lambda z: z.abs())
    dai = pd.concat([
        pd.DataFrame({"ma_don": b.ma_don, "z": b.z_gia.abs(), "nhan": "gia:" + b.ma_sp}),
        pd.DataFrame({"ma_don": b.ma_don, "z": phia(b.z_sl), "nhan": "sl:" + b.ma_sp}),
        pd.DataFrame({"ma_don": zt.index, "z": phia(zt).values, "nhan": "gt"}),
    ], ignore_index=True).sort_values("z", ascending=False)
    diem = dai.groupby("ma_don").z.max()
    vuot = dai[dai.z >= nguong]
    ly_do = vuot.groupby("ma_don").nhan.agg(lambda s: ";".join(dict.fromkeys(s)))
    return _ket_qua(h, "M2", diem, diem >= nguong, ly_do)


# ======================================================================= M3
def dac_trung_don(h, d, t, tham_chieu, dung_z=True):
    """Ma trận đặc trưng cấp đơn (index = ma_don), tính hoàn toàn từ dữ liệu của lần chạy.

    dung_z=True: đặc trưng giá/SL là robust z trong nhóm (như M2); False: log tỷ lệ so với trung vị nhóm.
    """
    H = h.set_index("ma_don")
    b = z_dong(h, d, tham_chieu)
    if dung_z:
        fg, fs = b.z_gia, b.z_sl
    else:
        fg = np.log(b.don_gia / b.groupby("ma_sp").don_gia.transform("median"))
        lq = np.log(b.tong_le)
        key = np.where(b.groupby(["ma_ch", "ma_sp"]).tong_le.transform("size") >= M2_MIN_QS_SL,
                       b.ma_ch + "|" + b.ma_sp, b.ma_sp)
        fs = lq - lq.groupby(key).transform("median")
    gb = pd.DataFrame({"ma_don": b.ma_don, "fg": fg.abs(), "fs": fs}).groupby("ma_don")
    X = pd.DataFrame(index=H.index)
    X["gia_lech_max"] = gb.fg.max()
    X["sl_lech_max"] = gb.fs.max()
    # SL một dòng lệch so với các dòng khác của cùng đơn (đơn lớn hợp lệ tăng đều mọi dòng; E5 chỉ một dòng)
    X["sl_lech_noi_bo"] = gb.fs.max() - gb.fs.median()
    X["gia_tri_ch"] = pd.Series(z_gia_tri_don(h).values, index=H.index)
    X["so_dong"] = np.log(d.groupby("ma_don").size().reindex(H.index).fillna(0) + 1)
    X["ty_le_ck"] = (H.chiet_khau / H.tien_san_pham.where(H.tien_san_pham > 0)).fillna(0)
    X["ty_le_dong_km"] = (d.hang_km == "Y").groupby(d.ma_don).mean()
    gio = (H.ngay_giao - H.ngay_tao).dt.total_seconds() / 3600
    X["gio_tao_giao"] = np.sign(gio) * np.log1p(gio.abs())
    X["kg_tren_gia_tri"] = np.log((H.tong_tan * 1e6 + 1) / (H.tong_tien.clip(lower=0) + 1))
    # Đối soát đơn – bảng kê CX: tổng |log| tỷ lệ SL lẻ giữa hai bảng theo (đơn, SKU)
    hs = t.ma_sp.map(tham_chieu.he_so).fillna(1)
    qt = (t.sl_chan * hs + t.sl_le).groupby([t.ma_don, t.ma_sp]).sum()
    qd = d.tong_le.groupby([d.ma_don, d.ma_sp]).sum()
    j = pd.concat([qd.rename("d"), qt.rename("t")], axis=1).fillna(0)
    X["cx_lech"] = np.log((j.t + 1) / (j.d + 1)).abs().groupby(level=0).sum()
    # Nhất quán số học tiền giữa dòng và đầu đơn (tương đối)
    ld = ((d.don_gia * d.tong_le - d.tien_truoc_ck).abs()
          + (d.tien_truoc_ck - d.chiet_khau - d.tien_sau_ck).abs()).groupby(d.ma_don).sum()
    s = d.groupby("ma_don")[["tien_truoc_ck", "tien_sau_ck"]].sum()
    lech = ((H.tien_san_pham - s.tien_truoc_ck).abs() + (H.tong_tien - s.tien_sau_ck).abs()).fillna(0) + ld
    X["so_hoc_lech"] = np.log1p(100 * lech / (H.tien_san_pham.abs() + 1))
    return X.fillna(X.median()).fillna(0.0)


def _chuan_hoa_robust(X):
    """(x − median) / thang đo; thang đo = IQR/1.349, lùi về 1.4826·MAD, rồi độ lệch chuẩn, rồi 1."""
    med = X.median()
    iqr = (X.quantile(.75) - X.quantile(.25)) / 1.349
    mad = 1.4826 * (X - med).abs().median()
    sc = iqr.where(iqr > 1e-9, mad).where(lambda s: s > 1e-9, X.std()).where(lambda s: s > 1e-9, 1.0)
    return (X - med) / sc


def _ly_do_m3(Z, top=2):
    """Hai đặc trưng có |giá trị chuẩn hóa| lớn nhất – giúp người kiểm tra biết vì sao đơn bị xếp cao."""
    A = Z.abs().to_numpy()
    cols = np.array(Z.columns)
    o = np.argsort(-A, axis=1)[:, :top]
    return pd.Series([";".join(cols[r]) for r in o], index=Z.index)


def phat_hien_m3_if(h, d, t, tham_chieu, contamination=M3_CONTAMINATION, dac_trung=None,
                    n_estimators=M3_IF_N_ESTIMATORS, max_samples=M3_IF_MAX_SAMPLES, random_state=M3_RANDOM_STATE,
                    dung_z=True):
    X = dac_trung_don(h, d, t, tham_chieu, dung_z)[dac_trung or M3_DAC_TRUNG]
    Z = _chuan_hoa_robust(X)
    m = IsolationForest(n_estimators=n_estimators, max_samples=max_samples, contamination=contamination,
                        random_state=random_state)
    m.fit(Z.to_numpy())
    diem = pd.Series(-m.score_samples(Z.to_numpy()), index=Z.index)       # cao = bất thường
    canh = pd.Series(m.predict(Z.to_numpy()) == -1, index=Z.index)
    return _ket_qua(h, "M3-IF", diem, canh, _ly_do_m3(Z))


def phat_hien_m3_lof(h, d, t, tham_chieu, contamination=M3_CONTAMINATION, dac_trung=None,
                     n_neighbors=M3_LOF_K, dung_z=True):
    X = dac_trung_don(h, d, t, tham_chieu, dung_z)[dac_trung or M3_DAC_TRUNG]
    Z = _chuan_hoa_robust(X)
    m = LocalOutlierFactor(n_neighbors=n_neighbors, contamination=contamination)
    pred = m.fit_predict(Z.to_numpy())
    diem = pd.Series(-m.negative_outlier_factor_, index=Z.index)          # LOF ≈ 1 là bình thường
    canh = pd.Series(pred == -1, index=Z.index)
    return _ket_qua(h, "M3-LOF", diem, canh, _ly_do_m3(Z))


# ======================================================================= M5
def chuan_hoa_dia_chi(s):
    """Bỏ dấu, chữ thường, bỏ ký tự đặc biệt, quy các cách viết tắt phổ biến về một dạng."""
    x = normalize_address(s)
    for a, b in VIET_TAT_DC:
        x = re.sub(a, b, x)
    return re.sub(r"\s+", " ", x).strip()


def _so_khop_dia_chi(h, tham_chieu, nguong):
    """(diem, canh_bao, ly_do) theo địa chỉ giao so với địa chỉ đăng ký của cửa hàng."""
    dk = h.ma_ch.map(tham_chieu.dia_chi_dang_ky)
    diem, canh, ly = {}, {}, {}
    for ma, g, r in zip(h.ma_don, h.dia_chi_giao, dk):
        if not isinstance(g, str) or not isinstance(r, str) or g.strip() == r.strip():
            continue
        a, b = chuan_hoa_dia_chi(g), chuan_hoa_dia_chi(r)
        sim = 100.0 if a == b else fuzz.token_sort_ratio(a, b)
        diem[ma], canh[ma] = 1 + sim / 100, True
        ly[ma] = f"DC_CACH_VIET({sim:.0f})" if sim >= nguong else f"DC_KHAC({sim:.0f})"
    return diem, canh, ly


def _gio_hang(d):
    gio = {}
    for ma, sp, km, q in zip(d.ma_don, d.ma_sp, d.hang_km, d.tong_le):
        gio.setdefault(ma, {})
        gio[ma][(sp, km)] = gio[ma].get((sp, km), 0.0) + q
    return gio


def _tuong_dong(A, B):
    ks = set(A) | set(B)
    if not ks:
        return 0.0, 0.0
    jac = len(set(A) & set(B)) / len(ks)
    va = np.array([A.get(k, 0.0) for k in ks])
    vb = np.array([B.get(k, 0.0) for k in ks])
    nn = np.linalg.norm(va) * np.linalg.norm(vb)
    return jac, (float(va @ vb / nn) if nn > 0 else 0.0)


def cap_don_trung(h, d, cua_so_phut=M5_CUA_SO_PHUT):
    """Các cặp (đơn sau, đơn trước) cùng cửa hàng, tạo cách nhau ≤ cửa sổ, kèm Jaccard SKU và cosine SL.

    Bỏ cặp có đơn đã hủy: hủy rồi tạo lại là sửa sai hợp lệ, còn đơn trùng đã hủy thì không gây hại.
    """
    k = h.loc[h.trang_thai != "Đã hủy", ["ma_don", "ma_ch", "ngay_tao"]]
    m = k.merge(k, on="ma_ch", suffixes=("", "_truoc"))
    dt = m.ngay_tao - m.ngay_tao_truoc
    sau = (dt > pd.Timedelta(0)) | ((dt == pd.Timedelta(0)) & (m.ma_don > m.ma_don_truoc))
    m["phut"] = dt.dt.total_seconds() / 60
    m = m[sau & (dt <= pd.Timedelta(minutes=cua_so_phut))].reset_index(drop=True)
    gio = _gio_hang(d)
    s = [_tuong_dong(gio.get(a, {}), gio.get(b, {})) for a, b in zip(m.ma_don, m.ma_don_truoc)]
    m["jaccard"] = [x[0] for x in s]
    m["cosine"] = [x[1] for x in s]
    return m


def phat_hien_m5(h, d, t, tham_chieu, nguong_dc=M5_NGUONG_DC, cua_so_phut=M5_CUA_SO_PHUT,
                 nguong_jaccard=M5_NGUONG_JACCARD, nguong_cosine=M5_NGUONG_COSINE):
    """(a) Địa chỉ giao khác địa chỉ đăng ký; (b) đơn trùng gần đúng – đánh dấu đơn tạo sau.

    diem: cảnh báo nằm trong [1, 2] (địa chỉ: 1 + độ tương tự/100; trùng: 1 + độ tương tự giỏ hàng),
    không cảnh báo nằm trong [0, 1) (= độ tương tự giỏ hàng cao nhất với đơn trước trong cửa sổ).
    """
    diem, canh, ly = _so_khop_dia_chi(h, tham_chieu, nguong_dc)
    m = cap_don_trung(h, d, cua_so_phut)
    if len(m):
        m["sim"] = (m.jaccard + m.cosine) / 2
        m["trung"] = (m.jaccard >= nguong_jaccard) & (m.cosine >= nguong_cosine)
        m = m.sort_values(["trung", "sim"], ascending=False).drop_duplicates("ma_don")
        for r in m.itertuples(index=False):
            dd = (1 + r.sim) if r.trung else r.sim * 0.999
            if dd > diem.get(r.ma_don, 0.0):
                diem[r.ma_don] = dd
            if r.trung:
                canh[r.ma_don] = True
                ly[r.ma_don] = ";".join(filter(None, [ly.get(r.ma_don), f"TRUNG:{r.ma_don_truoc}({r.sim:.2f})"]))
    return _ket_qua(h, "M5", pd.Series(diem, dtype=float), pd.Series(canh, dtype=bool), pd.Series(ly, dtype=object))


PHUONG_PHAP = {"M2": phat_hien_m2, "M3-IF": phat_hien_m3_if, "M3-LOF": phat_hien_m3_lof, "M5": phat_hien_m5}
