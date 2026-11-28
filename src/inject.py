"""Bước 2 – Chèn lỗi có kiểm soát vào dữ liệu nền (thư viện dùng chung cho các bước 02–05).

Một lần chạy = (kịch bản, tham số, seed) -> bản sao dữ liệu nền đã chèn lỗi + bảng nhãn.
- Kịch bản A (hỗn hợp): đủ E1–E10, tỷ lệ theo số đơn (tham số = tỷ lệ).
- Kịch bản B (từng loại): chỉ một loại lỗi, nửa dễ nửa khó (tham số = mã lỗi).
Cả hai kịch bản đều có thêm bất thường hợp lệ H1, H2 (nhãn la_loi = 0) để đo báo động giả.

E2, E4, E5, E8, H1, H2 được chèn *nhất quán số học*: thành tiền, tổng đầu đơn và bảng kê CX được cập nhật
theo, nên không thể phát hiện chúng chỉ bằng kiểm tra số học. E1 và E3 cố ý phá vỡ tính nhất quán.
Không chèn lỗi vào các đơn đã có lỗi tự nhiên.
"""
import zlib
from dataclasses import dataclass

import numpy as np
import pandas as pd

from utils import strip_accents

LOI = ["E1", "E2", "E3", "E4", "E5", "E6", "E7", "E8", "E9", "E10"]
HOP_LE = ["H1", "H2"]
TEN_LOI = {
    "E1": "Lệch SL đơn – chuyến xe", "E2": "Sai quy đổi chẵn/lẻ", "E3": "Sai số học tiền",
    "E4": "Đơn giá bất thường", "E5": "Số lượng bất thường", "E6": "Trạng thái – thời gian mâu thuẫn",
    "E7": "Lệch trạng thái đồng bộ", "E8": "Đơn trùng", "E9": "Khuyến mãi sai", "E10": "Địa chỉ giao không thống nhất",
    "H1": "Đơn lớn hợp lệ", "H2": "Mức giá khác hợp lệ",
}
TIEN = ["tien_truoc_ck", "chiet_khau", "tien_sau_ck"]
DATES = ["ngay_giao_du_kien", "ngay_tao", "ngay_cap_nhat", "ngay_giao", "ngay_dong"]
# Phân hệ NPP chậm một bước so với SFA (biến thể khó của E7)
TRANG_THAI_TRE = {"Đã đóng": "Đang giao", "Đã giao": "Đang giao", "Đang giao": "Chờ giao",
                  "Chờ giao": "Đã gửi đơn", "Đã hủy": "Đã gửi đơn"}
# Biến thể khó của E10: đổi một cách viết tắt
VIET_TAT = [("P. ", "Phường "), ("TP. Hồ Chí Minh", "TP.HCM"), (", Hồ Chí Minh", ""), ("Lê Duẩn", "Lê Duẫn"),
            ("Hồ Chí Minh", "HCM")]
NHAN_COLS = ["error_id", "ma_don", "ma_sp", "bang", "loai_loi", "muc_do", "la_loi", "cot_bi_sua",
             "gia_tri_goc", "gia_tri_moi"]


@dataclass
class Base:
    header: pd.DataFrame
    detail: pd.DataFrame
    trip: pd.DataFrame
    natural: pd.DataFrame      # nhãn lỗi tự nhiên cấp đơn
    sku: pd.DataFrame          # bảng tham chiếu SKU, index = ma_sp
    gia_sku: dict              # ma_sp -> các mức đơn giá bán đã xuất hiện


