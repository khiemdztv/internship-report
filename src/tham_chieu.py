"""Dữ liệu danh mục (master data) mà bộ phát hiện được phép dùng – tương ứng các danh mục có sẵn trên DMS thật.

Không có bảng giá (bản xuất DMS không kèm bảng giá) và không có nhãn lỗi.
"""
from dataclasses import dataclass

import pandas as pd


@dataclass
class ThamChieu:
    he_so: pd.Series              # ma_sp -> hệ số quy đổi chẵn/lẻ (danh mục sản phẩm)
    sku: pd.DataFrame             # bảng tham chiếu SKU: tên, ngành hàng, trọng lượng/đơn vị lẻ
    pct_km_hop_le: set            # các mức % khuyến mãi của chương trình đang chạy (danh mục CTKM)
    cap_trang_thai_hop_le: set    # (trạng thái SFA, trạng thái phân hệ NPP) khi đồng bộ đúng
    dia_chi_dang_ky: pd.Series    # ma_ch -> địa chỉ đăng ký (danh mục cửa hàng)


def tao_tham_chieu(base):
    h = base.header
    return ThamChieu(
        he_so=base.sku["he_so"],
        sku=base.sku,
        pct_km_hop_le=set(base.detail.loc[base.detail.pct_km > 0, "pct_km"].unique()),
        cap_trang_thai_hop_le={(s, s) for s in h.trang_thai.unique()},
        dia_chi_dang_ky=h.groupby("ma_ch").dia_chi_giao.agg(lambda s: s.mode().iat[0]),
    )
