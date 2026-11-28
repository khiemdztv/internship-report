"""Bước 1 – Lớp 1: chuẩn bị dữ liệu nền.

- Đọc 3 bảng nền xuất từ DMS OneTech (đầu đơn, chi tiết đơn, bảng kê xuất theo chuyến xe).
- Chuẩn hóa tên cột, kiểu dữ liệu; ẩn danh mã/tên cửa hàng, nhân viên, NPP.
- Phát hiện và gán nhãn các lỗi tự nhiên có sẵn trong dữ liệu nền.
- Xây bảng tham chiếu SKU (dùng khi chèn lỗi) và hồ sơ thống kê dữ liệu nền (dùng ở Chương 2).
- Ẩn danh file Issue và Process_Compare (căn cứ thực tế cho danh mục lỗi).
"""
import json
import sys

import numpy as np
import pandas as pd

from utils import load_config, make_codes, normalize_address, read_dms_excel, to_num

sys.stdout.reconfigure(encoding="utf-8")

HEADER_COLS = {
    "Mã SO": "ma_don", "Mã cửa hàng": "ma_ch", "Địa chỉ giao": "dia_chi_giao",
    "Ngày giao dự kiến": "ngay_giao_du_kien", "Trạng thái": "trang_thai",
    "Tổng tiền sản phẩm": "tien_san_pham", "Chiết khấu": "chiet_khau", "Tổng tiền đơn hàng": "tong_tien",
    "Tổng tấn": "tong_tan", "Tổng khối": "tong_khoi", "Tổng Pallet": "tong_pallet",
    "Mã NVBH": "ma_nvbh", "Mã nhà phân phối": "ma_npp", "Loại đơn hàng": "loai_don",
    "Trái tuyến": "trai_tuyen", "Nguồn đơn hàng": "nguon_don", "Đội bán hàng": "doi_ban_hang",
    "Tên NVGH": "nvgh", "Mã chuyến xe": "ma_cx", "Ngày tạo": "ngay_tao",
    "Ngày cập nhật": "ngay_cap_nhat", "Ngày đã giao": "ngay_giao", "Ngày đóng đơn": "ngay_dong",
}
DETAIL_COLS = {
    "Mã đơn hàng": "ma_don", "Mã chuyến xe": "ma_cx", "Mã NVBH": "ma_nvbh",
    "Tình trạng đơn hàng": "trang_thai", "Ngày tạo đơn hàng": "ngay_tao", "Mã CH": "ma_ch",
    "Sub Division": "sub_division", "Group STD SKU": "group_sku", "Mã sản phẩm": "ma_sp",
    "Tên sản phẩm": "ten_sp", "Đơn giá": "don_gia", "Hệ số quy đổi chẵn/lẻ": "he_so",
    "SL Chẵn": "sl_chan", "SL lẻ": "sl_le", "Tổng chẵn": "tong_chan", "Tổng lẻ": "tong_le",
    "Trọng lượng (lẻ), đvt: kg": "trong_luong_kg", "Thành tiền trước CK": "tien_truoc_ck",
    "Chiết khấu": "chiet_khau", "% Khuyến mại": "pct_km", "Giá trị sau CK": "tien_sau_ck",
    "Hàng KM": "hang_km", "Giá trị hàng KM": "gia_tri_km",
}
TRIP_COLS = {
    "Mã đơn hàng": "ma_don", "Mã chuyến xe": "ma_cx", "Khuyến mãi": "hang_km", "Mã cửa hàng": "ma_ch",
    "Mã sản phẩm": "ma_sp", "Số lượng Chẵn": "sl_chan", "SL (lẻ)": "sl_le",
    "Trọng lượng (kg)": "trong_luong_kg", "Thành tiền": "tien_truoc_ck", "Chiết khấu": "chiet_khau",
    "Tổng tiền sau CK": "tien_sau_ck", "Thể tích (M3)": "the_tich_m3",
}
NUM = ["tien_san_pham", "chiet_khau", "tong_tien", "tong_tan", "tong_khoi", "tong_pallet", "don_gia", "he_so",
       "sl_chan", "sl_le", "tong_chan", "tong_le", "trong_luong_kg", "tien_truoc_ck", "pct_km", "tien_sau_ck",
       "gia_tri_km", "the_tich_m3"]


