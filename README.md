# Phát hiện sai lệch dữ liệu đơn hàng trên DMS OneTech – mã nguồn đề tài

Đề tài: *Ứng dụng quy tắc nghiệp vụ và học máy phát hiện bất thường trong dữ liệu đơn hàng trên hệ thống DMS OneTech – nghiên cứu tại Công ty Inter-K* (Đỗ Gia Khiêm, K39, HUB).

Dữ liệu nền là dữ liệu xuất từ môi trường triển khai DMS OneTech, đã ẩn danh. Sai lệch dùng để đánh giá là sai lệch **mô phỏng có căn cứ** (*error injection*). Các lỗi tự nhiên có sẵn được đánh giá riêng.

## Dữ liệu (không có trong kho này)

Thư mục `data/` và `outputs/` **không được đưa lên kho công khai**: dữ liệu nền được xuất từ môi trường triển khai DMS OneTech của khách hàng. Dù đã ẩn danh, dữ liệu vẫn thuộc phạm vi bảo mật của dự án; bảng tra mã gốc (`data/private/`) tuyệt đối không chia sẻ. Bản dữ liệu đã ẩn danh dùng để tái lập kết quả được cung cấp riêng cho giảng viên hướng dẫn và hội đồng chấm khi có yêu cầu. Khi có dữ liệu, đặt vào `data/processed/` và `data/reference/` theo cấu trúc bên dưới rồi chạy từ bước 02.

## Cấu trúc thư mục

```
project/
├── config.yaml            mọi đường dẫn, tham số, ngưỡng và giả định kinh doanh
├── requirements.txt       thư viện và phiên bản đã dùng
├── app.py                 dashboard Streamlit (streamlit run app.py)
├── src/
│   ├── utils.py           đọc cấu hình, đọc Excel DMS, chuẩn hóa địa chỉ
│   ├── inject.py          dữ liệu nền + chèn sai lệch E1–E10, bất thường hợp lệ H1/H2 (thư viện)
│   ├── tham_chieu.py      dữ liệu danh mục mà bộ phát hiện được dùng (không bảng giá, không nhãn)
│   ├── rules.py           M1 – 20 quy tắc nghiệp vụ (phat_hien_m1, chi_tiet_vi_pham_m1, BANG_QUY_TAC)
│   ├── detect_ml.py       M2 robust z, M3 Isolation Forest/LOF, M5 so khớp gần đúng (PHUONG_PHAP)
│   ├── combine.py         M4 mô hình kết hợp 2 tầng; chay_tat_ca() chạy M1–M5 + M4
│   ├── metrics.py         đánh giá cấp đơn: danh_gia, phat_hien_theo_ca, theo_k (Precision@k/Recall@k)
│   ├── 01_prepare.py      bước 1: làm sạch, ẩn danh, gán nhãn lỗi tự nhiên (cần dữ liệu thô, không nộp)
│   ├── 02_inject.py       bước 2: sinh và tự kiểm tra mọi lần chạy chèn lỗi
│   ├── 03_rules.py        bước 3: M1 trên dữ liệu nền và tập phát triển
│   ├── 04_detect.py       bước 4: phát triển M2, M3, M5 (tập phát triển; --cau-hinh: so sánh cấu hình)
│   ├── 04b_dev_m4.py      bước 4b: chọn cách gộp/ngưỡng M4 và cửa sổ M5 (tập phát triển)
│   ├── 05_evaluate.py     bước 5: đánh giá cuối, đường P@k, độ nhạy, thời gian, lỗi tự nhiên
│   ├── 06_figures.py      bước 6: bảng bang_4_*.csv/.md và hình bao_cao/figures/h4_*.png
│   ├── 07_bo_sung.py      bước 7: số liệu bổ sung theo phản biện (outputs/bo_sung/, BO_SUNG_PHAN_BIEN.md)
│   └── 08_don_huy.py      bước 8: cảnh báo đối soát R08–R10 trên đơn đã hủy (theo nhận xét GVHD)
├── data/
│   ├── processed/         dữ liệu nền đã ẩn danh (đầu đơn, chi tiết, bảng kê CX, lỗi tự nhiên…)
│   ├── reference/         bảng tham chiếu SKU, bảng ánh xạ trạng thái, hồ sơ dữ liệu nền
│   ├── experiments/       nhãn mọi lần chạy + 1 bộ dữ liệu mẫu (A, 3%, seed 1)
│   └── private/           bảng tra mã gốc ↔ mã ẩn danh – KHÔNG nộp
├── outputs/               kết quả (CSV, nhật ký phát triển, KET_QUA_CHUONG4.md)
└── tools/                 dựng báo cáo .docx, đề cương, hình Chương 1–3
```

