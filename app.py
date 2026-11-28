"""Bảng cảnh báo sai lệch dữ liệu đơn hàng – DMS OneTech (Inter-K).

Sản phẩm ứng dụng của đề tài: nhân viên triển khai (NVTK) dùng mỗi ngày để kiểm tra dữ liệu đơn hàng của NPP.
Chạy từ thư mục project:

    streamlit run app.py

Nguồn dữ liệu: dữ liệu nền (xuất DMS, đã ẩn danh), dữ liệu thực nghiệm (inject.chay) hoặc 3 tệp CSV tải lên.
Phát hiện: combine.chay_tat_ca (M1, M2, M3-IF, M3-LOF, M5, M4 hai tầng).
"""
import io
import sys
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from combine import chay_tat_ca, NGUONG_TANG2  # noqa: E402
from inject import DATES, LOI, TEN_LOI, chay, load_base  # noqa: E402
from rules import BANG_QUY_TAC, chi_tiet_vi_pham_m1  # noqa: E402
from tham_chieu import ThamChieu, tao_tham_chieu  # noqa: E402
from utils import load_config  # noqa: E402

st.set_page_config(page_title="Cảnh báo sai lệch dữ liệu đơn hàng", page_icon=":material/fact_check:",
                   layout="wide", initial_sidebar_state="expanded")

# ======================================================================= danh mục hiển thị
TEN_PP = {
    "M4": "M4 – Kết hợp hai tầng (khuyến nghị)",
    "M1": "M1 – Quy tắc nghiệp vụ",
    "M2": "M2 – Thống kê (robust z-score)",
    "M3-IF": "M3 – Isolation Forest",
    "M3-LOF": "M3 – LOF",
    "M5": "M5 – So khớp gần đúng",
}
THU_TU_PP = ["M1", "M2", "M3-IF", "M3-LOF", "M5", "M4"]
TEN_QT = dict(zip(BANG_QUY_TAC.ma, BANG_QUY_TAC.ten))
NHOM_QT = dict(zip(BANG_QUY_TAC.ma, BANG_QUY_TAC.nhom))
MUC_QT = dict(zip(BANG_QUY_TAC.ma, BANG_QUY_TAC.muc))
# Nhãn ngắn của vi phạm (dùng trong danh sách; tên đầy đủ lấy từ BANG_QUY_TAC ở trang chi tiết và tệp xuất)
VI_PHAM_NGAN = {
    "R01": "Sai quy đổi chẵn/lẻ (tổng SL lẻ)", "R02": "Hệ số quy đổi khác danh mục",
    "R03": "Thành tiền ≠ đơn giá × SL", "R04": "Tiền sau CK ≠ thành tiền − CK",
    "R05": "Tổng thành tiền đầu đơn ≠ tổng dòng", "R06": "Tổng CK đầu đơn ≠ tổng dòng",
    "R07": "Tổng tiền đơn không khớp", "R08": "Dòng hàng không có trên bảng kê CX",
    "R09": "Bảng kê CX có dòng không có trên đơn", "R10": "SL chẵn/lẻ trên đơn lệch bảng kê CX",
    "R11": "Thiếu ngày giao/ngày đóng", "R12": "Sai trình tự ngày tạo – giao – đóng",
    "R13": "Đơn đang/đã giao nhưng thiếu mã CX", "R14": "Trạng thái SFA – NPP không khớp",
    "R15": "Đơn chưa đồng bộ sang NPP", "R16": "Hàng KM có đơn giá/thành tiền",
    "R17": "Mức % KM ngoài danh mục CTKM", "R18": "Chiết khấu âm hoặc vượt thành tiền",
    "R19": "Trùng giỏ hàng với đơn tạo trước", "R20": "Địa chỉ giao khác địa chỉ đăng ký",
}

# Loại sai lệch do M2, M3, M5 phát hiện (M5 dùng chung nhóm với quy tắc tương ứng)
NHOM_GIA, NHOM_SL, NHOM_GT = "Đơn giá bất thường", "Số lượng bất thường", "Giá trị đơn bất thường"
NHOM_M3 = "Mẫu số liệu khác thường (học máy)"
NHOM_DC, NHOM_TRUNG = "Danh mục cửa hàng", "Đơn trùng"
DS_NHOM = list(dict.fromkeys(list(BANG_QUY_TAC.nhom) + [NHOM_GIA, NHOM_SL, NHOM_GT, NHOM_M3]))

DAC_TRUNG = {
    "gia_lech_max": "đơn giá lệch mức thường của SKU",
    "sl_lech_max": "số lượng cao hơn thói quen mua của cửa hàng",
    "sl_lech_noi_bo": "một dòng có số lượng lệch hẳn các dòng khác",
    "gia_tri_ch": "giá trị đơn khác mức thường của cửa hàng",
    "so_dong": "số dòng hàng khác thường",
    "cx_lech": "số lượng trên đơn lệch bảng kê chuyến xe",
    "so_hoc_lech": "tiền dòng và tiền đầu đơn không khớp",
    "ty_le_ck": "tỷ lệ chiết khấu khác thường",
    "ty_le_dong_km": "tỷ lệ dòng hàng khuyến mãi khác thường",
    "gio_tao_giao": "thời gian từ tạo đến giao khác thường",
    "kg_tren_gia_tri": "trọng lượng so với giá trị đơn khác thường",
}

# Gợi ý thao tác xử lý cho NVTK theo nhóm quy tắc / loại bất thường
GOI_Y = {
    "Quy đổi chẵn/lẻ": "Kiểm tra hệ số quy đổi của SKU trong Danh mục hàng bán; yêu cầu NPP sửa SL chẵn/lẻ trên đơn "
                       "cho đúng quy cách đóng gói (HDSD Quản lý bán hàng, slide 11 và 18).",
    "Số học tiền dòng": "Đối chiếu đơn giá × số lượng với thành tiền trên dòng; nếu dữ liệu báo cáo lệch cách tính của "
                        "hệ thống, ghi nhận và chuyển đội kỹ thuật kiểm tra.",
    "Số học tiền đầu đơn": "So tổng tiền đầu đơn với tổng các dòng; yêu cầu NPP lưu lại đơn để hệ thống tính lại tổng, "
                           "chuyển đội kỹ thuật nếu vẫn lệch.",
    "Đối soát đơn – chuyến xe": "Đối chiếu số lượng với NVGH, điều chỉnh bảng kê CX theo HDSD Quản lý giao hàng "
                                "(kiểm tra trên RPT006 – Bảng kê chọn hàng xuất theo NVGH).",
    "Trạng thái – thời gian": "Xem lịch sử xử lý đơn và trạng thái chuyến xe; hướng dẫn NPP xác nhận giao/đóng chuyến xe "
                              "đúng trình tự để bổ sung ngày giao, ngày đóng, mã CX (HDSD Quản lý giao hàng).",
    "Đồng bộ trạng thái": "Đối chiếu trạng thái đơn trên SFA và phân hệ NPP (báo cáo Process_Compare); yêu cầu đồng bộ "
                          "lại hoặc báo đội kỹ thuật nếu đơn 'Chưa sync'.",
    "Khuyến mãi": "Đối chiếu với CTKM đang chạy và mức KM được hưởng; điều chỉnh dòng hàng KM/chiết khấu, xử lý theo "
                  "HDSD Reject Khuyến mãi nếu cần.",
    NHOM_TRUNG: "Liên hệ NVBH/NPP xác nhận đơn trùng; nếu đúng là đơn lặp thì hủy đơn tạo sau trước khi xếp chuyến xe.",
    NHOM_DC: "Đối chiếu địa chỉ giao với danh mục cửa hàng; sửa địa chỉ trên đơn hoặc cập nhật danh mục nếu cửa hàng "
             "đã đổi địa chỉ.",
    NHOM_GIA: "Đối chiếu đơn giá với bảng giá/CTKM áp dụng cho cửa hàng; nếu nhập sai, yêu cầu NPP sửa đơn trước khi giao.",
    NHOM_SL: "Xác nhận số lượng với NVBH hoặc cửa hàng (dễ nhầm thùng/lẻ hoặc gõ dư chữ số).",
    NHOM_GT: "Xác nhận đơn lớn với NVBH; nếu hợp lệ (tích trữ, CTKM) thì ghi nhận đã kiểm tra.",
    NHOM_M3: "Xem các chỉ số nổi bật ở bảng điểm từng phương pháp; phương pháp học máy chỉ xếp hạng mức đáng ngờ, nếu không thấy sai "
             "lệch thì ghi nhận đã kiểm tra.",
}

