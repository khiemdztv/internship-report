"""Hàm dùng chung: đọc cấu hình, đọc file Excel xuất từ DMS OneTech."""
import re
import unicodedata
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_config():
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["paths"] = {k: (ROOT / v).resolve() for k, v in cfg["paths"].items()}
    return cfg


def read_dms_excel(path):
    """Đọc báo cáo DMS: bỏ các dòng tiêu đề báo cáo phía trên, tự nhận diện dòng tên cột.

    Dòng tên cột = dòng có nhiều ô khác rỗng nhất trong 15 dòng đầu.
    Tên cột trùng được thêm hậu tố .2, .3...
    """
    raw = pd.read_excel(path, header=None, dtype=object).dropna(how="all")
    hdr = raw.head(15).notna().sum(axis=1).idxmax()
    cols, seen = [], {}
    for c in raw.loc[hdr]:
        c = str(c).strip()
        seen[c] = seen.get(c, 0) + 1
        cols.append(c if seen[c] == 1 else f"{c}.{seen[c]}")
    df = raw.loc[hdr:].iloc[1:].copy()
    df.columns = cols
    return df.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)


def to_num(s):
    return pd.to_numeric(s, errors="coerce")


def strip_accents(text):
    text = unicodedata.normalize("NFD", str(text))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return text.replace("đ", "d").replace("Đ", "D")


def normalize_address(text):
    """Chuẩn hóa địa chỉ để so khớp: bỏ dấu, chữ thường, bỏ ký tự đặc biệt, gộp khoảng trắng."""
    t = strip_accents(text).lower()
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def make_codes(values, prefix, width=3):
    """Ánh xạ giá trị gốc -> mã ẩn danh ổn định (sắp xếp theo giá trị gốc)."""
    uniq = sorted(pd.Series(values).dropna().astype(str).unique())
    return {v: f"{prefix}_{i:0{width}d}" for i, v in enumerate(uniq, 1)}
