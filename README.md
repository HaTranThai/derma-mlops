# DermaMLOps

Prototype MLOps hỗ trợ phân loại tổn thương da từ ảnh dermoscopy trên HAM10000. Hệ thống kết hợp mô hình suy luận với các thành phần quản lý dữ liệu, model registry, review, retraining, monitoring và giao diện quản trị. Đây là công cụ nghiên cứu/thử nghiệm, không thay thế chẩn đoán hoặc chỉ định điều trị của bác sĩ.

Các nhãn theo đúng thứ tự checkpoint: `akiec`, `bcc`, `bkl`, `df`, `mel`, `nv`, `vasc`.

## Kiến trúc hiện tại

```mermaid
flowchart LR
    U[Người dùng] --> WEB[Next.js]
    WEB --> API[FastAPI API]
    API --> MODEL[ModelService CPU<br/>DermaLiteNet và baseline]
    API --> OBJ[MinIO<br/>ảnh, model, artifacts]
    API --> K[Kafka]
    K --> C[Prediction consumer]
    K --> AC[Alert consumer]
    C --> DB[(PostgreSQL)]
    API --> DB
    API --> MET[Prometheus]
    MET --> G[Grafana]
    API --> REG[MLflow Tracking + Registry]
    API --> P[Prefect API]
    P --> W[Prefect worker]
    W --> REG
    API --> DVC[DVC ingest/review]
    DVC --> OBJ
```

Frontend gọi API qua các route proxy Next.js. API chạy inference trên CPU, tạo top-k, confidence, entropy, confidence margin và Grad-CAM. Ảnh gốc được lưu ở MinIO; sự kiện dự đoán được gửi qua Kafka để consumer ghi vào PostgreSQL. Nếu Kafka không sẵn sàng, API có đường ghi trực tiếp dự phòng. Prometheus lấy metrics từ API và Grafana đọc các metrics đó.

### Các dịch vụ trong Docker Compose

| Service | Vai trò |
|---|---|
| `frontend` | Giao diện Next.js, cổng `3100` |
| `api` | FastAPI, inference, admin và metrics, cổng `8200` |
| `postgres` | Lưu user, prediction, review, cấu hình và lịch sử retraining, cổng host `5434` |
| `minio` | Object storage cho ảnh, model, MLflow và DVC; cổng `9000`, console `9001` |
| `kafka` | Hàng đợi event dự đoán, cổng `9092` trong mạng Compose |
| `consumer` | Ghi prediction event vào PostgreSQL |
| `alert-consumer` | Nhận event cảnh báo drift |
| `mlflow` | Theo dõi run và model registry, cổng `5000` |
| `prefect-server` | API/UI điều phối flow, cổng `4200` |
| `prefect-worker` | Chạy flow retraining |
| `prometheus` | Thu thập metrics, cổng `9090` |
| `grafana` | Dashboard, cổng `3001` |

Các cổng được publish ra máy host để phát triển local. Đây không phải cấu hình triển khai production.

## Mô hình, checkpoint và dữ liệu

### DermaLiteNet

Backend có builder cho `dermalitenet`: MobileNetV3-Small, ECA, GeM và head 7 lớp. Backend cũng giữ các builder `mobilenet_v3_small`, `shufflenet_v2_x0_5` và `squeezenet1_1`. Checkpoint được kiểm tra kiến trúc, thứ tự lớp, state dict, kích thước ảnh, normalization và temperature trước khi nạp.

Notebook nghiên cứu nằm tại [notebooks/DermaLiteNet.ipynb](notebooks/DermaLiteNet.ipynb). Huấn luyện nghiên cứu chính được thực hiện ngoài stack, thường trên Kaggle/GPU; retraining trong hệ thống là luồng smoke có thể cấu hình và chạy trên CPU. Hai loại kết quả cần được báo cáo riêng.

### Nạp checkpoint để serving

Repository không kèm checkpoint Production. File `.pt` trong `models/` là artifact local và không được commit. Compose mount thư mục đó vào API tại `/app/models` ở chế độ chỉ đọc.

Có thể đăng ký checkpoint bằng một trong hai cách:

1. Đưa artifact vào bucket `models` của MinIO rồi dùng mục **Model Registry** trong Admin với `model_key`.
2. Gọi `POST /admin/register-checkpoint` với `model_path` trỏ tới đường dẫn trong container, ví dụ `/app/models/dermalitenet_candidate.pt`. API này cần JWT của tài khoản `admin`.

Checkpoint được đánh giá lại trên `data/val`, ghi run/artifact vào MLflow và đăng ký ở Staging. Việc đăng ký Staging chưa làm model thành Production. Khi chưa có checkpoint Production hợp lệ, `/health` trả `model_not_loaded` và `/predict` trả lỗi `503`.

**Lưu ý về promote:** luồng retraining tự động đánh giá candidate qua Promote Gate trước khi promote. Nút Promote trong Model Registry là thao tác thủ công và bỏ qua gate; chỉ dùng sau khi đã xem xét metrics.

`POST /admin/seed-models` tạo các bản ghi demo cho registry; chúng không thay thế checkpoint model hợp lệ và không làm API sẵn sàng suy luận.

### HAM10000 và DVC

Ảnh HAM10000 không nằm trong Git. Thư mục dữ liệu tại root dự án có dạng:

```text
data/
├── subset/<class>/*   # train
├── val/<class>/*      # validation
├── test/<class>/*     # test holdout
└── ham10000_raw/      # bản tải gốc, nếu đã tải
```

DVC quản lý các snapshot `data/subset`, `data/val`, `data/test` bằng các file `.dvc`; repository hiện không định nghĩa pipeline `dvc.yaml`. DVC remote dùng bucket MinIO `dvc-store`. Remote host trỏ tới `localhost:9000`; remote dùng bên trong Compose trỏ tới `minio:9000`. `dvc pull` chỉ lấy được dữ liệu nếu các object tương ứng đã được đẩy lên remote. Remote `minio_internal` mà ingest gọi hiện mới khai báo bucket, chưa có endpoint và credential riêng; `dvc status` chỉ kiểm tra snapshot local, không xác nhận remote push được. Cần cấu hình endpoint/credential cho remote này trước khi kỳ vọng ingest đẩy snapshot lên MinIO. Khi ingest review, API thêm ảnh hợp lệ vào train, chặn trùng byte với val/test, cập nhật DVC và thử `dvc push`; kết quả push được trả về trong trạng thái ingest.

## Chạy local

Yêu cầu Docker Desktop với backend WSL 2 và Docker Compose. Lần chạy đầu cần Internet để tải base image, package và các image dịch vụ. Để đánh giá hoặc retrain, cần có `data/val`; các luồng training/ingest cũng cần các thư mục dữ liệu tương ứng.

Từ PowerShell ở thư mục repository:

```powershell
# Chỉ tạo lần đầu; nếu code/.env đã tồn tại thì giữ file hiện tại.
if (-not (Test-Path code/.env)) { Copy-Item code/.env.example code/.env }

Set-Location code
docker compose up --build -d
docker compose ps
```

`code/.env` cấu hình mật khẩu PostgreSQL, MinIO và Grafana; không commit file này. `ADMIN_TOKEN` được truyền vào API nhưng kiểm tra quyền admin hiện dựa trên JWT role. Hãy thay các giá trị mẫu trước khi dùng. Compose chưa truyền `JWT_SECRET` vào API, nên backend vẫn dùng secret phát triển mặc định; chỉ chạy local, không public stack ra Internet.

Xem log và dừng stack:

```powershell
docker compose logs -f api
docker compose down
```

Lệnh `down` giữ dữ liệu trong named volumes. Không thêm `-v` trừ khi muốn xóa dữ liệu PostgreSQL, MinIO, Grafana và Prefect.

### Kiểm tra sau khi khởi động