def load_base(cfg):
    P = cfg["paths"]
    header = pd.read_csv(P["processed"] / "dau_don.csv", parse_dates=DATES, dtype={"ma_cx": str})
    # Cột mô phỏng: trạng thái ở phân hệ NPP. Dữ liệu sạch = đồng bộ đúng = trùng trạng thái SFA
    # (Process_Compare: ngoài "Chưa sync", các cặp trạng thái đều nằm trên đường chéo).
    header["trang_thai_npp"] = header["trang_thai"]
    detail = pd.read_csv(P["processed"] / "chi_tiet_don.csv", parse_dates=["ngay_tao"], dtype={"ma_cx": str})
    trip = pd.read_csv(P["processed"] / "bang_ke_cx.csv", dtype={"ma_cx": str})
    trip = trip[trip.ma_don.isin(header.ma_don)].reset_index(drop=True)   # bỏ đơn chỉ có trong bảng kê
    for df in (header, detail, trip):                                      # số -> float để sửa giá trị lẻ
        num = df.select_dtypes("number").columns
        df[num] = df[num].astype(float)

    nat = pd.read_csv(P["processed"] / "loi_tu_nhien.csv")
    nat = nat[nat.ma_don.notna()][["ma_don", "ma_sp", "bang", "loai_loi"]]
    # E10 tự nhiên ở cấp cửa hàng -> gán cho các đơn có địa chỉ khác cách viết phổ biến nhất của cửa hàng
    modal = header.groupby("ma_ch").dia_chi_giao.agg(lambda s: s.mode().iat[0])
    off = header[header.dia_chi_giao != header.ma_ch.map(modal)]
    nat = pd.concat([nat, off.assign(ma_sp=np.nan, bang="dau_don", loai_loi="E10")[nat.columns]], ignore_index=True)
    nat = nat.assign(muc_do="tu_nhien", la_loi=1)

    sku = pd.read_csv(P["reference"] / "sku_tham_chieu.csv").set_index("ma_sp")
    sell = detail[(detail.hang_km == "N") & (detail.don_gia > 0)]
    gia_sku = sell.groupby("ma_sp").don_gia.agg(lambda s: sorted(s.unique())).to_dict()
    return Base(header, detail, trip, nat, sku, gia_sku)