# Cột bắt buộc khi tải lên (cấu trúc của dữ liệu đã chuẩn hóa từ 3 báo cáo DMS)
COT_BAT_BUOC = {
    "dau_don": ["ma_don", "ma_ch", "dia_chi_giao", "trang_thai", "tien_san_pham", "chiet_khau", "tong_tien",
                "tong_tan", "ma_cx", "ngay_tao", "ngay_giao", "ngay_dong"],
    "chi_tiet": ["ma_don", "ma_ch", "ma_sp", "ten_sp", "sub_division", "group_sku", "don_gia", "he_so", "sl_chan",
                 "sl_le", "tong_le", "tien_truoc_ck", "chiet_khau", "pct_km", "tien_sau_ck", "hang_km"],
    "bang_ke": ["ma_don", "ma_sp", "hang_km", "sl_chan", "sl_le"],
}
TEN_TEP = {"dau_don": "Đầu đơn (Danh sách đơn hàng bán theo NPP)",
           "chi_tiet": "Chi tiết đơn (Danh sách chi tiết đơn hàng)",
           "bang_ke": "Bảng kê CX (Bảng kê chọn hàng xuất theo NVGH)"}

MAU_NHAN = "#b42318"      # màu nhấn: tầng 1 / dòng lệch
MAU_XAM = "#7d8590"


# ======================================================================= định dạng
def so(v, le=0):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return ""
    s = f"{v:,.{le}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def ngay(v, gio=True):
    if pd.isna(v):
        return "—"
    return pd.Timestamp(v).strftime("%d/%m/%Y %H:%M" if gio else "%d/%m/%Y")


# ======================================================================= dữ liệu và phát hiện (có cache)
@st.cache_resource(show_spinner=False)
def nen():
    cfg = load_config()
    base = load_base(cfg)
    return cfg, base, tao_tham_chieu(base)


def _phan_tich(h, d, t, tc, nhan=None):
    kq = chay_tat_ca(h, d, t, tc)
    vp = chi_tiet_vi_pham_m1(h, d, t, tc)
    return dict(h=h, d=d, t=t, nhan=nhan, kq=kq, vp=vp)


@st.cache_data(show_spinner=False)
def phan_tich_nen():
    _, base, tc = nen()
    return _phan_tich(base.header.copy(), base.detail.copy(), base.trip.copy(), tc)


@st.cache_data(show_spinner=False)
def phan_tich_thuc_nghiem(kich_ban, tham_so, seed):
    cfg, base, tc = nen()
    h, d, t, nhan = chay(base, cfg, kich_ban, tham_so, seed)
    return _phan_tich(h, d, t, tc, nhan)


def _doc_csv(b):
    for enc in ("utf-8-sig", "cp1258", "latin-1"):
        try:
            return pd.read_csv(io.BytesIO(b), encoding=enc, dtype={"ma_cx": str, "ma_sp": str, "ma_don": str,
                                                                     "ma_ch": str})
        except UnicodeDecodeError:
            continue
    raise ValueError("không đọc được bảng mã ký tự (hãy lưu CSV ở dạng UTF-8)")


def kiem_tra_tai_len(tep):
    """tep: dict loại -> bytes. Trả về (h, d, t, danh sách lỗi)."""
    loi, bang = [], {}
    for k, b in tep.items():
        try:
            df = _doc_csv(b)
        except Exception as e:  # noqa: BLE001
            loi.append(f"**{TEN_TEP[k]}**: không đọc được tệp CSV ({e}).")
            continue
        df.columns = [str(c).strip() for c in df.columns]
        thieu = [c for c in COT_BAT_BUOC[k] if c not in df.columns]
        if thieu:
            loi.append(f"**{TEN_TEP[k]}**: thiếu cột {', '.join(f'`{c}`' for c in thieu)}.")
        elif df.empty:
            loi.append(f"**{TEN_TEP[k]}**: tệp không có dòng dữ liệu.")
        bang[k] = df
    if loi:
        return None, None, None, loi
    h, d, t = bang["dau_don"], bang["chi_tiet"], bang["bang_ke"]
    for c in DATES:
        if c in h:
            h[c] = pd.to_datetime(h[c], errors="coerce")
    if h.ngay_tao.isna().all():
        loi.append("**Đầu đơn**: cột `ngay_tao` không đọc được ngày (định dạng nên là YYYY-MM-DD HH:MM:SS).")
    if "trang_thai_npp" not in h:
        h["trang_thai_npp"] = h["trang_thai"]
    if "ngay_tao" in d:
        d["ngay_tao"] = pd.to_datetime(d["ngay_tao"], errors="coerce")
    so_cot = {"dau_don": (h, ["tien_san_pham", "chiet_khau", "tong_tien", "tong_tan"]),
              "chi_tiet": (d, ["don_gia", "he_so", "sl_chan", "sl_le", "tong_le", "tien_truoc_ck", "chiet_khau",
                               "pct_km", "tien_sau_ck"]),
              "bang_ke": (t, ["sl_chan", "sl_le"])}
    for k, (df, cols) in so_cot.items():
        for c in cols:
            v = pd.to_numeric(df[c], errors="coerce")
            if v.isna().mean() > 0.5:
                loi.append(f"**{TEN_TEP[k]}**: cột `{c}` phần lớn không phải số.")
            df[c] = v.fillna(0.0).astype(float)
        for c in df.select_dtypes("number").columns:
            df[c] = df[c].astype(float)
    for df in (d, t):
        df["hang_km"] = df["hang_km"].astype(str).str.strip().str.upper().replace({"NAN": "N"})
    for c in ("trong_luong_kg", "gia_tri_km", "tong_chan"):
        if c not in d:
            d[c] = 0.0
    for c in ("tien_truoc_ck", "chiet_khau", "tien_sau_ck", "trong_luong_kg", "the_tich_m3"):
        if c not in t:
            t[c] = 0.0
    if h.ma_don.duplicated().any():
        loi.append("**Đầu đơn**: có mã đơn lặp lại – mỗi đơn chỉ được một dòng.")
    ngoai = set(d.ma_don) - set(h.ma_don)
    if ngoai:
        loi.append(f"**Chi tiết đơn**: {len(ngoai)} mã đơn không có trong tệp đầu đơn (ví dụ {sorted(ngoai)[0]}).")
    t = t[t.ma_don.isin(h.ma_don)].reset_index(drop=True)
    return h, d, t, loi


