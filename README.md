# DermaMLOps — Hệ thống MLOps phân loại tổn thương da

Hệ thống MLOps **đầu-cuối** cho bài toán phân loại tổn thương da từ ảnh dermoscopy (dataset **HAM10000**, 7 lớp). Đồ án tập trung vào **kiến trúc vòng đời ML** (serving → giám sát → thu thập nhãn → huấn luyện lại → duyệt → triển khai), trong đó **mô hình học sâu chỉ là một thành phần thay thế được**.

> 7 lớp: `akiec · bcc · bkl · df · mel · nv · vasc`. Đây là công cụ **hỗ trợ tham khảo**, không thay thế chẩn đoán của bác sĩ.

---

## 1. Tính năng chính

- **Serving + giải thích**: API `/predict` trả top-k + **Grad-CAM** + entropy/margin; model nạp **từ MinIO** và tự reload khi Production đổi.
- **Giám sát**: Prometheus + Grafana; phát hiện **drift** (chất lượng ảnh + PSI phân bố lớp) + tỉ lệ confidence thấp.
- **Human-in-the-loop**: hàng chờ **review** ảnh confidence thấp → bác sĩ gán nhãn.
- **Active-learning khép kín**: review → **ingest** (có **leak-guard** chống trùng val/test) → **DVC** version dữ liệu → **retrain**.
- **So sánh model nhẹ**: retrain một model, nhóm được chọn hoặc cả bốn model; log chất lượng, thời gian train, latency, throughput, tham số, checkpoint và CPU/RAM vào MLflow.
- **Huấn luyện lại có kiểm soát**: warm-start từ Production, train & so sánh nhiều kiến trúc, đánh giá trên tập `val` cố định.
- **Promote Gate**: re-eval Production trên `val` (so cùng nguồn) + **sàn an toàn** `melanoma_recall ≥ 0.40` + biên cải thiện — chỉ promote khi thực sự tốt hơn.
- **Tự động hoá**: 4 tín hiệu **S1–S4** (đủ review / drift / accuracy giảm / định kỳ) tự kích retrain; tự bỏ qua khi không có dữ liệu mới.
- **Trang Admin**: bảng điều khiển toàn bộ vòng đời (registry, train, gate, tín hiệu, lịch sử, cấu hình).
- **Đăng nhập + phân quyền**: JWT (bcrypt) + **RBAC** (`admin` / `doctor` / `nurse`); admin tự tạo & quản lý tài khoản.
- **Event-driven**: Kafka tách logging/giám sát khỏi luồng request (có fallback khi Kafka chết).

---

## 2. Công cụ & công nghệ

| Lớp | Công cụ |
|---|---|
| Serving API | **FastAPI** (Python) |
| Mô hình | **DermaLiteNet** (<1M tham số, MobileNetV3-Small + ECA + GeM) cùng các baseline nhẹ |
| Giao diện | **Next.js** + React + Tailwind |
| CSDL | **PostgreSQL** (app + backend MLflow) |
| Object storage | **MinIO** (model · ảnh · DVC remote · MLflow artifacts) |
| Model Registry + tracking | **MLflow** |
| Điều phối | **Prefect** (server + worker) |
| Event streaming | **Kafka** (KRaft) |
| Data versioning | **DVC** |
| Giám sát | **Prometheus** + **Grafana** |
| Đóng gói | **Docker Compose** (12 service) · **GitHub Actions** (CI) |

Notebook huấn luyện và xuất artifact: [notebooks/DermaLiteNet.ipynb](notebooks/DermaLiteNet.ipynb).

---

## 3. Vòng đời MLOps (cốt lõi)

```mermaid
flowchart TD
    P["predict — ảnh→MinIO · log Kafka→Postgres · drift"] --> MON["Giám sát (Prometheus/Grafana)"]
    P -->|"ảnh confidence thấp"| RV["Review — bác sĩ gán nhãn"]
    RV -->|"đủ ngưỡng S1 / hoặc bấm tay"| IG["Ingest — leak-guard → data/subset → DVC version mới (MinIO)"]
    IG --> RE["Retrain (Prefect worker) — warm-start + train đa kiến trúc → đánh giá trên val"]
    RE --> GT{"Promote Gate — re-eval Production trên val · sàn mel_recall · biên macro_f1"}
    GT -->|"đạt"| PM["Promote → model lên MinIO (bucket models) → Reload → Serve"]
    GT -->|"không đạt"| KEEP["giữ Production cũ"]
    PM --> P
```

---

## 4. Hướng dẫn chạy

**Yêu cầu**: Docker + Docker Compose.

```bash
cd code
docker compose up --build        # khởi động 12 service
```

**Nạp DermaLiteNet** (serving đọc model từ MinIO):

1. Chạy [notebooks/DermaLiteNet.ipynb](notebooks/DermaLiteNet.ipynb) trên Kaggle để tạo `dermalitenet_candidate.pt`.
2. Upload file vào bucket MinIO `models`, ví dụ key `staging/dermalitenet_candidate.pt`.
3. Trong trang Admin → Model Registry, nhập model key và version tag rồi chọn **Đăng ký checkpoint**. Hệ thống kiểm tra schema, chấm lại trên `data/val`, log MLflow và đưa model vào Staging.
4. Chỉ promote sau khi gate đạt. Promote thủ công sẽ đồng bộ MinIO và reload ngay; promote từ Prefect được API tự phát hiện trong tối đa 30 giây.

Các baseline dùng để so sánh đều là model nhẹ: `mobilenet_v3_small`, `shufflenet_v2_x0_5` và `squeezenet1_1`. Có thể dùng `POST /admin/seed-models` để seed model demo khi mới dựng.

**Truy cập**:

