"""M1 – Bộ quy tắc nghiệp vụ kiểm tra dữ liệu đơn hàng (DMS OneTech).

Mỗi quy tắc là một kiểm tra tất định, viết từ tài liệu hướng dẫn sử dụng (HDSD) DMS OneTech hoặc từ ràng buộc
số học của báo cáo. Bộ quy tắc chỉ dùng dữ liệu của lần chạy (h, d, t) và dữ liệu danh mục `tham_chieu`
(hệ số quy đổi, danh mục % khuyến mãi, bảng ánh xạ trạng thái đồng bộ, địa chỉ đăng ký cửa hàng);
không dùng bảng giá và không dùng nhãn.

Giao diện:
- phat_hien_m1(h, d, t, tham_chieu) -> DataFrame một dòng/đơn: ma_don, phuong_phap, diem, canh_bao, ly_do
- chi_tiet_vi_pham_m1(h, d, t, tham_chieu) -> DataFrame cấp dòng: ma_don, ma_sp, ma_quy_tac, mo_ta
- BANG_QUY_TAC: DataFrame mô tả 20 quy tắc (ma, ten, nhom, loai_loi, muc, nguon)

Mọi kiểm tra được vector hóa bằng pandas (không lặp từng dòng).
"""
import numpy as np
import pandas as pd

from utils import load_config

# ---------------------------------------------------------------- tham số (config.yaml: rules)
_CFG = load_config()["rules"]
SAI_SO_TIEN = _CFG["sai_so_tien"]
SAI_SO_SL = _CFG["sai_so_sl"]
CUA_SO_TRUNG_PHUT = _CFG["cua_so_trung_phut"]
NGUONG_CANH_BAO = _CFG["nguong_canh_bao"]
TT_CAN_NGAY_GIAO = ["Đã giao", "Đã đóng"]
TT_CAN_CHUYEN_XE = ["Đang giao", "Đã giao", "Đã đóng"]
TT_DA_DONG = "Đã đóng"
TT_DA_HUY = "Đã hủy"
CHUA_SYNC = "Chưa sync"
TIEN = ["tien_truoc_ck", "chiet_khau", "tien_sau_ck"]

_QLBH = "HDSD_Quản_lý_bán_hàng.pptx"
_QLGH = "HDSD_Quản_lý_giao_hàng.pptx"