def tham_chieu_tai_len(h, d, tc):
    """Danh mục dùng cho dữ liệu tải lên: danh mục hệ thống, bổ sung SKU/cửa hàng mới từ chính tệp."""
    hs_moi = d[~d.ma_sp.isin(tc.he_so.index)].groupby("ma_sp").he_so.agg(lambda s: s.mode().iat[0])
    dc = h.dropna(subset=["dia_chi_giao"]).groupby("ma_ch").dia_chi_giao.agg(lambda s: s.mode().iat[0])
    dc_moi = dc[~dc.index.isin(tc.dia_chi_dang_ky.index)]
    return ThamChieu(he_so=pd.concat([tc.he_so, hs_moi]), sku=tc.sku, pct_km_hop_le=tc.pct_km_hop_le,
                     cap_trang_thai_hop_le=tc.cap_trang_thai_hop_le,
                     dia_chi_dang_ky=pd.concat([tc.dia_chi_dang_ky, dc_moi]))


@st.cache_data(show_spinner=False, max_entries=5)
def phan_tich_tai_len(b_dau_don, b_chi_tiet, b_bang_ke):
    h, d, t, loi = kiem_tra_tai_len({"dau_don": b_dau_don, "chi_tiet": b_chi_tiet, "bang_ke": b_bang_ke})
    if loi:
        return dict(loi=loi)
    _, _, tc = nen()
    try:
        return _phan_tich(h, d, t, tham_chieu_tai_len(h, d, tc))
    except Exception as e:  # noqa: BLE001
        return dict(loi=[f"Dữ liệu hợp lệ về cấu trúc nhưng không phân tích được: {type(e).__name__}: {e}"])


# ======================================================================= diễn giải lý do
def _dien_giai_m2(ly_do):
    out, sku = [], {"gia": [], "sl": []}
    for p in filter(None, ly_do.split(";")):
        if p == "gt":
            out.append((NHOM_GT, "Giá trị đơn cao bất thường so với các đơn khác của cửa hàng"))
        elif ":" in p:
            k, v = p.split(":", 1)
            sku.setdefault(k, []).append(v)
    if sku["gia"]:
        out.insert(0, (NHOM_GIA, "Đơn giá lệch mạnh so với mức thường của SKU " + ", ".join(sku["gia"][:3])))
    if sku["sl"]:
        out.insert(len(sku["gia"]) > 0, (NHOM_SL, "Số lượng cao bất thường so với thói quen mua của cửa hàng (SKU "
                                         + ", ".join(sku["sl"][:3]) + ")"))
    return out


def _dien_giai_m3(ly_do):
    ds = [DAC_TRUNG.get(x, x) for x in filter(None, ly_do.split(";"))]
    if not ds:
        return [(NHOM_M3, "Điểm học máy cao")]
    return [(NHOM_M3, "Khác biệt với phần lớn đơn, nổi bật: " + "; ".join(ds))]


def _dien_giai_m5(ly_do):
    out = []
    for p in filter(None, ly_do.split(";")):
        if p.startswith("DC_CACH_VIET"):
            out.append((NHOM_DC, f"Địa chỉ giao viết khác địa chỉ đăng ký (giống {p[13:-1]}%)"))
        elif p.startswith("DC_KHAC"):
            out.append((NHOM_DC, f"Địa chỉ giao khác hẳn địa chỉ đăng ký (giống {p[8:-1]}%)"))
        elif p.startswith("TRUNG:"):
            ma, _, sim = p[6:].partition("(")
            try:
                sim = f"{float(sim.rstrip(')')) * 100:.0f}%"
            except ValueError:
                sim = "cao"
            out.append((NHOM_TRUNG, f"Có thể trùng đơn {ma} (giỏ hàng giống {sim})"))
    return out


def dien_giai(pp, ly_do):
    """(phương pháp, ly_do gốc) -> list (nhóm sai lệch, câu dễ hiểu)."""
    ly_do = "" if pd.isna(ly_do) else str(ly_do)
    if pp == "M1":
        return [(NHOM_QT.get(m, "Khác"), f"{m} {VI_PHAM_NGAN.get(m, TEN_QT.get(m, m))}")
                for m in filter(None, ly_do.split(";"))]
    if pp == "M2":
        return _dien_giai_m2(ly_do)
    if pp in ("M3-IF", "M3-LOF"):
        return _dien_giai_m3(ly_do)
    if pp == "M5":
        return _dien_giai_m5(ly_do)
    if pp == "M4":               # "M1:R05;R11 | M2:gia:xxx | M3-IF:a;b"
        out, co_m3 = [], False
        for phan in filter(None, ly_do.split(" | ")):
            con, _, ld = phan.partition(":")
            if ld == "điểm cao":
                ld = ""
            if con.startswith("M3"):
                if co_m3:
                    continue
                co_m3 = True
            phan_con = dien_giai(con, ld) or [(NHOM_M3 if con.startswith("M3") else "Khác", f"{con}: điểm cao")]
            if con == "M5":      # địa chỉ/đơn trùng đã có quy tắc R20/R19 nêu thì không lặp lại
                da_co = {n for n, _ in out}
                phan_con = [x for x in phan_con if x[0] not in da_co]
            out += phan_con
        return list(dict.fromkeys(out))
    return []


# ======================================================================= bảng tổng hợp cấp đơn
@st.cache_data(show_spinner=False)
def bang_don(kq, h, nhan, natural):
    """Một dòng/đơn: thông tin đầu đơn + điểm, cảnh báo, lý do, thứ hạng của từng phương pháp + nhãn đối chiếu."""
    b = h.set_index("ma_don")[["ma_ch", "trang_thai", "tong_tien", "ngay_tao"]].copy()
    for pp, g in kq.groupby("phuong_phap", sort=False):
        g = g.set_index("ma_don")
        b[f"diem_{pp}"] = g.diem
        b[f"cb_{pp}"] = g.canh_bao.astype(bool)
        b[f"ly_{pp}"] = g.ly_do.fillna("")
        b[f"hang_{pp}"] = g.diem.rank(ascending=False, method="min").astype(int)
    b["tang"] = np.where(b.cb_M1, 1, 2)
    # Nhãn đối chiếu: lỗi tự nhiên đã biết + nhãn mô phỏng (chỉ dữ liệu thực nghiệm)
    nh = pd.Series("", index=b.index, dtype=object)
    if natural is not None and len(natural):
        nat = natural[natural.ma_don.isin(b.index)].groupby("ma_don").loai_loi.agg(
            lambda s: "Lỗi tự nhiên: " + ", ".join(sorted(set(s), key=lambda x: LOI.index(x) if x in LOI else 99)))
        nh.loc[nat.index] = nat
    if nhan is not None and len(nhan):
        for r in nhan.itertuples(index=False):
            muc = {"de": "dễ", "kho": "khó", "hop_le": "hợp lệ"}.get(r.muc_do, r.muc_do)
            nh.loc[r.ma_don] = "; ".join(filter(None, [nh.get(r.ma_don, ""),
                                                        f"{r.loai_loi} {TEN_LOI.get(r.loai_loi, '')} ({muc})"]))
            if r.loai_loi == "E8" and r.gia_tri_goc in nh.index:
                nh.loc[r.gia_tri_goc] = "; ".join(filter(None, [nh.get(r.gia_tri_goc, ""),
                                                                 f"Đơn gốc của đơn trùng {r.ma_don}"]))
    b["nhan"] = nh
    return b.reset_index()


