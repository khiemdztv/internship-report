"""Chụp ảnh cắt vùng của bảng cảnh báo (Streamlit) cho báo cáo: Hình 4.3 và Hình PL7.1–PL7.3.

Yêu cầu: dashboard đang chạy (cd project && streamlit run app.py --server.headless true --server.port 8599),
Playwright + Google Chrome. Chạy:  python -W ignore project/tools/chup_dashboard.py [--port 8599] [--debug]

Nguyên tắc để chữ đọc được khi in rộng ≤ 15,5 cm: viewport hẹp (760 px CSS, chữ bảng 14 px → khoảng 8,5–9,5 pt
khi in), chỉ cắt vùng cần thiết; ảnh lưu 2,5× (device scale) kèm DPI để Word đặt đúng bề rộng in.
Dữ liệu: mặc định của dashboard = dữ liệu thực nghiệm, kịch bản A, tỷ lệ 3%, seed 1, xếp hạng M4.
Ra (bao_cao/figures/):
  h4_6_dashboard_crop.png  Hình 4.3  – dòng nguồn dữ liệu + hàng chỉ số + 7 dòng đầu danh sách cảnh báo
  h4_dashboard_1.png       Hình PL7.1 – danh sách cảnh báo (cột mã đơn ghim, cuộn ngang tới cột Lý do)
  h4_dashboard_2.png       Hình PL7.3 – chi tiết đơn: dòng hàng tô đỏ + vi phạm + gợi ý xử lý
  h4_dashboard_3.png       Hình PL7.2 – trang hướng dẫn: quy trình kiểm tra hằng ngày
"""
from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "bao_cao" / "figures"
DBG = Path(__file__).resolve().parent / "_review5"
VIEW_W, VIEW_H, SCALE = 760, 1900, 2.5
VIEW_W_43 = 730          # viewport riêng cho Hình 4.3 (xem chú thích trong main)
PRINT_MAX_CM = 15.5
DON_MINH_HOA = "DH002117"  # Hình PL7.3: đơn "Đã đóng" có dòng lệch bảng kê (sai lệch E1 mô phỏng)


def save(img: Image.Image, name: str, css_w: float, print_cm: float):
    """Lưu PNG với DPI sao cho bề rộng in = print_cm (≤ 15,5 cm). css_w: bề rộng vùng cắt (px CSS)."""
    print_cm = min(print_cm, PRINT_MAX_CM)
    dpi = img.width / (print_cm / 2.54)
    img.save(FIG / name, dpi=(dpi, dpi))
    # cỡ chữ in của chữ 14 px CSS (chữ bảng / chú thích của Streamlit)
    pt = 14 * (print_cm / 2.54 * 72) / css_w
    print(f"  {name}: {img.width}×{img.height} px, in {print_cm:.1f} cm → chữ 14px ≈ {pt:.1f} pt")


def shot(pg, clip: dict) -> Image.Image:
    return Image.open(io.BytesIO(pg.screenshot(clip=clip, full_page=True)))


def box(loc):
    b = loc.bounding_box()
    if b is None:
        raise RuntimeError(f"không thấy phần tử {loc}")
    return b