## Thiết kế thực nghiệm (tóm tắt)

- **Kịch bản A**: tỷ lệ sai lệch 1%/3%/5% × 20 seed. **Kịch bản B**: 10 loại × 10 seed × 50 ca (nửa dễ, nửa khó). Mỗi lần chạy có thêm 22 bất thường hợp lệ H1/H2.
- **Tập phát triển** là kịch bản A seed 1–5, dùng để chọn mọi tham số. **Tập đánh giá cuối** gồm kịch bản A seed 6–20 và toàn bộ kịch bản B. Không chỉnh tham số sau khi xem tập đánh giá.
- Bộ phát hiện có giao diện chung `phat_hien_*(h, d, t, tham_chieu) -> DataFrame[ma_don, phuong_phap, diem, canh_bao, ly_do]`, một dòng cho mỗi đơn.
- **M4**:
  - *Tầng 1*: đơn vi phạm quy tắc M1, cảnh báo chắc chắn.
  - *Tầng 2*: max thứ hạng phần trăm của M2, M3-LOF và M5; cảnh báo khi ≥ 0,995.
  - `diem` ≥ 2 nghĩa là đơn thuộc tầng 1.
  - Xem `outputs/dev_m4_log.md`.

## Thứ tự chạy

Chạy từ thư mục `project/src`, luôn kèm `-W ignore`:

```bash
pip install -r ../requirements.txt
python -W ignore 01_prepare.py      # chỉ khi có dữ liệu thô mới (đường dẫn paths.raw_* trong config.yaml)
python -W ignore 02_inject.py
python -W ignore 03_rules.py
python -W ignore 04_detect.py       # thêm --cau-hinh để in bảng so sánh cấu hình M2/M3/M5
python -W ignore 04b_dev_m4.py
python -W ignore 05_evaluate.py     # --nhanh: bỏ đánh giá chính; --duong-k: chỉ tính đường P@k
python -W ignore 06_figures.py
python -W ignore 07_bo_sung.py      # số liệu bổ sung (khoảng 12 phút)
python -W ignore 08_don_huy.py      # phạm vi R08–R10 với đơn đã hủy (khoảng 30 giây)
```

Thời gian đo trên máy tính cá nhân (Windows 11, Python 3.12, chạy tuần tự):

| Bước | Thời gian |
|---|---|
| 01_prepare | không đo lại (cần dữ liệu thô; chạy một lần) |
| 02_inject (160 lần chạy + tự kiểm tra) | 89 giây |
| 03_rules | 10 giây |
| 04_detect | 13 giây |
| 04b_dev_m4 | 30 giây |
| 05_evaluate (145 lần chạy, đường P@k, độ nhạy, thời gian theo quy mô, lỗi tự nhiên) | 320 giây (5,3 phút) |
| 06_figures | 3 giây |
| **Tổng 02 → 06** | **≈ 465 giây (7,8 phút)** |

Một lần chạy đủ 6 phương pháp trên khoảng 2.200 đơn (5.400 dòng) mất khoảng 0,9 giây. Với 50.000 dòng chi tiết mất khoảng 3,4 giây (Bảng 4.7).

Kết quả kèm diễn giải cho Chương 4: `outputs/KET_QUA_CHUONG4.md`. Dashboard: `streamlit run app.py` (chạy từ thư mục `project`).