def danh_sach_canh_bao(b, pp, k):
    """Danh sách cảnh báo theo mức ưu tiên cho phương pháp pp, k = năng lực kiểm tra (cảnh báo ngoài tầng 1)."""
    x = b[b[f"cb_{pp}"]].copy()
    if pp in ("M4", "M1"):
        t1 = x[x.tang == 1].sort_values([f"diem_{pp}", "ngay_tao"], ascending=[False, False])
        t2 = x[x.tang == 2].sort_values(f"diem_{pp}", ascending=False)
        n_t2 = len(t2)
        x = pd.concat([t1, t2.head(k)])
    else:
        x = x.sort_values(f"diem_{pp}", ascending=False)
        n_t2 = int((x.tang == 2).sum())
        x = x.head(k)
    x["giai_thich"] = [dien_giai(pp, ld) for ld in x[f"ly_{pp}"]]
    x["ly_do_viet"] = [" | ".join(c for _, c in g) for g in x.giai_thich]
    x["nhom"] = [list(dict.fromkeys(n for n, _ in g)) for g in x.giai_thich]
    x.insert(0, "uu_tien", range(1, len(x) + 1))
    return x.reset_index(drop=True), n_t2


# ======================================================================= thanh bên
def thanh_ben():
    cfg, _, _ = nen()
    sb = st.sidebar
    sb.markdown("### Cảnh báo sai lệch dữ liệu")
    sb.caption("DMS OneTech · Inter-K")
    trang = sb.radio("Trang", ["Danh sách cảnh báo", "Chi tiết đơn", "Hướng dẫn"], key="trang",
                     label_visibility="collapsed")
    sb.divider()
    sb.markdown("**Nguồn dữ liệu**")
    nguon = sb.radio("Nguồn dữ liệu", ["Dữ liệu nền", "Dữ liệu thực nghiệm", "Tải lên tệp CSV"], index=1,
                     key="nguon", label_visibility="collapsed",
                     help="Dữ liệu nền: dữ liệu xuất từ DMS OneTech đã ẩn danh. Dữ liệu thực nghiệm: dữ liệu nền có "
                          "chèn sai lệch mô phỏng, kèm nhãn để đối chiếu. Tải lên: 3 tệp CSV cùng cấu trúc.")
    tham_so = {}
    if nguon == "Dữ liệu thực nghiệm":
        c1, c2 = sb.columns(2)
        kb = c1.selectbox("Kịch bản", ["A", "B"], key="kb",
                          help="A: hỗn hợp đủ 10 loại sai lệch theo tỷ lệ đơn. B: một loại sai lệch, 50 ca.")
        if kb == "A":
            ts = c2.selectbox("Tỷ lệ lỗi", cfg["inject"]["ty_le"], index=1, format_func=lambda v: f"{v:.0%}",
                              key="ts")
            seed = sb.selectbox("Lần chạy (seed)", list(range(1, cfg["inject"]["so_seed_a"] + 1)), key="seed_a")
        else:
            ts = c2.selectbox("Loại lỗi", LOI, format_func=lambda e: e, key="loai_b")
            sb.caption(TEN_LOI[ts])
            seed = sb.selectbox("Lần chạy (seed)", list(range(1, cfg["inject"]["so_seed_b"] + 1)), key="seed_b")
        tham_so = dict(kich_ban=kb, tham_so=ts, seed=seed)
    elif nguon == "Tải lên tệp CSV":
        with sb.expander("Cấu trúc tệp yêu cầu"):
            for k, cols in COT_BAT_BUOC.items():
                st.markdown(f"**{TEN_TEP[k]}**: " + ", ".join(f"`{c}`" for c in cols))
            st.caption("Tùy chọn ở đầu đơn: `trang_thai_npp` (trạng thái phía NPP), `ngay_giao_du_kien`, `nvgh`, "
                       "`ma_nvbh`. Ngày giờ dạng YYYY-MM-DD HH:MM:SS; tệp mã hóa UTF-8.")
        for k in COT_BAT_BUOC:
            tham_so[k] = sb.file_uploader(TEN_TEP[k], type=["csv"], key=f"up_{k}")
    return trang, nguon, tham_so


def bo_loc(b, h):
    cfg, _, _ = nen()
    sb = st.sidebar
    sb.divider()
    sb.markdown("**Bộ lọc**")
    pp = sb.selectbox("Phương pháp xếp hạng", list(TEN_PP), format_func=TEN_PP.get, key="pp")
    k_mac_dinh = int(cfg.get("dashboard", {}).get("k", 30))
    k = sb.slider("Số cảnh báo cần xem (k)", 5, 200, k_mac_dinh, 5, key="k",
                  help="Năng lực kiểm tra mỗi ngày. Với M1/M4, mọi cảnh báo tầng 1 (vi phạm quy tắc) luôn được "
                       "hiển thị; k giới hạn số cảnh báo tầng 2. Với phương pháp khác, k giới hạn toàn bộ danh sách.")
    nhom = sb.multiselect("Loại sai lệch / nhóm quy tắc", DS_NHOM, key="nhom", placeholder="Tất cả")
    ch = sb.multiselect("Cửa hàng", sorted(b.ma_ch.dropna().unique()), key="ch", placeholder="Tất cả")
    tt = sb.multiselect("Trạng thái đơn", sorted(b.trang_thai.dropna().unique()), key="tt", placeholder="Tất cả")
    d0, d1 = h.ngay_tao.min().date(), h.ngay_tao.max().date()
    khoang = sb.date_input("Khoảng ngày tạo đơn", (d0, d1), min_value=d0, max_value=d1, format="DD/MM/YYYY",
                           key=f"ngay_{d0}_{d1}")
    phut = sb.number_input("Phút kiểm tra / cảnh báo", 1, 60,
                           int(cfg.get("dashboard", {}).get("phut_moi_canh_bao", 3)), key="phut",
                           help="Thời gian trung bình NVTK cần để kiểm tra và phản hồi một cảnh báo (mặc định "
                                "3 phút = t_c của kịch bản trung bình, Bảng 4.3; điều chỉnh theo thực tế).")
    m = pd.Series(True, index=b.index)
    if ch:
        m &= b.ma_ch.isin(ch)
    if tt:
        m &= b.trang_thai.isin(tt)
    if isinstance(khoang, (tuple, list)) and len(khoang) == 2:
        m &= b.ngay_tao.dt.date.between(khoang[0], khoang[1])
    return dict(pp=pp, k=k, nhom=nhom, phut=phut, mask=m)