def wait_ready(pg, text, timeout=300000):
    pg.get_by_text(text, exact=False).first.wait_for(timeout=timeout)
    # chờ hết spinner / trạng thái chạy
    pg.wait_for_function("() => !document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=timeout)
    pg.wait_for_timeout(2500)


def sidebar_open(pg) -> bool:
    b = pg.locator('[data-testid="stSidebar"]').first.bounding_box()
    return bool(b) and b["x"] + b["width"] > 50


def close_sidebar(pg):
    if not sidebar_open(pg):
        return
    btn = pg.locator('[data-testid="stSidebarCollapseButton"]').first
    pg.locator('[data-testid="stSidebarHeader"]').first.hover()
    inner = btn.locator("button")
    (inner.first if inner.count() else btn).click(force=True)
    pg.wait_for_timeout(1500)
    if sidebar_open(pg):
        raise RuntimeError("không đóng được thanh bên")


def open_page(pg, label):
    """Chọn trang qua radio ở thanh bên (mở thanh bên nếu đang đóng), rồi đóng lại thanh bên."""
    if not sidebar_open(pg):
        pg.locator('[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"] button'
                   ).first.click(force=True)
        pg.wait_for_timeout(1500)
    pg.locator('[data-testid="stSidebar"]').get_by_text(label, exact=True).first.click()
    pg.wait_for_timeout(1500)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8599)
    ap.add_argument("--debug", action="store_true", help="lưu ảnh toàn trang vào tools/_review3 để soát")
    a = ap.parse_args()
    url = f"http://localhost:{a.port}"
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome", headless=True)
        ctx = br.new_context(viewport={"width": VIEW_W, "height": VIEW_H}, device_scale_factor=SCALE,
                             locale="vi-VN")
        pg = ctx.new_page()
        pg.goto(url)
        wait_ready(pg, "Danh sách cảnh báo theo mức ưu tiên")
        close_sidebar(pg)
        if a.debug:
            pg.screenshot(path=str(DBG / "dbg_danh_sach.png"), full_page=True)

        # ---- Hình 4.3: dòng nguồn dữ liệu + hàng chỉ số + 7 dòng đầu bảng.
        # Thu hẹp viewport (VIEW_W_43) để mép phải ô chỉ số trùng mép phải cột "Giá trị đơn (đ)" (độ rộng cột cố
        # định ≈ 698 px tính từ mép trái bảng) → cắt đủ ô chỉ số và cột giá trị, không lộ cột "Lý do".
        pg.set_viewport_size({"width": VIEW_W_43, "height": VIEW_H})
        pg.wait_for_timeout(2500)
        main_box = box(pg.locator('[data-testid="stMainBlockContainer"], .block-container').first)
        cap = box(pg.locator('[data-testid="stMainBlockContainer"] [data-testid="stCaptionContainer"]').first)
        grid = pg.locator('[data-testid="stDataFrame"]').first
        g = box(grid)
        x0 = main_box["x"] + 16
        x1 = g["x"] + g["width"]  # = mép phải ô chỉ số
        row_h = 35
        y0 = cap["y"] - 6  # bỏ tiêu đề trang (trùng tên hình), giữ dòng mô tả nguồn dữ liệu
        y1 = g["y"] + 36 + 7 * row_h + 2
        clip = {"x": x0 - 4, "y": y0, "width": x1 - x0 + 8, "height": y1 - y0}
        save(shot(pg, clip), "h4_6_dashboard_crop.png", clip["width"], PRINT_MAX_CM)
        if a.debug:
            pg.screenshot(path=str(DBG / "dbg_hinh_4_3.png"), full_page=True)
        pg.set_viewport_size({"width": VIEW_W, "height": VIEW_H})
        pg.wait_for_timeout(2500)
        grid = pg.locator('[data-testid="stDataFrame"]').first
        g = box(grid)

        # ---- PL7.1: cuộn ngang bảng (cột #, Mã đơn ghim) tới cột Lý do, 12 dòng
        grid.hover(position={"x": g["width"] * 0.6, "y": 120})
        pg.mouse.wheel(525, 0)  # = tổng độ rộng các cột Tầng … Giá trị đơn
        pg.wait_for_timeout(800)
        clip = {"x": g["x"] - 2, "y": g["y"] - 2, "width": g["width"] + 4, "height": 36 + 12 * row_h + 4}
        save(shot(pg, clip), "h4_dashboard_1.png", clip["width"], PRINT_MAX_CM)
        if a.debug:
            pg.screenshot(path=str(DBG / "dbg_danh_sach_cuon.png"), full_page=True)

        # ---- PL7.2: chi tiết đơn – chọn cảnh báo đầu tiên có dòng hàng tô đỏ
        open_page(pg, "Chi tiết đơn")
        wait_ready(pg, "Chi tiết đơn hàng")
        close_sidebar(pg)
        sel = pg.locator('[data-testid="stMainBlockContainer"] [data-testid="stSelectbox"]').first
        # Đơn minh họa: DON_MINH_HOA – đơn "Đã đóng" bị lệch bảng kê (R10); không dùng đơn đã hủy
        sel.click()
        pg.keyboard.type(DON_MINH_HOA)
        pg.wait_for_timeout(400)
        pg.locator('[role="option"]').filter(has_text=DON_MINH_HOA).first.click()
        pg.wait_for_timeout(2500)
        if not pg.get_by_text("Tô đỏ:", exact=False).count():
            raise RuntimeError(f"Đơn {DON_MINH_HOA} không có dòng tô đỏ")
        print(f"  chi tiết: đơn {DON_MINH_HOA}")
        if a.debug:
            pg.screenshot(path=str(DBG / "dbg_chi_tiet.png"), full_page=True)
        mb = box(pg.locator('[data-testid="stMainBlockContainer"], .block-container').first)
        xl, w = mb["x"] + 12, mb["width"] - 24
        alert = box(pg.locator('[data-testid="stAlert"]').first)
        cap = box(pg.get_by_text("Tô đỏ:", exact=False).first)
        top = shot(pg, {"x": xl, "y": alert["y"] - 4, "width": w, "height": cap["y"] + cap["height"] + 8 - alert["y"]})
        h_gy = box(pg.get_by_text("Gợi ý thao tác cho NVTK", exact=True).first)
        end = box(pg.get_by_text("Sau khi xử lý:", exact=False).first)
        bot = shot(pg, {"x": xl, "y": h_gy["y"] - 6, "width": w, "height": end["y"] + end["height"] + 8 - h_gy["y"]})
        gap = int(14 * SCALE)
        img = Image.new("RGB", (top.width, top.height + gap + bot.height), "white")
        img.paste(top, (0, 0))
        img.paste(bot, (0, top.height + gap))
        save(img, "h4_dashboard_2.png", w, PRINT_MAX_CM)

        # ---- PL7.3: trang hướng dẫn – quy trình kiểm tra hằng ngày
        open_page(pg, "Hướng dẫn")
        wait_ready(pg, "Hướng dẫn sử dụng")
        close_sidebar(pg)
        if a.debug:
            pg.screenshot(path=str(DBG / "dbg_huong_dan.png"), full_page=True)
        mb = box(pg.locator('[data-testid="stMainBlockContainer"], .block-container').first)
        xl, w = mb["x"] + 12, mb["width"] - 24
        h2 = box(pg.locator('[data-testid="stMainBlockContainer"] h2').first)
        h3 = box(pg.locator('[data-testid="stMainBlockContainer"] h3').filter(has_text="Các phương pháp").first)
        save(shot(pg, {"x": xl, "y": h2["y"] - 4, "width": w, "height": h3["y"] - 4 - h2["y"]}),
             "h4_dashboard_3.png", w, PRINT_MAX_CM)
        br.close()


if __name__ == "__main__":
    main()