| Dịch vụ | URL | Ghi chú |
|---|---|---|
| Web (giao diện chính) | http://localhost:3100 | Đăng nhập rồi vào Dự đoán · Lịch sử · Cần review · Giám sát |
| Trang Admin | http://localhost:3100/admin | chỉ tài khoản role `admin` |
| API docs (Swagger) | http://localhost:8200/docs | |
| MLflow | http://localhost:5000 | registry + tracking |
| Prefect | http://localhost:4200 | orchestration |
| Grafana | http://localhost:3001 | dashboard |
| Prometheus | http://localhost:9090 | metrics |
| MinIO Console | http://localhost:9001 | `minioadmin` / `minioadmin` |
| PostgreSQL | `localhost:5434` | `skin` / `skin_pass` / `skinlesion` |

> Web gọi API qua proxy nội bộ (`/api/*` → `api:8000`); ảnh hiển thị qua proxy `/api/img/{id}` nên không cần mở cổng MinIO ra ngoài.

**Đăng nhập (JWT + RBAC)**: web yêu cầu đăng nhập; API bảo vệ bằng `Bearer` token. Hai tài khoản seed sẵn:

| Tài khoản | Mật khẩu | Role | Quyền |
|---|---|---|---|
| `admin` | `admin123` | `admin` | Toàn bộ, gồm trang Admin (control plane: promote, ingest, retrain) |
| `doctor` | `doctor123` | `doctor` | Dự đoán · Lịch sử · Cần review · Giám sát (không vào Admin) |

> Đổi mật khẩu/`JWT_SECRET` trước khi chạy thật. `/metrics` (Prometheus) và `/api/img/{id}` cố ý để public.

---

## 5. API chính

| Method | Endpoint | Mô tả | Bảo vệ |
|---|---|---|---|
| POST | `/auth/login` · GET `/auth/me` | Đăng nhập (trả JWT) · thông tin user | public · token |
| POST | `/predict` | Dự đoán calibrated + Grad-CAM + entropy/margin (lưu MinIO, log Kafka→Postgres) | token |
| GET | `/predictions` · `/predictions/{id}` | Lịch sử dự đoán | token |
| GET | `/predictions/{id}/image` | Ảnh gốc (cho thẻ `<img>`) | public |
| GET | `/reviews/queue` · POST `/reviews` | Hàng chờ review · gửi nhãn | token |
| GET | `/monitoring/stats` | Thống kê | token |
| GET | `/metrics` | Metrics Prometheus | public |
| POST | `/admin/register-checkpoint` | Đăng ký checkpoint notebook từ MinIO vào MLflow Staging | role `admin` |
| ALL | `/admin/*` | registry, retrain, gate, promote, ingest-reviews, reload-model, config, runs, **users** (CRUD tài khoản)… | role `admin` |

---

## 6. Cấu trúc thư mục

```
headloader/
├── code/
│   ├── backend/        # FastAPI: api + Kafka consumers + Prefect flows (dùng chung image)
│   │   └── app/        #   api/ · services/ · repositories/ · consumer/ · flows/ · db/ · core/
│   ├── frontend/       # Next.js (Dự đoán · Lịch sử · Review · Giám sát · Admin)
│   ├── mlflow/ · prefect/ · postgres/ · monitoring/   # Dockerfile/cấu hình từng service
│   ├── scripts/        # mô phỏng streaming + tạo ảnh drift
│   └── docker-compose.yml
├── docs/               # Tài liệu tích hợp DermaLiteNet · luận văn · slide
├── notebooks/          # DermaLiteNet.ipynb (train, calibration, export artifact trên Kaggle/GPU)
├── data/               # *.dvc (con trỏ DVC); ảnh gitignored
└── tests/performance/  # k6 load test
```

---

## 7. Test & CI

```bash
cd code/backend && pip install -r requirements-dev.txt && pytest
```
- **Unit + integration** (pytest): promote gate · drift/PSI · config · 4 tín hiệu trigger · Kafka producer · API qua TestClient.
- **CI** (`.github/workflows/ci.yml`): chạy pytest + build frontend mỗi push/PR.

---

## 8. Tài liệu liên quan

| Tài liệu | Nội dung |
|---|---|
| [notebooks/DermaLiteNet.ipynb](notebooks/DermaLiteNet.ipynb) | DermaLiteNet: train, calibration và export artifact |
| [docs/DERMALITENET-INTEGRATION.md](docs/DERMALITENET-INTEGRATION.md) | Contract artifact, đăng ký Staging, serving và promote |
| [docs/tiendo/noi-dung-luan-van-mlops-phan-loai-ton-thuong-da.md](docs/tiendo/noi-dung-luan-van-mlops-phan-loai-ton-thuong-da.md) | Nội dung luận văn và mô tả hệ thống |
| [docs/slide/TranThaiHa_Thesis.pdf](docs/slide/TranThaiHa_Thesis.pdf) | Slide trình bày hệ thống |

---

## 9. Giới hạn đã biết (trung thực)

- Suy luận DermaLiteNet chạy **CPU** trong stack; huấn luyện chính vẫn thực hiện trên **Kaggle/GPU**, còn smoke retraining trong hệ dùng để kiểm chứng vòng lặp MLOps.
- Bảo mật **demo-grade**: đã có JWT + RBAC + bcrypt, nhưng còn mật khẩu mặc định, chưa TLS/refresh-token/pentest.
- HA: Postgres/MinIO/Kafka còn **single-node**.
- "Drift" gồm heuristic chất lượng ảnh + PSI phân bố lớp (chưa drift trên embedding đầy đủ); tín hiệu S3 đo trên ảnh đã review nên thiên về ca khó.
- CD (deploy tự động) chưa làm — đánh dấu hướng phát triển.