def select(df, mapping, name):
    missing = [c for c in mapping if c not in df.columns]
    if missing:
        raise KeyError(f"{name}: thiếu cột {missing}")
    out = df[list(mapping)].rename(columns=mapping)
    for c in out.columns:
        if c in NUM:
            out[c] = to_num(out[c])
    return out


def main():
    cfg = load_config()
    P = cfg["paths"]
    for k in ("processed", "private", "reference"):
        P[k].mkdir(parents=True, exist_ok=True)

    # ---------- Đọc ----------
    header = select(read_dms_excel(P["raw_sales"] / cfg["files"]["header"]), HEADER_COLS, "header")
    detail = select(read_dms_excel(P["raw_sales"] / cfg["files"]["detail"]), DETAIL_COLS, "detail")
    trip = select(read_dms_excel(P["raw_sales"] / cfg["files"]["trip"]), TRIP_COLS, "trip")
    trip = trip[trip["ma_don"].astype(str).str.match(r"^[A-Z]-\d")]      # mã đơn W-/D-/R-; bỏ dòng tổng cộng
    trip["ma_cx"] = trip["ma_cx"].replace("-", np.nan)

    for c in ("ngay_giao_du_kien", "ngay_tao", "ngay_cap_nhat", "ngay_giao", "ngay_dong"):
        header[c] = pd.to_datetime(header[c], errors="coerce")
    detail["ngay_tao"] = pd.to_datetime(detail["ngay_tao"], format="%d/%m/%Y %H:%M:%S", errors="coerce")
    for df in (header, detail, trip):
        df["ma_don"] = df["ma_don"].astype(str).str.strip()
    for df in (detail, trip):
        df["ma_sp"] = df["ma_sp"].astype(str).str.strip()

    # ---------- Ẩn danh ----------
    maps = {
        "ma_ch": make_codes(pd.concat([header.ma_ch, detail.ma_ch, trip.ma_ch]).astype(str), "CH"),
        "ma_nvbh": make_codes(pd.concat([header.ma_nvbh, detail.ma_nvbh]).astype(str), "NVBH", 2),
        "nvgh": make_codes(header.nvgh.astype(str), "NVGH", 2),
        "ma_npp": make_codes(header.ma_npp.astype(str), "NPP", 2),
        "ma_don": {v: f"DH{i:06d}" for i, v in enumerate(sorted(header.ma_don.unique()), 1)},
    }
    extra = sorted(set(trip.ma_don) - set(maps["ma_don"]))               # đơn chỉ có trong bảng kê
    maps["ma_don"].update({v: f"DHX{i:04d}" for i, v in enumerate(extra, 1)})
    for df in (header, detail, trip):
        for col, m in maps.items():
            if col in df:
                df[col] = df[col].astype(str).map(m).where(df[col].notna())
    pd.DataFrame([(col, k, v) for col, m in maps.items() for k, v in m.items()],
                 columns=["cot", "gia_tri_goc", "ma_an_danh"]).to_csv(P["private"] / "bang_tra_an_danh.csv",
                                                                      index=False, encoding="utf-8-sig")

    # ---------- Lỗi tự nhiên ----------
    nat = []
    closed = header.trang_thai.isin(["Đã đóng", "Đã giao"]) & header.ngay_giao.isna()
    nat += [(d, None, "dau_don", "E6", "Đơn đã đóng/đã giao nhưng thiếu ngày giao") for d in header.loc[closed, "ma_don"]]

    conv = detail.sl_chan * detail.he_so + detail.sl_le != detail.tong_le
    nat += [(r.ma_don, r.ma_sp, "chi_tiet", "E2", f"SL chẵn×hệ số+lẻ={r.sl_chan * r.he_so + r.sl_le:g} ≠ tổng lẻ={r.tong_le:g}")
            for r in detail[conv].itertuples()]

    a = detail.groupby(["ma_don", "ma_sp"])[["sl_chan", "sl_le"]].sum()
    b = trip.groupby(["ma_don", "ma_sp"])[["sl_chan", "sl_le"]].sum()
    j = a.join(b, how="outer", lsuffix="_don", rsuffix="_cx")
    only_trip = j.sl_chan_don.isna()
    diff = j.sl_chan_don.notna() & j.sl_chan_cx.notna() & ((j.sl_chan_don != j.sl_chan_cx) | (j.sl_le_don != j.sl_le_cx))
    nat += [(i[0], i[1], "bang_ke_cx", "E1", f"Đơn {r.sl_chan_don:g}/{r.sl_le_don:g} ≠ CX {r.sl_chan_cx:g}/{r.sl_le_cx:g} (chẵn/lẻ)")
            for i, r in j[diff].iterrows()]
    nat += [(i[0], i[1], "bang_ke_cx", "E1", "Dòng có trong bảng kê CX nhưng không có trong chi tiết đơn")
            for i in j[only_trip].index]

    line_sum = detail.groupby("ma_don").tien_sau_ck.sum()
    hdiff = (header.set_index("ma_don").tong_tien - line_sum).abs() > 1
    nat += [(d, None, "dau_don", "E3", "Tổng tiền đầu đơn ≠ tổng các dòng") for d in hdiff[hdiff].index]

    header["dia_chi_chuan"] = header.dia_chi_giao.map(normalize_address)
    addr = header.groupby("ma_ch").dia_chi_giao.nunique()
    nat += [(None, None, "danh_muc_ch", "E10", f"{c}: {n} cách viết địa chỉ giao khác nhau") for c, n in addr[addr > 1].items()]

    # Đơn lặp (phát hiện khi xây bộ quy tắc R19): cùng cửa hàng, cùng giỏ hàng, tạo sau đơn trước <= 15 phút, chưa hủy
    dd = detail.sort_values(["ma_don", "ma_sp", "hang_km", "tong_le"])
    gio = (dd.ma_sp + ":" + dd.hang_km + ":" + dd.tong_le.astype(str)).groupby(dd.ma_don).agg("|".join)
    x = header.loc[header.trang_thai != "Đã hủy", ["ma_don", "ma_ch", "ngay_tao"]]
    x = x.assign(gio=x.ma_don.map(gio)).dropna(subset=["gio"]).sort_values(["ngay_tao", "ma_don"])
    g = x.groupby(["ma_ch", "gio"], sort=False)
    x = x.assign(truoc=g.ma_don.shift(), cach=(x.ngay_tao - g.ngay_tao.shift()).dt.total_seconds() / 60)
    dup = x[x.cach <= cfg["rules"]["cua_so_trung_phut"]]
    nat += [(r.ma_don, None, "dau_don", "E8", f"Lặp giỏ hàng của đơn {r.truoc}, tạo sau {r.cach:.1f} phút")
            for r in dup.itertuples()]

    natural = pd.DataFrame(nat, columns=["ma_don", "ma_sp", "bang", "loai_loi", "mo_ta"])
    natural.to_csv(P["processed"] / "loi_tu_nhien.csv", index=False, encoding="utf-8-sig")

    # ---------- Lưu dữ liệu nền ----------
    header.to_csv(P["processed"] / "dau_don.csv", index=False, encoding="utf-8-sig")
    detail.to_csv(P["processed"] / "chi_tiet_don.csv", index=False, encoding="utf-8-sig")
    trip.to_csv(P["processed"] / "bang_ke_cx.csv", index=False, encoding="utf-8-sig")

    # ---------- Bảng tham chiếu SKU ----------
    sell = detail[detail.hang_km == "N"]
    mode = lambda s: s.mode().iat[0] if not s.mode().empty else np.nan
    sku = detail.groupby("ma_sp").agg(
        ten_sp=("ten_sp", "first"), sub_division=("sub_division", "first"), group_sku=("group_sku", "first"),
        he_so=("he_so", mode), so_dong=("ma_don", "size"), so_don=("ma_don", "nunique"),
        tong_le_trung_vi=("tong_le", "median"), tong_le_p90=("tong_le", lambda s: s.quantile(.9)),
    )
    sku["don_gia_pho_bien"] = sell.groupby("ma_sp").don_gia.agg(mode)
    sku["don_gia_trung_vi"] = sell.groupby("ma_sp").don_gia.median()
    sku["so_muc_gia"] = sell.groupby("ma_sp").don_gia.nunique()
    sku["kg_moi_le"] = (detail.trong_luong_kg / detail.tong_le).groupby(detail.ma_sp).median()
    sku.reset_index().to_csv(P["reference"] / "sku_tham_chieu.csv", index=False, encoding="utf-8-sig")

    # ---------- Hồ sơ thống kê dữ liệu nền ----------
    ok = header.ngay_giao.notna()
    hours = (header.ngay_giao - header.ngay_tao).dt.total_seconds()[ok] / 3600
    close_h = (header.ngay_dong - header.ngay_giao).dt.total_seconds().dropna() / 3600
    per_order = detail.groupby("ma_don")
    profile = {
        "so_don": int(len(header)), "so_dong_chi_tiet": int(len(detail)), "so_dong_bang_ke": int(len(trip)),
        "so_sku": int(detail.ma_sp.nunique()), "so_cua_hang": int(header.ma_ch.nunique()),
        "khoang_thoi_gian": [str(header.ngay_tao.min()), str(header.ngay_tao.max())],
        "trang_thai": header.trang_thai.value_counts().to_dict(),
        "so_dong_moi_don": per_order.size().value_counts().sort_index().to_dict(),
        "gia_tri_don_phan_vi": header.tong_tien.quantile([.1, .25, .5, .75, .9, .99]).round(0).to_dict(),
        "ty_le_dong_hang_km": round(float((detail.hang_km == "Y").mean()), 4),
        "ty_le_don_co_chiet_khau": round(float((header.chiet_khau > 0).mean()), 4),
        "pct_km_gia_tri": detail.pct_km.value_counts().to_dict(),
        "gio_tao_den_giao_phan_vi": hours.quantile([.1, .25, .5, .75, .9]).round(2).to_dict(),
        "gio_giao_den_dong_phan_vi": close_h.quantile([.1, .25, .5, .75, .9]).round(2).to_dict(),
        "co_cau_sub_division": detail.sub_division.value_counts(normalize=True).round(4).to_dict(),
    }
    with open(P["reference"] / "ho_so_du_lieu_nen.json", "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2, default=str)

    # ---------- Căn cứ thực tế: Issue và Process_Compare (ẩn danh) ----------
    iss = pd.read_excel(P["raw_interk"] / cfg["files"]["issue"])
    npp_map = make_codes(iss["NPP"].astype(str), "NPPthat", 2)
    iss = iss.assign(NPP=iss["NPP"].astype(str).map(npp_map)).drop(columns=["Name NPP", "Nhóm"])
    iss.to_csv(P["processed"] / "issue_an_danh.csv", index=False, encoding="utf-8-sig")

    pc = pd.read_excel(P["raw_interk"] / cfg["files"]["process_compare"], sheet_name="Summary")
    kho_map, asm_map = make_codes(pc["Mã kho"].astype(str), "KHO"), make_codes(pc["ASM RS"].astype(str), "ASM", 2)
    pc = pc.assign(**{"Mã kho": pc["Mã kho"].astype(str).map(kho_map), "ASM RS": pc["ASM RS"].astype(str).map(asm_map)})
    pc.drop(columns=["Tên kho"]).to_csv(P["processed"] / "process_compare_tong_hop.csv", index=False, encoding="utf-8-sig")
    det = pd.read_excel(P["raw_interk"] / cfg["files"]["process_compare"], sheet_name="Detail")
    pd.crosstab(det["Trạng thái"], det["Trạng thái SO NPP"]).to_csv(
        P["reference"] / "cap_trang_thai_dong_bo.csv", encoding="utf-8-sig")

    # ---------- Tóm tắt ----------
    print(f"Đầu đơn: {len(header):,} | Chi tiết: {len(detail):,} | Bảng kê CX: {len(trip):,} | SKU: {len(sku)}")
    print(f"Issue: {len(iss)} dòng | Process_Compare: {len(pc)} kho, {len(det):,} SO")
    print("Lỗi tự nhiên theo loại:", natural.loai_loi.value_counts().to_dict())
    print(json.dumps({k: profile[k] for k in ("gio_tao_den_giao_phan_vi", "gia_tri_don_phan_vi", "ty_le_dong_hang_km")},
                     ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