QUY_TAC = [
    # --- A. Quy đổi chẵn/lẻ
    dict(ma="R01", nhom="Quy đổi chẵn/lẻ", loai_loi="E2", muc=3,
         ten="Tổng SL quy đổi (ĐVT lẻ) = SL chẵn × hệ số quy đổi + SL lẻ",
         nguon=f"{_QLBH}, slide 11 (cột Chẵn thùng, Lẻ thùng, Tổng SL quy về ĐVT lẻ) và slide 18 (hệ thống tự tính "
               "lại tổng SL quy đổi); Bang_thuat_ngu_DMS_OneTech_FMCG.xlsx, mục 36 'Quy cách đóng gói'"),
    dict(ma="R02", nhom="Quy đổi chẵn/lẻ", loai_loi="E2", muc=2,
         ten="Hệ số quy đổi trên dòng đơn khớp danh mục sản phẩm",
         nguon="HDSD_RPT049.pptx, slide 9 (quy đổi thùng/lẻ lấy từ Danh mục hàng bán); "
               f"{_QLBH}, slide 18 (tên SP, ĐVT tự điền từ master data)"),
    # --- B. Số học tiền cấp dòng
    dict(ma="R03", nhom="Số học tiền dòng", loai_loi="E3", muc=3,
         ten="Thành tiền trước chiết khấu = đơn giá × tổng SL lẻ",
         nguon=f"Ràng buộc số học của báo cáo chi tiết đơn hàng; {_QLBH}, slide 11 ('Thành tiền: số tiền tính "
               "theo SL nhân đơn giá, chưa áp dụng chiết khấu'); Bang_thuat_ngu, mục 53"),
    dict(ma="R04", nhom="Số học tiền dòng", loai_loi="E3", muc=3,
         ten="Tiền sau chiết khấu = thành tiền − chiết khấu",
         nguon=f"Ràng buộc số học của báo cáo chi tiết đơn hàng; {_QLBH}, slide 11 ('Tổng tiền = Thành tiền – "
               "Chiết khấu'); Bang_thuat_ngu, mục 54"),
    # --- C. Số học tiền cấp đơn
    dict(ma="R05", nhom="Số học tiền đầu đơn", loai_loi="E3", muc=2,
         ten="Tổng thành tiền đầu đơn = tổng thành tiền các dòng",
         nguon=f"Ràng buộc số học của báo cáo Danh sách đơn hàng bán theo NPP; {_QLBH}, slide 11 (dòng 'Tổng số "
               "tiền đơn hàng' tự cộng) và slide 12 (Tổng thành tiền trên header)"),
    dict(ma="R06", nhom="Số học tiền đầu đơn", loai_loi="E3", muc=2,
         ten="Tổng chiết khấu đầu đơn = tổng chiết khấu các dòng",
         nguon=f"Ràng buộc số học của báo cáo Danh sách đơn hàng bán theo NPP; {_QLBH}, slide 11 và slide 12 "
               "(Tổng chiết khấu)"),
    dict(ma="R07", nhom="Số học tiền đầu đơn", loai_loi="E3", muc=3,
         ten="Tổng tiền đơn = tổng tiền sau CK các dòng = tổng thành tiền − tổng chiết khấu",
         nguon=f"Ràng buộc số học của báo cáo Danh sách đơn hàng bán theo NPP; {_QLBH}, slide 12 ('Tổng tiền đơn "
               "hàng = Thành tiền – Chiết khấu')"),
    # --- D. Đối soát đơn – bảng kê chuyến xe
    dict(ma="R08", nhom="Đối soát đơn – chuyến xe", loai_loi="E1", muc=3,
         ten="Dòng hàng trên đơn phải có trên bảng kê chọn hàng theo chuyến xe",
         nguon=f"{_QLBH}, slide 28 (RPT006 – Bảng kê chọn hàng xuất theo NVGH dùng kiểm tra đơn hàng/CX/SL "
               "chẵn, lẻ/tiền); Issue_04_0509.xlsx"),
    dict(ma="R09", nhom="Đối soát đơn – chuyến xe", loai_loi="E1", muc=3,
         ten="Dòng hàng trên bảng kê chuyến xe phải có trên đơn",
         nguon=f"{_QLBH}, slide 28 (RPT006); Issue_04_0509.xlsx, dòng 8 và 11 (SL trên CX lớn hơn SL trên đơn)"),
    dict(ma="R10", nhom="Đối soát đơn – chuyến xe", loai_loi="E1", muc=3,
         ten="SL chẵn, SL lẻ của từng mã hàng trên đơn khớp bảng kê chuyến xe",
         nguon="Issue_04_0509.xlsx, dòng 2–11 (SL trên đơn 6 → SL trên CX 0; 24 → 12); "
               f"{_QLBH}, slide 28 (RPT006)"),
    # --- E. Luồng trạng thái – thời gian
    dict(ma="R11", nhom="Trạng thái – thời gian", loai_loi="E6", muc=3,
         ten="Đơn 'Đã giao'/'Đã đóng' phải có ngày giao; đơn 'Đã đóng' phải có ngày đóng",
         nguon=f"{_QLGH}, slide 28 (xác nhận giao thành công → đơn 'Đã giao'), slide 29 và 34 (chỉ đóng khi "
               "chuyến xe 'Đã hoàn thành' → đơn 'Đã đóng')"),
    dict(ma="R12", nhom="Trạng thái – thời gian", loai_loi="E6", muc=3,
         ten="Trình tự thời gian: ngày tạo ≤ ngày giao ≤ ngày đóng",
         nguon=f"{_QLGH}, slide 5–6 (trình tự Tạo CX → Xác nhận → Xuất hàng → Giao thành công → Đã đóng); "
               f"{_QLBH}, slide 4 (ngày giao dự kiến = D+1 sau ngày tạo đơn)"),
    dict(ma="R13", nhom="Trạng thái – thời gian", loai_loi="E6", muc=2,
         ten="Đơn 'Đang giao'/'Đã giao'/'Đã đóng' phải gắn mã chuyến xe",
         nguon=f"{_QLBH}, slide 24 (chỉ tạo CX cho đơn 'Đã gửi đơn'); {_QLGH}, slide 19 (xác nhận CX → đơn "
               "'Chờ giao'), slide 22 (xuất hàng → 'Đang giao hàng')"),
    # --- F. Đồng bộ trạng thái SFA – NPP
    dict(ma="R14", nhom="Đồng bộ trạng thái", loai_loi="E7", muc=2,
         ten="Cặp (trạng thái đơn, trạng thái SO phía NPP) phải thuộc bảng ánh xạ trạng thái",
         nguon=f"{_QLBH}, slide 9 (bảng đối chiếu trạng thái OneTech ↔ Siebel); Process_Compare report.xlsm, "
               "sheet Summary và Detail (cột 'Trạng thái SO NPP')"),
    dict(ma="R15", nhom="Đồng bộ trạng thái", loai_loi="E7", muc=2,
         ten="Đơn chưa được đồng bộ sang phân hệ NPP ('Chưa sync')",
         nguon="Process_Compare report.xlsm, sheet Detail (1.113 SO 'Chưa sync': 415 'Chờ xác nhận', "
               "680 'Hủy bởi ĐDKD', 18 'Đã gửi đơn')"),
    # --- G. Khuyến mãi
    dict(ma="R16", nhom="Khuyến mãi", loai_loi="E9", muc=3,
         ten="Hàng khuyến mãi (KM = Y) phải có đơn giá và thành tiền bằng 0",
         nguon=f"{_QLBH}, slide 11 (KM = Y: hàng tặng kèm theo CTKM); HDSD_Reject_Khuyen_Mai.pdf, trang 2 "
               "(hàng tặng/free item); Siebel_M1_Claim_v1.4.pdf, trang 22 (hàng KM quy ra tiền để claim riêng)"),
    dict(ma="R17", nhom="Khuyến mãi", loai_loi="E9", muc=2,
         ten="Tỷ lệ % khuyến mãi trên dòng thuộc danh mục mức % của CTKM đang chạy",
         nguon=f"{_QLBH}, slide 20 (chỉ nạp CTKM đang 'Hoạt động', các mức KM theo chương trình) và slide 13 "
               "(Mức đạt); HDSD_Reject_Khuyen_Mai.pdf, trang 6 (KM áp dụng theo từng CTKM)"),
    dict(ma="R18", nhom="Khuyến mãi", loai_loi="E9", muc=2,
         ten="Chiết khấu dòng không âm và không vượt thành tiền",
         nguon=f"{_QLBH}, slide 20 và slide 36 ('Tổng trả thưởng > tổng tiền đơn' → hệ thống báo lỗi)"),
    # --- H. Trùng đơn, danh mục cửa hàng
    dict(ma="R19", nhom="Đơn trùng", loai_loi="E8", muc=3,
         ten=f"Đơn trùng: cùng cửa hàng, cùng giỏ hàng (mã SP + SL), tạo cách đơn trước ≤ {CUA_SO_TRUNG_PHUT} phút",
         nguon=f"Suy luận nghiệp vụ; {_QLBH}, slide 5 (nguồn đơn WINCARE đồng bộ từ app bán hàng) và slide 36 "
               "(mạng không ổn định gây bất đồng bộ với Wincare)"),
    dict(ma="R20", nhom="Danh mục cửa hàng", loai_loi="E10", muc=1,
         ten="Địa chỉ giao hàng phải trùng khớp địa chỉ đăng ký trong danh mục cửa hàng",
         nguon=f"{_QLBH}, slide 12 (địa chỉ giao hàng là địa chỉ thực tế NPP giao đến) và slide 5 (lọc đơn theo "
               "Tỉnh/TP – Phường/Xã và địa chỉ giao hàng)"),
]
BANG_QUY_TAC = pd.DataFrame(QUY_TAC)[["ma", "ten", "nhom", "loai_loi", "muc", "nguon"]]
MUC = dict(zip(BANG_QUY_TAC.ma, BANG_QUY_TAC.muc))
COT_CHI_TIET = ["ma_don", "ma_sp", "ma_quy_tac", "mo_ta"]