class Injector:
    def __init__(self, base, rng):
        self.b, self.rng = base, rng
        self.h, self.d, self.t = base.header.copy(), base.detail.copy(), base.trip.copy()
        self.hpos = dict(zip(self.h.ma_don, self.h.index))
        self.tpos = dict(zip(zip(self.t.ma_don, self.t.ma_sp, self.t.hang_km), self.t.index))
        self.used = set(base.natural.ma_don)
        self.labels = []
        self.n_dup = 0

    # ------------------------------------------------------------ chọn vị trí
    def _pick(self, df, mask):
        idx = df.index[mask & ~df.ma_don.isin(self.used)]
        if len(idx) == 0:
            raise RuntimeError("Hết ứng viên để chèn lỗi")
        i = self.rng.choice(idx)
        self.used.add(df.at[i, "ma_don"])
        return i

    def _ban(self):
        """Dòng hàng bán (không phải hàng KM) có đơn giá."""
        return (self.d.hang_km == "N") & (self.d.don_gia > 0) & (self.d.tong_le > 0)

    def _nhan(self, loai, muc_do, ma_don, ma_sp, bang, cot, goc, moi, la_loi=1):
        self.labels.append(dict(error_id=len(self.labels) + 1, ma_don=ma_don, ma_sp=ma_sp, bang=bang,
                                loai_loi=loai, muc_do=muc_do, la_loi=la_loi, cot_bi_sua=cot,
                                gia_tri_goc=str(goc), gia_tri_moi=str(moi)))

    # ------------------------------------------------------------ sửa nhất quán
    def _edit_line(self, i, don_gia=None, tong_le=None, tach_chan_le=True):
        """Đổi đơn giá / tổng lẻ của dòng chi tiết, tính lại tiền và lan truyền lên đầu đơn, bảng kê."""
        d = self.d
        old = d.loc[i].copy()
        if don_gia is not None:
            d.at[i, "don_gia"] = don_gia
        if tong_le is not None:
            hs = d.at[i, "he_so"]
            d.at[i, "tong_le"], d.at[i, "tong_chan"] = tong_le, tong_le / hs
            if tach_chan_le:
                d.at[i, "sl_chan"], d.at[i, "sl_le"] = divmod(tong_le, hs)
            k = tong_le / old.tong_le
            d.at[i, "trong_luong_kg"], d.at[i, "gia_tri_km"] = old.trong_luong_kg * k, old.gia_tri_km * k
        truoc = d.at[i, "don_gia"] * d.at[i, "tong_le"]
        ck = old.chiet_khau * truoc / old.tien_truoc_ck if old.tien_truoc_ck > 0 else 0.0
        d.loc[i, TIEN] = [truoc, ck, truoc - ck]

        new = d.loc[i]
        h = self.hpos[new.ma_don]
        dk = new.trong_luong_kg - old.trong_luong_kg
        self.h.at[h, "tien_san_pham"] += new.tien_truoc_ck - old.tien_truoc_ck
        self.h.at[h, "chiet_khau"] += new.chiet_khau - old.chiet_khau
        self.h.at[h, "tong_tien"] += new.tien_sau_ck - old.tien_sau_ck
        self.h.at[h, "tong_tan"] += dk / 1000
        k = self.tpos.get((new.ma_don, new.ma_sp, new.hang_km))
        if k is not None:
            t = self.t
            if t.at[k, "trong_luong_kg"] > 0:
                dv = t.at[k, "the_tich_m3"] * dk / t.at[k, "trong_luong_kg"]
                t.at[k, "the_tich_m3"] += dv
                self.h.at[h, "tong_khoi"] += dv
            for c in TIEN + ["trong_luong_kg", "sl_chan", "sl_le"]:
                t.at[k, c] += new[c] - old[c]

    # ------------------------------------------------------------ các loại lỗi
    def E1(self, muc):
        t = self.t
        k = self._pick(t, (t.hang_km == "N") & (t.sl_chan >= (1 if muc == "kho" else 0)) & (t.sl_chan + t.sl_le > 0))
        c, l = t.at[k, "sl_chan"], t.at[k, "sl_le"]
        hs = self.b.sku.at[t.at[k, "ma_sp"], "he_so"]
        nc, nl = (0.0, 0.0) if muc == "de" else (max(c - self.rng.integers(1, 3), 0.0), l)
        r = (nc * hs + nl) / (c * hs + l)
        t.loc[k, ["sl_chan", "sl_le"]] = [nc, nl]
        for col in TIEN + ["trong_luong_kg", "the_tich_m3"]:
            t.at[k, col] *= r
        self._nhan("E1", muc, t.at[k, "ma_don"], t.at[k, "ma_sp"], "bang_ke_cx", "sl_chan/sl_le",
                   f"{c:g}/{l:g}", f"{nc:g}/{nl:g}")

    def E2(self, muc):
        d = self.d
        i = self._pick(d, self._ban() & (d.he_so > 1) & (d.sl_chan >= 1))
        c, l, hs, old = d.at[i, "sl_chan"], d.at[i, "sl_le"], d.at[i, "he_so"], d.at[i, "tong_le"]
        if muc == "de":
            new = c + l                                  # quên nhân hệ số quy đổi
        else:
            new = (c + (1 if c == 1 or self.rng.random() < .5 else -1)) * hs + l   # lệch đúng 1 thùng
        self._edit_line(i, tong_le=float(new), tach_chan_le=False)
        self._nhan("E2", muc, d.at[i, "ma_don"], d.at[i, "ma_sp"], "chi_tiet", "tong_le", old, new)

    def E3(self, muc):
        eps = self.rng.uniform(.10, .50) if muc == "de" else self.rng.uniform(.002, .01)
        sign = self.rng.choice([-1, 1])
        if self.rng.random() < .5:
            d = self.d
            i = self._pick(d, d.tien_sau_ck >= 200_000)
            old = d.at[i, "tien_sau_ck"]
            d.at[i, "tien_sau_ck"] = new = round(old * (1 + sign * eps))
            self._nhan("E3", muc, d.at[i, "ma_don"], d.at[i, "ma_sp"], "chi_tiet", "tien_sau_ck", old, new)
        else:
            h = self.h
            j = self._pick(h, h.tong_tien >= 200_000)
            old = h.at[j, "tong_tien"]
            h.at[j, "tong_tien"] = new = round(old * (1 + sign * eps))
            self._nhan("E3", muc, h.at[j, "ma_don"], None, "dau_don", "tong_tien", old, new)

    def E4(self, muc):
        d = self.d
        i = self._pick(d, self._ban())
        old = d.at[i, "don_gia"]
        if muc == "de":
            f = self.rng.choice([10, .1])
        else:
            f = 1 + self.rng.choice([-1, 1]) * self.rng.uniform(.15, .30)
        new = max(round(old * f, -2), 100.0)
        self._edit_line(i, don_gia=new)
        self._nhan("E4", muc, d.at[i, "ma_don"], d.at[i, "ma_sp"], "chi_tiet", "don_gia", old, new)

    def E5(self, muc):
        d = self.d
        i = self._pick(d, self._ban())
        old = d.at[i, "tong_le"]
        f = self.rng.uniform(10, 20) if muc == "de" else self.rng.uniform(3, 5)
        new = float(max(round(old * f), old + 1))
        self._edit_line(i, tong_le=new)
        self._nhan("E5", muc, d.at[i, "ma_don"], d.at[i, "ma_sp"], "chi_tiet", "tong_le", old, new)

    def E6(self, muc):
        h = self.h
        if muc == "de":                                    # đã đóng nhưng mất ngày giao
            j = self._pick(h, (h.trang_thai == "Đã đóng") & h.ngay_giao.notna())
            cot, old, new = "ngay_giao", h.at[j, "ngay_giao"], pd.NaT
        elif self.rng.random() < .5:                       # ngày giao trước ngày tạo
            j = self._pick(h, h.ngay_giao.notna())
            cot, old = "ngay_giao", h.at[j, "ngay_giao"]
            new = h.at[j, "ngay_tao"] - pd.Timedelta(minutes=int(self.rng.integers(5, 121)))
        else:                                              # đang giao/đã giao/đã đóng nhưng không có chuyến xe
            j = self._pick(h, h.trang_thai.isin(["Đang giao", "Đã giao", "Đã đóng"]) & h.ma_cx.notna())
            cot, old, new = "ma_cx", h.at[j, "ma_cx"], np.nan
        h.at[j, cot] = new
        self._nhan("E6", muc, h.at[j, "ma_don"], None, "dau_don", cot, old, new)

    def E7(self, muc):
        h = self.h
        if muc == "de":
            j = self._pick(h, h.trang_thai.isin(["Đã gửi đơn", "Đã hủy"]))
            new = "Chưa sync"
        else:
            j = self._pick(h, h.trang_thai.isin(list(TRANG_THAI_TRE)))
            new = TRANG_THAI_TRE[h.at[j, "trang_thai"]]
        old = h.at[j, "trang_thai_npp"]
        h.at[j, "trang_thai_npp"] = new
        self._nhan("E7", muc, h.at[j, "ma_don"], None, "dau_don", "trang_thai_npp", old, new)

    def E8(self, muc):
        h = self.h
        j = self._pick(h, h.trang_thai != "Đã hủy")
        src = h.at[j, "ma_don"]
        self.n_dup += 1
        dup = f"DHT{self.n_dup:05d}"
        shift = pd.Timedelta(minutes=int(self.rng.integers(1, 11)))

        row = h.loc[[j]].assign(ma_don=dup)
        row[DATES] += shift
        self.h = h = pd.concat([h, row], ignore_index=True)
        self.hpos[dup] = h.index[-1]
        lines = self.d[self.d.ma_don == src].assign(ma_don=dup)
        lines["ngay_tao"] += shift
        self.d = pd.concat([self.d, lines], ignore_index=True)
        trips = self.t[self.t.ma_don == src].assign(ma_don=dup)
        self.t = pd.concat([self.t, trips], ignore_index=True)
        n = len(trips)
        self.tpos.update(zip(zip(trips.ma_don, trips.ma_sp, trips.hang_km), self.t.index[len(self.t) - n:]))
        self.used.add(dup)

        cot, moi = "toàn bộ đơn", dup
        if muc == "kho":                                   # đơn lặp bị sửa SL một dòng
            cand = self.d.index[(self.d.ma_don == dup) & self._ban()]
            if len(cand):
                i = self.rng.choice(cand)
                old = self.d.at[i, "tong_le"]
                self._edit_line(i, tong_le=old + self.d.at[i, "he_so"])
                cot, moi = f"toàn bộ đơn; tong_le {self.d.at[i, 'ma_sp']}", f"{dup}; {old:g}->{self.d.at[i, 'tong_le']:g}"
        self._nhan("E8", muc, dup, None, "dau_don", cot, src, moi)

    def E9(self, muc):
        d = self.d
        if muc == "de":                                    # hàng KM bị tính tiền
            i = self._pick(d, (d.hang_km == "Y") & (d.tong_le > 0) & d.ma_sp.isin(list(self.b.gia_sku)))
            old = d.at[i, "don_gia"]
            new = float(self.b.sku.at[d.at[i, "ma_sp"], "don_gia_pho_bien"])
            self._edit_line(i, don_gia=new)
            cot = "don_gia (hàng KM)"
        else:                                              # % KM ngoài mức của chương trình
            i = self._pick(d, (d.pct_km > 0) & (d.tien_truoc_ck > 0))
            old = d.at[i, "pct_km"]
            new = float(old + self.rng.integers(5, 13))
            d.at[i, "pct_km"] = new
            ck = d.at[i, "tien_truoc_ck"] * new / 100
            o_ck = d.at[i, "chiet_khau"]
            d.at[i, "chiet_khau"], d.at[i, "tien_sau_ck"] = ck, d.at[i, "tien_truoc_ck"] - ck
            hh = self.hpos[d.at[i, "ma_don"]]
            self.h.at[hh, "chiet_khau"] += ck - o_ck
            self.h.at[hh, "tong_tien"] -= ck - o_ck
            k = self.tpos.get((d.at[i, "ma_don"], d.at[i, "ma_sp"], d.at[i, "hang_km"]))
            if k is not None:
                self.t.at[k, "chiet_khau"] += ck - o_ck
                self.t.at[k, "tien_sau_ck"] -= ck - o_ck
            cot = "pct_km"
        self._nhan("E9", muc, d.at[i, "ma_don"], d.at[i, "ma_sp"], "chi_tiet", cot, old, new)

    def E10(self, muc):
        h = self.h
        j = self._pick(h, h.dia_chi_giao.notna())
        old = h.at[j, "dia_chi_giao"]
        if muc == "de":
            new = strip_accents(old).lower().replace(",", "")
        else:
            opts = [(a, b) for a, b in VIET_TAT if a in old]
            a, b = opts[self.rng.integers(len(opts))] if opts else (",", "")
            new = old.replace(a, b, 1)
        h.at[j, "dia_chi_giao"] = new
        self._nhan("E10", muc, h.at[j, "ma_don"], None, "dau_don", "dia_chi_giao", old, new)

    def H1(self, muc):
        h = self.h
        j = self._pick(h, (h.trang_thai != "Đã hủy") & (h.chiet_khau > 0))
        don = h.at[j, "ma_don"]
        f = self.rng.uniform(3, 5)
        for i in self.d.index[(self.d.ma_don == don) & (self.d.tong_le > 0)]:
            self._edit_line(i, tong_le=float(round(self.d.at[i, "tong_le"] * f)))
        self._nhan("H1", "hop_le", don, None, "chi_tiet", "tong_le (cả đơn)", 1, round(f, 2), la_loi=0)

    def H2(self, muc):
        d = self.d
        multi = [s for s, g in self.b.gia_sku.items() if len(g) >= 2]
        i = self._pick(d, self._ban() & d.ma_sp.isin(multi))
        old = d.at[i, "don_gia"]
        other = [g for g in self.b.gia_sku[d.at[i, "ma_sp"]] if g != old]
        new = float(other[self.rng.integers(len(other))])
        self._edit_line(i, don_gia=new)
        self._nhan("H2", "hop_le", d.at[i, "ma_don"], d.at[i, "ma_sp"], "chi_tiet", "don_gia", old, new, la_loi=0)