# ======================================================================= trang: danh sách cảnh báo
def bieu_do(ds):
    c1, c2 = st.columns(2)
    if ds.empty:
        return
    n = ds[["ma_don", "tang", "nhom"]].explode("nhom").dropna(subset=["nhom"])
    n["tang"] = "Tầng " + n.tang.astype(str)
    g = n.groupby(["nhom", "tang"]).ma_don.nunique().reset_index(name="so_canh_bao")
    thu_tu = g.groupby("nhom").so_canh_bao.sum().sort_values(ascending=False).index.tolist()
    mau = alt.Scale(domain=["Tầng 1", "Tầng 2"], range=[MAU_NHAN, MAU_XAM])
    with c1:
        st.markdown("**Số cảnh báo theo loại sai lệch**")
        ch = alt.Chart(g).mark_bar(cornerRadiusEnd=3, height=18).encode(
            y=alt.Y("nhom:N", sort=thu_tu, title=None, axis=alt.Axis(labelLimit=260, labelOverlap=False)),
            x=alt.X("sum(so_canh_bao):Q", title="Số đơn cảnh báo", axis=alt.Axis(tickMinStep=1, grid=True)),
            color=alt.Color("tang:N", scale=mau, title=None, legend=alt.Legend(orient="bottom")),
            tooltip=[alt.Tooltip("nhom:N", title="Loại sai lệch"), alt.Tooltip("tang:N", title="Tầng"),
                     alt.Tooltip("so_canh_bao:Q", title="Số đơn")],
        ).properties(height=max(200, 30 * len(thu_tu) + 50))
        st.altair_chart(ch, width="stretch")
    with c2:
        st.markdown("**Số cảnh báo theo tuần tạo đơn**")
        w = ds.assign(tuan=ds.ngay_tao.dt.to_period("W-SUN").dt.start_time, tang="Tầng " + ds.tang.astype(str))
        w = w.groupby(["tuan", "tang"]).size().reset_index(name="so_canh_bao")
        ch = alt.Chart(w).mark_bar(cornerRadiusEnd=2, size=11).encode(
            x=alt.X("tuan:T", timeUnit="yearweek", title="Tuần tạo đơn",
                    axis=alt.Axis(format="%d/%m", labelAngle=0)),
            y=alt.Y("sum(so_canh_bao):Q", title="Số đơn cảnh báo", axis=alt.Axis(tickMinStep=1)),
            color=alt.Color("tang:N", scale=mau, title=None, legend=alt.Legend(orient="bottom")),
            tooltip=[alt.Tooltip("tuan:T", title="Tuần từ", format="%d/%m/%Y"), alt.Tooltip("tang:N", title="Tầng"),
                     alt.Tooltip("so_canh_bao:Q", title="Số đơn")],
        ).properties(height=max(200, 30 * len(thu_tu) + 50))
        st.altair_chart(ch, width="stretch")


def bang_xuat(ds, pp, vp, co_nhan):
    x = pd.DataFrame({
        "Ưu tiên": ds.uu_tien, "Mã đơn": ds.ma_don, "Tầng": ds.tang, "Cửa hàng": ds.ma_ch,
        "Ngày tạo": ds.ngay_tao.dt.strftime("%d/%m/%Y %H:%M"), "Trạng thái": ds.trang_thai,
        "Giá trị đơn (đ)": ds.tong_tien.round(0), f"Điểm {pp}": ds[f"diem_{pp}"].round(3),
        "Loại sai lệch": ds.nhom.map("; ".join), "Lý do": ds.ly_do_viet,
        "Gợi ý xử lý": [" ".join(dict.fromkeys(GOI_Y[n] for n in g if n in GOI_Y)) for g in ds.nhom],
    })
    if co_nhan:
        x["Nhãn đối chiếu"] = ds.nhan
    v = vp[vp.ma_don.isin(ds.ma_don)].copy()
    v = pd.DataFrame({"Mã đơn": v.ma_don, "Mã SP": v.ma_sp, "Mã quy tắc": v.ma_quy_tac,
                      "Quy tắc": v.ma_quy_tac.map(TEN_QT), "Chi tiết vi phạm": v.mo_ta})
    v = v.assign(_o=v["Mã đơn"].map(dict(zip(ds.ma_don, ds.uu_tien)))).sort_values(["_o", "Mã quy tắc"]).drop(columns="_o")
    return x, v


def excel(x, v):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        x.to_excel(w, sheet_name="Canh_bao", index=False)
        v.to_excel(w, sheet_name="Vi_pham_chi_tiet", index=False)
        for ten, df in (("Canh_bao", x), ("Vi_pham_chi_tiet", v)):
            ws = w.sheets[ten]
            ws.freeze_panes = "B2"
            for i, c in enumerate(df.columns, 1):
                dai = max([len(str(c))] + [len(str(s)) for s in df[c].head(200)])
                ws.column_dimensions[ws.cell(1, i).column_letter].width = min(max(10, dai + 2), 80)
    return buf.getvalue()


def chon_don(ma):
    st.session_state["_don_moi"] = ma
    st.session_state["trang"] = "Chi tiết đơn"