# ---------------------------------------------------------------- tiện ích
def _so(s):
    """Định dạng số: số nguyên có dấu chấm ngăn cách hàng nghìn, số lẻ giữ phần thập phân."""
    return s.map(lambda v: "trống" if pd.isna(v) else f"{v:,.0f}".replace(",", ".") if float(v).is_integer()
                 else f"{v:,.2f}".replace(",", "_").replace(".", ",").replace("_", "."))


def _tg(s):
    return s.dt.strftime("%d/%m/%Y %H:%M").fillna("trống")


def _vp(ma, df, mask, mo_ta, ma_sp=None):
    """Đóng gói vi phạm của một quy tắc thành DataFrame chuẩn."""
    x = df[mask]
    if x.empty:
        return pd.DataFrame(columns=COT_CHI_TIET)
    sp = x["ma_sp"] if ma_sp is None and "ma_sp" in x else (ma_sp if ma_sp is not None else np.nan)
    if isinstance(sp, pd.Series):
        sp = sp.values
    return pd.DataFrame({"ma_don": x["ma_don"].values, "ma_sp": sp, "ma_quy_tac": ma,
                         "mo_ta": (mo_ta(x) if callable(mo_ta) else mo_ta)})


def _thieu(s):
    return s.isna() | (s.astype(str).str.strip() == "")