# ---------------------------------------------------------------- điều phối
def danh_sach_lan_chay(cfg):
    c = cfg["inject"]
    runs = [("A", r, s) for r in c["ty_le"] for s in range(1, c["so_seed_a"] + 1)]
    runs += [("B", e, s) for e in LOI for s in range(1, c["so_seed_b"] + 1)]
    return runs


def chay(base, cfg, kich_ban, tham_so, seed):
    """Trả về (header, detail, trip, nhan) cho một lần chạy."""
    c = cfg["inject"]
    key = zlib.crc32(f"{kich_ban}|{tham_so}|{seed}".encode())
    rng = np.random.default_rng([cfg["seed"], key])
    n_don = len(base.header)

    if kich_ban == "A":
        n = round(tham_so * n_don)
        loai = list(np.resize(rng.permutation(LOI), n))
        muc = list(rng.choice(["de", "kho"], n, p=[1 - c["ty_le_kho"], c["ty_le_kho"]]))
    else:
        n = c["so_ca_b"]
        loai, muc = [tham_so] * n, ["de"] * (n - n // 2) + ["kho"] * (n // 2)
    n_hl = round(c["ty_le_hop_le"] * n_don)
    loai += list(np.resize(HOP_LE, n_hl))
    muc += ["hop_le"] * n_hl

    inj = Injector(base, rng)
    for k in rng.permutation(len(loai)):
        getattr(inj, loai[k])(muc[k])
    nhan = pd.DataFrame(inj.labels, columns=NHAN_COLS).assign(kich_ban=kich_ban, tham_so=str(tham_so), seed=seed)
    return inj.h, inj.d, inj.t, nhan