def trang_danh_sach(R, b, f, nguon, mo_ta_nguon):
    pp, k = f["pp"], f["k"]
    u = b[f["mask"]]
    ds, n_t2 = danh_sach_canh_bao(u, pp, k)
    if f["nhom"]:
        ds = ds[ds.nhom.map(lambda g: bool(set(g) & set(f["nhom"])))].reset_index(drop=True)
        ds["uu_tien"] = range(1, len(ds) + 1)
    co_nhan = R["nhan"] is not None or nguon == "Dữ liệu nền"

    st.markdown("## Danh sách cảnh báo theo mức ưu tiên")
    st.caption(f"{mo_ta_nguon} · Xếp hạng: {TEN_PP[pp]}")
    n_t1 = int((ds.tang == 1).sum())
    c = st.columns(6)
    c[0].metric("Số đơn", so(len(u)), border=True)
    c[1].metric("Số cảnh báo", so(len(ds)), border=True)
    c[2].metric("% đơn cảnh báo", f"{so(100 * len(ds) / max(len(u), 1), 1)}%", border=True)
    c[3].metric("Tầng 1", so(n_t1), border=True, help="Đơn vi phạm ít nhất một quy tắc nghiệp vụ "
                "(M1): sai lệch chắc chắn, xử lý ngay trong ngày.")
    c[4].metric("Tầng 2", so(len(ds) - n_t1), border=True,
                help=f"Đơn không vi phạm quy tắc nhưng bị phương pháp thống kê/học máy xếp hạng cao. Có {so(n_t2)} "
                     f"cảnh báo tầng 2 trong phạm vi lọc; danh sách lấy tối đa k = {k}.")
    gio = len(ds) * f["phut"] / 60
    c[5].metric("Giờ công", f"{so(gio, 1)} giờ", border=True,
                help=f"Ước tính giờ công kiểm tra = số cảnh báo × {f['phut']} phút/cảnh báo.")

    if ds.empty:
        st.info("Không có cảnh báo nào trong phạm vi lọc hiện tại.")
        return
    hien = pd.DataFrame({
        "#": ds.uu_tien, "Mã đơn": ds.ma_don,
        "Tầng": np.where(ds.tang == 1, "1 · Quy tắc", "2 · Bất thường"),
        "Điểm": ds[f"diem_{pp}"].map(lambda v: so(v, 2)), "Cửa hàng": ds.ma_ch, "Ngày tạo": ds.ngay_tao.dt.strftime("%d/%m/%Y"),
        "Trạng thái": ds.trang_thai, "Giá trị đơn (đ)": ds.tong_tien.map(so), "Lý do": ds.ly_do_viet,
    })
    if co_nhan:
        hien["Đối chiếu nhãn"] = ds.nhan
    sel = st.dataframe(
        hien, hide_index=True, width="stretch", height=min(38 + 35 * len(hien), 455), key="bang_cb",
        on_select="rerun", selection_mode="single-row",
        column_config={
            "#": st.column_config.NumberColumn(width=40, pinned=True),
            "Mã đơn": st.column_config.TextColumn(width=95, pinned=True),
            "Tầng": st.column_config.TextColumn(width=105),
            "Điểm": st.column_config.TextColumn(width=60, alignment="right",
                                                  help=f"Điểm {pp}: càng cao càng đáng ngờ"),
            "Cửa hàng": st.column_config.TextColumn(width=75),
            "Ngày tạo": st.column_config.TextColumn(width=85),
            "Trạng thái": st.column_config.TextColumn(width=95),
            "Giá trị đơn (đ)": st.column_config.TextColumn(width=105),
            "Lý do": st.column_config.TextColumn(width="large"),
            "Đối chiếu nhãn": st.column_config.TextColumn(width="medium", help="Chỉ để đánh giá: lỗi tự nhiên đã "
                                                          "biết và nhãn mô phỏng; không có trong dữ liệu vận hành."),
        })
    rows = sel.selection.rows if sel and sel.selection else []
    c1, c2, c3 = st.columns([2.2, 1, 1])
    if rows and rows[0] < len(ds):
        ma = ds.ma_don.iat[rows[0]]
        c1.button(f"Xem chi tiết đơn {ma}", type="primary", on_click=chon_don, args=(ma,),
                  icon=":material/open_in_new:")
    else:
        c1.caption("Chọn một dòng trong bảng để xem chi tiết đơn và gợi ý xử lý.")
    x, v = bang_xuat(ds, pp, R["vp"], co_nhan and R["nhan"] is not None)
    ngay_xuat = pd.Timestamp.now().strftime("%Y%m%d")
    c2.download_button("Tải CSV", x.to_csv(index=False).encode("utf-8-sig"), f"canh_bao_{ngay_xuat}.csv",
                       "text/csv", icon=":material/download:", width="stretch")
    c3.download_button("Tải Excel", excel(x, v), f"canh_bao_{ngay_xuat}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       icon=":material/table_view:", width="stretch")

    st.divider()
    bieu_do(ds)
    if R["nhan"] is not None:
        doi_chieu_nhan(R["nhan"], ds, u)


def doi_chieu_nhan(nhan, ds, u):
    with st.expander("Đối chiếu với nhãn mô phỏng (chỉ dùng để đánh giá)", expanded=False):
        trong = set(ds.ma_don)
        nh = nhan[nhan.ma_don.isin(u.ma_don)].copy()
        nh["trong_ds"] = nh.ma_don.isin(trong) | ((nh.loai_loi == "E8") & nh.gia_tri_goc.isin(trong))
        loi = nh[nh.la_loi == 1]
        hl = nh[nh.la_loi == 0]
        dung = set(loi.ma_don[loi.trong_ds]) | set(loi.gia_tri_goc[(loi.loai_loi == "E8") & loi.trong_ds])
        c = st.columns(4)
        c[0].metric("Ca sai lệch mô phỏng", so(len(loi)))
        c[1].metric("Có trong danh sách", f"{so(loi.trong_ds.sum())} ({so(100 * loi.trong_ds.mean() if len(loi) else 0, 1)}%)")
        c[2].metric("Cảnh báo trúng ca mô phỏng", f"{so(len(trong & dung))}/{so(len(trong))}")
        c[3].metric("Bất thường hợp lệ H1/H2 bị cảnh báo", f"{so(hl.trong_ds.sum())}/{so(len(hl))}")
        g = nh.groupby("loai_loi").agg(so_ca=("ma_don", "size"), trong_ds=("trong_ds", "sum")).reindex(
            [e for e in LOI + ["H1", "H2"] if e in set(nh.loai_loi)])
        g = pd.DataFrame({"Loại": g.index, "Tên": g.index.map(TEN_LOI), "Số ca": g.so_ca.values,
                          "Có trong danh sách": g.trong_ds.astype(int).values})
        st.dataframe(g, hide_index=True, width="stretch")
        st.caption("Các cảnh báo còn lại có thể là lỗi tự nhiên của dữ liệu nền (cột 'Đối chiếu nhãn') hoặc báo động "
                   "giả. Đơn gốc của cặp đơn trùng (E8) được tính như cùng một phát hiện.")


# ======================================================================= trang: chi tiết đơn
def trang_chi_tiet(R, b, f, ds_ma, mo_ta):
    h, d, t, vp = R["h"], R["d"], R["t"], R["vp"]
    st.markdown("## Chi tiết đơn hàng")
    st.caption(mo_ta)
    con_lai = [m for m in h.sort_values("ngay_tao", ascending=False).ma_don if m not in set(ds_ma)]
    opts = list(ds_ma) + con_lai
    if "_don_moi" in st.session_state:
        st.session_state["chon_don_ct"] = st.session_state.pop("_don_moi")
    if st.session_state.get("chon_don_ct") not in opts:
        st.session_state.pop("chon_don_ct", None)
    nhan_ma = {m: f"{m} · cảnh báo #{i}" for i, m in enumerate(ds_ma, 1)}
    ma = st.selectbox("Chọn đơn (các đơn đang cảnh báo xếp trước)", opts, key="chon_don_ct",
                      format_func=lambda m: nhan_ma.get(m, m))
    if ma is None:
        return
    hd = h[h.ma_don == ma].iloc[0]
    r = b.set_index("ma_don").loc[ma]
    v = vp[vp.ma_don == ma]
    _, _, tc = nen()

    # --- thẻ tóm tắt
    if r.cb_M1:
        st.error(f"**Tầng 1 – vi phạm {v.ma_quy_tac.nunique()} quy tắc nghiệp vụ.** Cần xử lý ngay.",
                 icon=":material/report:")
    elif r.cb_M4:
        st.warning(f"**Tầng 2 – bất thường** (điểm M4 = {so(r.diem_M4, 3)} ≥ ngưỡng {so(NGUONG_TANG2, 3)}). Cần kiểm tra theo "
                   "năng lực.", icon=":material/warning:")
    else:
        st.success("Đơn không bị M4 cảnh báo.", icon=":material/check_circle:")
    if r.nhan:
        st.caption(f"Đối chiếu nhãn (chỉ để đánh giá): {r.nhan}")

    # --- thông tin đầu đơn
    dk = tc.dia_chi_dang_ky.get(hd.ma_ch, None)
    lech_dc = isinstance(dk, str) and dk != hd.dia_chi_giao
    tt_npp = hd.get("trang_thai_npp", hd.trang_thai)
    c1, c2, c3 = st.columns([1.1, 1.1, 1.4])
    with c1:
        st.markdown("**Thông tin đơn**")
        st.markdown(f"Mã đơn: **{ma}**  \nCửa hàng: {hd.ma_ch}  \nNVBH: {hd.get('ma_nvbh', '—')} · NVGH: "
                    f"{hd.get('nvgh', '—')}  \nMã chuyến xe: {hd.ma_cx if isinstance(hd.ma_cx, str) and hd.ma_cx else '—'}")
    with c2:
        st.markdown("**Trạng thái và thời gian**")
        lech_tt = tt_npp != hd.trang_thai
        tt_txt = f":red[{tt_npp}]" if lech_tt else tt_npp
        st.markdown(f"Trạng thái SFA: **{hd.trang_thai}** · NPP: {tt_txt}  \nNgày tạo: {ngay(hd.ngay_tao)}  \n"
                    f"Ngày giao: {ngay(hd.ngay_giao)}  \nNgày đóng: {ngay(hd.ngay_dong)}")
    with c3:
        st.markdown("**Giá trị và địa chỉ**")
        dc_txt = f":red[{hd.dia_chi_giao}]" if lech_dc else hd.dia_chi_giao
        st.markdown(f"Thành tiền: {so(hd.tien_san_pham)} đ · Chiết khấu: {so(hd.chiet_khau)} đ  \n"
                    f"Tổng tiền: **{so(hd.tong_tien)} đ**  \nĐịa chỉ giao: {dc_txt}  \n"
                    f"Địa chỉ đăng ký: {dk if isinstance(dk, str) else '—'}")

    # --- dòng chi tiết so với bảng kê CX
    st.markdown("**Dòng hàng trên đơn so với bảng kê chuyến xe (CX)**")
    k = ["ma_sp", "hang_km"]
    a = d[d.ma_don == ma].groupby(k, sort=False).agg(
        ten_sp=("ten_sp", "first"), don_gia=("don_gia", "first"), he_so=("he_so", "first"), sl_chan=("sl_chan", "sum"),
        sl_le=("sl_le", "sum"), tong_le=("tong_le", "sum"), tien_truoc_ck=("tien_truoc_ck", "sum"),
        chiet_khau=("chiet_khau", "sum"), pct_km=("pct_km", "max"), tien_sau_ck=("tien_sau_ck", "sum"))
    c = t[t.ma_don == ma].groupby(k, sort=False)[["sl_chan", "sl_le"]].sum().add_suffix("_cx")
    j = a.join(c, how="outer").reset_index()
    vsp = v.dropna(subset=["ma_sp"]).groupby("ma_sp").ma_quy_tac.agg(lambda s: ", ".join(sorted(set(s))))
    j["vi_pham"] = j.ma_sp.map(vsp).fillna("")
    lech_cx = (j.sl_chan.fillna(-1) != j.sl_chan_cx.fillna(-1)) | (j.sl_le.fillna(-1) != j.sl_le_cx.fillna(-1))
    j["_lech"] = lech_cx | (j.vi_pham != "")
    j["ghi_chu"] = np.where(j.sl_chan.isna(), "Chỉ có trên CX",
                            np.where(j.sl_chan_cx.isna(), "Không có trên CX",
                                     np.where(lech_cx, "Lệch SL với CX", "")))
    j["ghi_chu"] = [" · ".join(filter(None, [g, vp_])) for g, vp_ in zip(j.ghi_chu, j.vi_pham)]
    def cl(c, le):
        return [f"{so(x)}/{so(y)}" if pd.notna(x) else "—" for x, y in zip(c, le)]
    hien = pd.DataFrame({
        "Mã SP": j.ma_sp, "Tên sản phẩm": j.ten_sp.fillna("—"), "KM": j.hang_km,
        "Đơn: chẵn/lẻ": cl(j.sl_chan, j.sl_le), "CX: chẵn/lẻ": cl(j.sl_chan_cx, j.sl_le_cx), "Ghi chú": j.ghi_chu,
        "Hệ số": j.he_so.map(so), "Tổng SL lẻ": j.tong_le.map(so), "Đơn giá": j.don_gia.map(so),
        "Thành tiền": j.tien_truoc_ck.map(so), "Chiết khấu": j.chiet_khau.map(so), "Sau CK": j.tien_sau_ck.map(so),
    })
    lech = j._lech.to_numpy()
    sty = hien.style.apply(lambda row: [f"background-color: #fde8e6; color: {MAU_NHAN}" if lech[row.name] else ""]
                           * len(row), axis=1)
    st.dataframe(sty, hide_index=True, width="stretch", height=min(38 + 35 * len(hien), 330),
                 column_config={"Mã SP": st.column_config.TextColumn(width=90),
                                "Tên sản phẩm": st.column_config.TextColumn(width=210),
                                "KM": st.column_config.TextColumn(width=35),
                                "Ghi chú": st.column_config.TextColumn(width=170)})
    if lech.any():
        st.caption(f"Tô đỏ: {int(lech.sum())} dòng lệch bảng kê CX hoặc vi phạm quy tắc cấp dòng.")

    c1, c2 = st.container(), st.container()
    with c1:
        st.markdown("**Vi phạm quy tắc nghiệp vụ (M1)**")
        if v.empty:
            st.caption("Không vi phạm quy tắc nào.")
        else:
            st.dataframe(pd.DataFrame({"Mã": v.ma_quy_tac, "Quy tắc": v.ma_quy_tac.map(TEN_QT),
                                       "Mã SP": v.ma_sp.fillna("—"), "Giá trị cụ thể": v.mo_ta}),
                         hide_index=True, width="stretch",
                         column_config={"Mã": st.column_config.TextColumn(width=45),
                                        "Quy tắc": st.column_config.TextColumn(width="large"),
                                        "Mã SP": st.column_config.TextColumn(width=90),
                                        "Giá trị cụ thể": st.column_config.TextColumn(width="large")})
    with c2:
        st.markdown("**Điểm của từng phương pháp**")
        n = len(b)
        rows = []
        for m in THU_TU_PP:
            dg = dien_giai(m, r[f"ly_{m}"]) if r[f"cb_{m}"] or m.startswith("M3") else []
            rows.append({"Phương pháp": TEN_PP[m].replace(" (khuyến nghị)", ""), "Điểm": so(r[f"diem_{m}"], 3),
                         "Cảnh báo": "Có" if r[f"cb_{m}"] else "Không",
                         "Thứ hạng": f"{int(r[f'hang_{m}'])}/{n}",
                         "Diễn giải": " | ".join(cau for _, cau in dg) if r[f"cb_{m}"] or m.startswith("M3") else ""})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     column_config={"Phương pháp": st.column_config.TextColumn(width=200),
                                    "Điểm": st.column_config.TextColumn(width=65, alignment="right"),
                                    "Cảnh báo": st.column_config.TextColumn(width=70),
                                    "Thứ hạng": st.column_config.TextColumn(width=85),
                                    "Diễn giải": st.column_config.TextColumn(width="large")})

    # --- gợi ý xử lý
    nhom = []
    for m in ["M1", "M2", "M5", "M3-IF", "M3-LOF"]:
        if r[f"cb_{m}"]:
            nhom += [nh for nh, _ in dien_giai(m, r[f"ly_{m}"])]
    if not nhom and r.cb_M4:
        nhom = [nh for nh, _ in dien_giai("M4", r.ly_M4)]
    nhom = list(dict.fromkeys(nhom))
    st.markdown("**Gợi ý thao tác cho NVTK**")
    if nhom:
        st.markdown("\n".join(f"{i}. **{n}:** {GOI_Y.get(n, 'Kiểm tra lại đơn với NPP.')}"
                              for i, n in enumerate(nhom, 1)))
        st.caption("Sau khi xử lý: ghi kết quả (đã sửa / hợp lệ) vào danh sách xuất gửi NPP để theo dõi.")
    else:
        st.caption("Không có thao tác cần làm.")