# ---------------------------------------------------------------- các nhóm quy tắc
def _quy_doi(d, tc):
    out = []
    m = (d.sl_chan * d.he_so + d.sl_le - d.tong_le).abs() > SAI_SO_SL
    out.append(_vp("R01", d, m, lambda x: "Tổng SL lẻ " + _so(x.tong_le) + " ≠ " + _so(x.sl_chan) + "×"
                   + _so(x.he_so) + " + " + _so(x.sl_le)))
    hs = d.ma_sp.map(tc.he_so)
    m = hs.isna() | ((hs - d.he_so).abs() > SAI_SO_SL)
    out.append(_vp("R02", d.assign(hs_dm=hs), m, lambda x: "Hệ số trên dòng " + _so(x.he_so)
                   + ", danh mục " + _so(x.hs_dm)))
    return out


def _tien_dong(d):
    out = []
    tinh = d.don_gia * d.tong_le
    m = (tinh - d.tien_truoc_ck).abs() > SAI_SO_TIEN
    out.append(_vp("R03", d.assign(_t=tinh), m, lambda x: "Thành tiền " + _so(x.tien_truoc_ck) + " ≠ "
                   + _so(x.don_gia) + "×" + _so(x.tong_le) + " = " + _so(x._t)))
    tinh = d.tien_truoc_ck - d.chiet_khau
    m = (tinh - d.tien_sau_ck).abs() > SAI_SO_TIEN
    out.append(_vp("R04", d.assign(_t=tinh), m, lambda x: "Tiền sau CK " + _so(x.tien_sau_ck)
                   + " ≠ thành tiền − CK = " + _so(x._t)))
    return out


def _tien_dau_don(h, d):
    g = d.groupby("ma_don")[TIEN].sum()
    x = h[["ma_don", "tien_san_pham", "chiet_khau", "tong_tien"]].join(g, on="ma_don", rsuffix="_dong")
    x[["tien_truoc_ck", "chiet_khau_dong", "tien_sau_ck"]] = x[["tien_truoc_ck", "chiet_khau_dong",
                                                                 "tien_sau_ck"]].fillna(0.0)
    out = []
    m = (x.tien_san_pham - x.tien_truoc_ck).abs() > SAI_SO_TIEN
    out.append(_vp("R05", x, m, lambda y: "Tổng thành tiền đầu đơn " + _so(y.tien_san_pham) + " ≠ tổng dòng "
                   + _so(y.tien_truoc_ck), ma_sp=np.nan))
    m = (x.chiet_khau - x.chiet_khau_dong).abs() > SAI_SO_TIEN
    out.append(_vp("R06", x, m, lambda y: "Tổng CK đầu đơn " + _so(y.chiet_khau) + " ≠ tổng dòng "
                   + _so(y.chiet_khau_dong), ma_sp=np.nan))
    m = ((x.tong_tien - x.tien_sau_ck).abs() > SAI_SO_TIEN) | \
        ((x.tong_tien - (x.tien_san_pham - x.chiet_khau)).abs() > SAI_SO_TIEN)
    out.append(_vp("R07", x, m, lambda y: "Tổng tiền đơn " + _so(y.tong_tien) + "; tổng dòng "
                   + _so(y.tien_sau_ck) + "; thành tiền − CK = " + _so(y.tien_san_pham - y.chiet_khau),
                   ma_sp=np.nan))
    return out