| Thành phần | Địa chỉ |
|---|---|
| Web | [http://localhost:3100](http://localhost:3100) |
| Admin | [http://localhost:3100/admin](http://localhost:3100/admin) |
| API health | [http://localhost:8200/health](http://localhost:8200/health) |
| Swagger | [http://localhost:8200/docs](http://localhost:8200/docs) |
| MLflow | [http://localhost:5000](http://localhost:5000) |
| Prefect | [http://localhost:4200](http://localhost:4200) |
| Grafana | [http://localhost:3001](http://localhost:3001) |
| Prometheus | [http://localhost:9090](http://localhost:9090) |
| MinIO Console | [http://localhost:9001](http://localhost:9001) |

Tài khoản demo được seed khi API khởi động lần đầu với database mới: `admin / admin123` và `doctor / doctor123`. Hãy đổi mật khẩu sau khi đăng nhập. MinIO và PostgreSQL dùng thông tin trong `code/.env`; nếu không có file này, Compose sẽ dùng giá trị demo trong cấu hình. Grafana hiện bật anonymous Viewer.

Có thể xem trạng thái model bằng `/health`. `status: ok` xác nhận API đã nạp model; `model_not_loaded` nghĩa là cần đăng ký và promote checkpoint trước khi thử dự đoán.

## API tiêu biểu

Các API nghiệp vụ bảo vệ bằng bearer JWT. `/auth/login`, `/health` và `/metrics` là các route public; Prometheus cần truy cập `/metrics` để scrape.

| Method | Route | Mục đích |
|---|---|---|
| `POST` | `/auth/login` | Đăng nhập, nhận JWT |
| `GET` | `/auth/me` | Thông tin tài khoản hiện tại |
| `POST` | `/predict` | Suy luận, confidence/top-k, Grad-CAM và lưu prediction |
| `GET` | `/predictions` | Lịch sử dự đoán |
| `GET` | `/reviews`, `/reviews/queue` | Danh sách review và hàng chờ |
| `POST` | `/reviews` | Gửi nhãn review |
| `GET` | `/monitoring/stats` | Thống kê và tín hiệu monitoring |
| `GET` | `/metrics` (public) | Metrics cho Prometheus |
| `POST` | `/admin/register-checkpoint` | Kiểm tra và đăng ký checkpoint vào Staging |
| `/admin/*` | Nhiều method | Registry, gate, promote, ingest, retrain, reload, cấu hình và quản lý user |

## Retraining, monitoring và giới hạn

- Cấu hình mặc định ở chế độ `artifact`, tắt auto-trigger. Có thể cấu hình chế độ `smoke` và các tín hiệu S1–S3; lịch S4 được điều phối bởi Prefect. Hãy xem trạng thái/cấu hình trong Admin trước khi bật tự động.
- Promote Gate được áp dụng trong luồng retraining tự động. Promote thủ công trong Registry bỏ qua gate.
- Monitoring hiện dùng heuristic chất lượng ảnh, confidence và PSI trên phân bố nhãn dự đoán; chưa phải drift detector đầy đủ trên embedding hoặc nhãn bệnh đã xác thực.
- Inference chạy CPU; Compose không yêu cầu GPU. Thông số benchmark chỉ có ý nghĩa cùng cấu hình và checkpoint đã đo.
- Stack dùng single-node PostgreSQL, MinIO và Kafka, có tài khoản demo và Grafana anonymous Viewer. Không dùng trực tiếp cho dữ liệu bệnh nhân hay môi trường Internet-facing.
- E2E serving cho checkpoint cụ thể chỉ được xác nhận sau khi kiểm tra logits, preprocessing, Grad-CAM, lịch sử và `model_version` trên stack đang chạy.

## Kiểm thử và CI

Backend tests:

```powershell
Set-Location code/backend
python -m pip install -r requirements-dev.txt
python -m pytest
```

Frontend build:

```powershell
Set-Location code/frontend
npm install
npm run build
```

GitHub Actions chạy backend pytest và build frontend. CI hiện không khởi chạy toàn bộ Docker Compose stack hoặc thực hiện E2E inference.

## Tài liệu liên quan

- [Notebook DermaLiteNet](notebooks/DermaLiteNet.ipynb)
- [Hướng dẫn tích hợp DermaLiteNet](docs/DERMALITENET-INTEGRATION.md)
- [Mô tả nội dung khóa luận](docs/tiendo/noi-dung-luan-van-mlops-phan-loai-ton-thuong-da.md)
- [Workflow CI](.github/workflows/ci.yml)