# ======================================================================= trang: hướng dẫn
HUONG_DAN = f"""
## Hướng dẫn sử dụng

Bảng cảnh báo giúp nhân viên triển khai (NVTK) rà soát dữ liệu đơn hàng của nhà phân phối (NPP) trên DMS OneTech
mỗi ngày: thay vì xem lần lượt hàng nghìn đơn, NVTK chỉ xem một danh sách ngắn đã được xếp theo mức ưu tiên.

### Quy trình kiểm tra hằng ngày đề xuất

1. **Lấy dữ liệu.** Xuất 3 báo cáo trên DMS OneTech: *Danh sách đơn hàng bán theo NPP*, *Danh sách chi tiết đơn
   hàng* và *Bảng kê chọn hàng xuất theo NVGH* (RPT006); chuẩn hóa về 3 tệp CSV và tải lên ở thanh bên.
2. **Xử lý toàn bộ tầng 1 ngay trong ngày.** Đây là các đơn vi phạm quy tắc nghiệp vụ – sai lệch chắc chắn
   (ví dụ số lượng trên đơn khác bảng kê chuyến xe, tổng tiền không khớp, đơn đã đóng nhưng thiếu ngày giao).
   Mở **Chi tiết đơn**, làm theo gợi ý thao tác, liên hệ NPP/NVGH để sửa.
3. **Xem tầng 2 theo năng lực kiểm tra k.** Đây là các đơn không vi phạm quy tắc nhưng khác thường về giá,
   số lượng, giá trị, địa chỉ hoặc có dấu hiệu trùng. Đặt k bằng số cảnh báo kiểm tra được trong ngày
   (giờ công ước tính hiển thị ở hàng chỉ số); xem từ trên xuống, xác nhận sai lệch hoặc ghi nhận hợp lệ.
4. **Gửi NPP và theo dõi.** Tải danh sách (CSV/Excel – có sẵn cột lý do và gợi ý xử lý) gửi NPP; ngày hôm sau
   kiểm tra lại các đơn đã báo.

### Các phương pháp – giải thích bằng lời

| Phương pháp | Cách làm | Khi nào hữu ích |
|---|---|---|
| **M1 – Quy tắc nghiệp vụ** | 20 điều kiện viết từ HDSD DMS OneTech và ràng buộc số học của báo cáo: quy đổi chẵn/lẻ, tiền dòng – tiền đầu đơn, đối soát đơn – chuyến xe, trạng thái – thời gian, đồng bộ trạng thái, khuyến mãi, đơn trùng, địa chỉ. | Sai lệch "chắc chắn sai", giải thích được ngay; là **tầng 1**. |
| **M2 – Thống kê** | So mỗi đơn giá, số lượng, giá trị đơn với mức thường của chính SKU/cửa hàng đó (trung vị); lệch quá xa thì cảnh báo. | Đơn giá gõ nhầm, số lượng gấp nhiều lần bình thường. |
| **M3 – Học máy (Isolation Forest, LOF)** | Mô tả mỗi đơn bằng vài chỉ số (lệch giá, lệch số lượng, lệch chuyến xe…) rồi tìm các đơn "lạc loài" so với phần lớn đơn. Không cần dữ liệu đã gắn nhãn. | Sai lệch không theo một quy tắc cụ thể; chỉ xếp hạng mức đáng ngờ. |
| **M5 – So khớp gần đúng** | So địa chỉ giao với địa chỉ đăng ký bất kể khác dấu, viết tắt; so giỏ hàng các đơn cùng cửa hàng tạo gần nhau để tìm đơn trùng. | Địa chỉ viết nhiều kiểu, đơn bị gửi hai lần. |
| **M4 – Kết hợp hai tầng** (mặc định) | Tầng 1 = đơn vi phạm quy tắc M1. Tầng 2 = các đơn còn lại, xếp theo thứ hạng cao nhất trong M2, M3-LOF, M5; cảnh báo khi đơn thuộc nhóm {so(100 * (1 - NGUONG_TANG2), 1)}% đơn đáng ngờ nhất của ít nhất một phương pháp. | Danh sách duy nhất, đã ưu tiên, dùng hằng ngày. |

### Đọc kết quả

- **Điểm**: càng cao càng đáng ngờ. Với M4, đơn tầng 1 có điểm ≥ 2, đơn tầng 2 có điểm trong khoảng 0–1.
- **Lý do**: mã quy tắc và câu mô tả ngắn; trang Chi tiết đơn hiện giá trị cụ thể bị lệch và tô đỏ dòng hàng lệch.
- **Đối chiếu nhãn** (chỉ có trên dữ liệu nền/thực nghiệm): lỗi tự nhiên đã biết và sai lệch mô phỏng, dùng để
  đánh giá phương pháp – dữ liệu vận hành thực tế không có cột này.
- Cảnh báo tầng 2 **không khẳng định có lỗi**: đơn lớn hợp lệ, mức giá khác của bảng giá vẫn có thể bị xếp cao.

### Nguồn dữ liệu trong ứng dụng

- **Dữ liệu nền**: dữ liệu xuất từ môi trường triển khai DMS OneTech, đã ẩn danh (1 NPP, 2.164 đơn).
- **Dữ liệu thực nghiệm**: dữ liệu nền có chèn sai lệch mô phỏng có căn cứ (kịch bản A: 10 loại lỗi theo tỷ lệ
  1%/3%/5%; kịch bản B: một loại lỗi, 50 ca) và bất thường hợp lệ H1/H2 để đo báo động giả.
- **Tải lên**: 3 tệp CSV theo cấu trúc cột ở thanh bên (mục *Cấu trúc tệp yêu cầu*).
"""