def _doi_soat_cx(d, t):
    k = ["ma_don", "ma_sp"]
    a = d.groupby(k)[["sl_chan", "sl_le"]].sum()
    b = t.groupby(k)[["sl_chan", "sl_le"]].sum()
    j = a.join(b, how="outer", lsuffix="_don", rsuffix="_cx")
    co_don, co_cx = j.sl_chan_don.notna(), j.sl_chan_cx.notna()
    j = j.reset_index()
    out = [
        _vp("R08", j, (co_don & ~co_cx).values, lambda x: "Đơn " + _so(x.sl_chan_don) + "/" + _so(x.sl_le_don)
            + " (chẵn/lẻ) nhưng không có trên bảng kê CX"),
        _vp("R09", j, (~co_don & co_cx).values, lambda x: "Bảng kê CX " + _so(x.sl_chan_cx) + "/"
            + _so(x.sl_le_cx) + " (chẵn/lẻ) nhưng không có trên đơn"),
    ]
    m = (co_don & co_cx).values & (((j.sl_chan_don - j.sl_chan_cx).abs() > SAI_SO_SL)
                                   | ((j.sl_le_don - j.sl_le_cx).abs() > SAI_SO_SL)).values
    out.append(_vp("R10", j, m, lambda x: "Đơn " + _so(x.sl_chan_don) + "/" + _so(x.sl_le_don) + " ≠ CX "
                   + _so(x.sl_chan_cx) + "/" + _so(x.sl_le_cx) + " (chẵn/lẻ)"))
    return out


def _trang_thai_thoi_gian(h):
    out = []
    m1 = h.trang_thai.isin(TT_CAN_NGAY_GIAO) & h.ngay_giao.isna()
    m2 = (h.trang_thai == TT_DA_DONG) & h.ngay_dong.isna()
    out.append(_vp("R11", h, m1 | m2, lambda x: "Trạng thái '" + x.trang_thai + "' nhưng thiếu "
                   + np.where(x.ngay_giao.isna(), "ngày giao", "ngày đóng"), ma_sp=np.nan))
    m = (h.ngay_giao < h.ngay_tao) | (h.ngay_dong < h.ngay_giao) | (h.ngay_dong < h.ngay_tao)
    out.append(_vp("R12", h, m, lambda x: "Ngày tạo " + _tg(x.ngay_tao) + ", ngày giao " + _tg(x.ngay_giao)
                   + ", ngày đóng " + _tg(x.ngay_dong), ma_sp=np.nan))
    m = h.trang_thai.isin(TT_CAN_CHUYEN_XE) & _thieu(h.ma_cx)
    out.append(_vp("R13", h, m, lambda x: "Trạng thái '" + x.trang_thai + "' nhưng không có mã chuyến xe",
                   ma_sp=np.nan))
    return out


def _dong_bo(h, tc):
    if "trang_thai_npp" not in h:
        return []
    cap = pd.MultiIndex.from_arrays([h.trang_thai, h.trang_thai_npp])
    hop_le = cap.isin(list(tc.cap_trang_thai_hop_le))
    chua = h.trang_thai_npp == CHUA_SYNC
    mo_ta = lambda x: "SFA '" + x.trang_thai + "' – NPP '" + x.trang_thai_npp.fillna("trống") + "'"
    return [_vp("R14", h, ~hop_le & ~chua, mo_ta, ma_sp=np.nan),
            _vp("R15", h, chua, mo_ta, ma_sp=np.nan)]


def _khuyen_mai(d, tc):
    out = []
    km = d.hang_km == "Y"
    m = km & ((d.don_gia > 0) | (d.tien_truoc_ck.abs() > SAI_SO_TIEN) | (d.tien_sau_ck.abs() > SAI_SO_TIEN))
    out.append(_vp("R16", d, m, lambda x: "Hàng KM có đơn giá " + _so(x.don_gia) + ", thành tiền "
                   + _so(x.tien_truoc_ck)))
    m = (d.pct_km > 0) & ~d.pct_km.isin(list(tc.pct_km_hop_le))
    out.append(_vp("R17", d, m, lambda x: "Mức KM " + _so(x.pct_km) + "% không có trong danh mục CTKM"))
    m = (d.chiet_khau < -SAI_SO_TIEN) | (d.chiet_khau > d.tien_truoc_ck + SAI_SO_TIEN)
    out.append(_vp("R18", d, m, lambda x: "Chiết khấu " + _so(x.chiet_khau) + " ngoài khoảng [0; thành tiền "
                   + _so(x.tien_truoc_ck) + "]"))
    return out


def _don_trung(h, d):
    """Đơn tạo sau trùng giỏ hàng với đơn trước của cùng cửa hàng trong cửa sổ thời gian (bỏ đơn đã hủy)."""
    dd = d.sort_values(["ma_don", "ma_sp", "hang_km", "tong_le"])
    gio = (dd.ma_sp + ":" + dd.hang_km + ":" + dd.tong_le.astype(str)).groupby(dd.ma_don).agg("|".join)
    x = h.loc[h.trang_thai != TT_DA_HUY, ["ma_don", "ma_ch", "ngay_tao"]]
    x = x.assign(gio=x.ma_don.map(gio)).dropna(subset=["gio"]).sort_values(["ngay_tao", "ma_don"])
    g = x.groupby(["ma_ch", "gio"], sort=False)
    x = x.assign(don_truoc=g.ma_don.shift(), cach=x.ngay_tao - g.ngay_tao.shift())
    m = x.cach.notna() & (x.cach <= pd.Timedelta(minutes=CUA_SO_TRUNG_PHUT))
    return [_vp("R19", x, m, lambda y: "Trùng giỏ hàng với đơn " + y.don_truoc + " tạo trước "
                + (y.cach.dt.total_seconds() / 60).round(1).astype(str).str.replace(".", ",", regex=False)
                + " phút", ma_sp=np.nan)]


def _dia_chi(h, tc):
    dk = h.ma_ch.map(tc.dia_chi_dang_ky)
    m = dk.notna() & (h.dia_chi_giao.fillna("") != dk)
    return [_vp("R20", h.assign(dk=dk), m, lambda x: "Địa chỉ giao '" + x.dia_chi_giao.fillna("trống")
                + "' ≠ đăng ký '" + x.dk + "'", ma_sp=np.nan)]


# ---------------------------------------------------------------- giao diện
def chi_tiet_vi_pham_m1(h, d, t, tham_chieu):
    """Danh sách vi phạm cấp dòng: ma_don, ma_sp (trống nếu quy tắc cấp đơn), ma_quy_tac, mo_ta."""
    parts = (_quy_doi(d, tham_chieu) + _tien_dong(d) + _tien_dau_don(h, d) + _doi_soat_cx(d, t)
             + _trang_thai_thoi_gian(h) + _dong_bo(h, tham_chieu) + _khuyen_mai(d, tham_chieu)
             + _don_trung(h, d) + _dia_chi(h, tham_chieu))
    parts = [p for p in parts if not p.empty]
    if not parts:
        return pd.DataFrame(columns=COT_CHI_TIET)
    return pd.concat(parts, ignore_index=True)[COT_CHI_TIET]


def phat_hien_m1(h, d, t, tham_chieu):
    """M1: một dòng cho mỗi đơn trong h.

    diem = tổng mức nghiêm trọng (1–3) của các quy tắc bị vi phạm (mỗi quy tắc tính một lần/đơn);
    canh_bao = diem >= NGUONG_CANH_BAO; ly_do = mã quy tắc nối bằng ';'.
    """
    v = chi_tiet_vi_pham_m1(h, d, t, tham_chieu)[["ma_don", "ma_quy_tac"]].drop_duplicates()
    v = v.sort_values("ma_quy_tac").assign(muc=lambda x: x.ma_quy_tac.map(MUC))
    g = v.groupby("ma_don").agg(diem=("muc", "sum"), ly_do=("ma_quy_tac", ";".join))
    out = h[["ma_don"]].join(g, on="ma_don")
    out["diem"] = out.diem.fillna(0).astype(float)
    out["ly_do"] = out.ly_do.fillna("")
    out["phuong_phap"] = "M1"
    out["canh_bao"] = out.diem >= NGUONG_CANH_BAO
    return out[["ma_don", "phuong_phap", "diem", "canh_bao", "ly_do"]].reset_index(drop=True)