# ======================================================================= main
def main():
    st.markdown("""<style>
    .block-container {padding-top: 2.2rem; padding-bottom: 2rem;}
    [data-testid="stMetricValue"] {font-size: 1.55rem;}
    [data-testid="stMetricLabel"] p {font-size: 0.85rem;}
    h2 {font-size: 1.6rem !important;}
    h3 {font-size: 1.2rem !important; padding-top: 0.6rem !important;}
    /* màn hình hẹp: hàng 6 chỉ số xuống 2 hàng × 3 để không bị cắt chữ */
    @media (max-width: 900px) {
      div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"]) {flex-wrap: wrap; row-gap: 0.75rem;}
      div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"]) > div[data-testid="stColumn"]
        {flex: 1 1 calc(33.3% - 1rem) !important; min-width: calc(33.3% - 1rem) !important;}
    }
    </style>""", unsafe_allow_html=True)
    with st.spinner("Đang nạp dữ liệu nền…"):
        nen()
    trang, nguon, ts = thanh_ben()
    if trang == "Hướng dẫn":
        st.markdown(HUONG_DAN)
        return

    with st.spinner("Đang chạy các bộ phát hiện…"):
        if nguon == "Dữ liệu nền":
            R = phan_tich_nen()
            mo_ta = "Dữ liệu nền (xuất DMS OneTech, đã ẩn danh)"
        elif nguon == "Dữ liệu thực nghiệm":
            R = phan_tich_thuc_nghiem(**ts)
            mo_ta = (f"Dữ liệu thực nghiệm – kịch bản {ts['kich_ban']}, "
                     + (f"tỷ lệ {ts['tham_so']:.0%}" if ts["kich_ban"] == "A" else f"lỗi {ts['tham_so']}")
                     + f", seed {ts['seed']}")
        else:
            tep = [ts[k] for k in COT_BAT_BUOC]
            if not all(tep):
                st.markdown("## Tải lên dữ liệu")
                st.info("Chọn đủ 3 tệp CSV ở thanh bên: đầu đơn, chi tiết đơn và bảng kê chuyến xe. "
                        "Xem mục *Cấu trúc tệp yêu cầu* để biết các cột bắt buộc.", icon=":material/upload_file:")
                return
            R = phan_tich_tai_len(*[x.getvalue() for x in tep])
            if "loi" in R:
                st.markdown("## Tải lên dữ liệu")
                st.error("Không dùng được dữ liệu tải lên:\n\n" + "\n".join(f"- {e}" for e in R["loi"]),
                         icon=":material/error:")
                return
            mo_ta = "Dữ liệu tải lên (" + ", ".join(x.name for x in tep) + ")"

    _, base, _ = nen()
    natural = base.natural if nguon != "Tải lên tệp CSV" else None
    b = bang_don(R["kq"], R["h"], R["nhan"], natural)
    f = bo_loc(b, R["h"])
    if trang == "Danh sách cảnh báo":
        trang_danh_sach(R, b, f, nguon, mo_ta)
    else:
        ds, _ = danh_sach_canh_bao(b[f["mask"]], f["pp"], f["k"])
        if f["nhom"]:
            ds = ds[ds.nhom.map(lambda g: bool(set(g) & set(f["nhom"])))]
        trang_chi_tiet(R, b, f, ds.ma_don.tolist(), mo_ta)


main()
