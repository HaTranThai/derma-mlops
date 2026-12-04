# DermaMLOps

DermaMLOps là hệ thống thử nghiệm hỗ trợ phân loại tổn thương da từ ảnh dermoscopy. Dự án kết hợp DermaLiteNet với giao diện dự đoán, duyệt nhãn, tiếp nhận hồ sơ mô phỏng và quản lý vòng đời mô hình. Hệ thống phục vụ khóa luận và sử dụng ảnh công khai cùng dữ liệu bệnh nhân giả lập.

## Kiến trúc hệ thống

<a href="docs/images/hinh-4-01-kien-truc-he-thong.png"><img src="docs/images/hinh-4-01-kien-truc-he-thong.png" alt="Kiến trúc tổng thể của DermaMLOps" width="620"></a>

### Từ tải ảnh đến kết quả

1. Next.js chuyển ảnh và thông tin xác thực đến FastAPI. API chuẩn hóa ảnh theo checkpoint, chạy suy luận trên CPU và tạo bản đồ Grad-CAM.
2. Với dự đoán nhanh, API lưu ảnh vào MinIO và ghi bản ghi PostgreSQL trước khi trả kết quả. Phản hồi gồm mã dự đoán, nhãn, confidence, top-k, Grad-CAM và phiên bản mô hình.
3. Sau phản hồi, API phát sự kiện lên Kafka. Consumer ghi theo `prediction_id` để tránh tạo bản ghi trùng. Alert consumer theo dõi tỷ lệ ảnh bất thường và confidence thấp trong cửa sổ sự kiện.
4. Prometheus lấy metrics từ FastAPI. Grafana hiển thị dashboard. Admin xem thêm kết quả duyệt nhãn và phân bố dự đoán từ PostgreSQL.

### Vai trò người dùng

| Vai trò | Nghiệp vụ chính |
| --- | --- |
| Bác sĩ | Dự đoán nhanh, xác nhận hoặc sửa nhãn ngay tại kết quả hoặc ở **Duyệt ảnh**. Hàng chờ gồm ảnh ở mọi mức confidence. Bác sĩ cũng xem, yêu cầu bổ sung hoặc hoàn tất hồ sơ mô phỏng. |
| Điều dưỡng | Tạo hồ sơ mô phỏng, nhập mã bệnh nhân và thông tin tiếp nhận, đính kèm ảnh rồi gửi bác sĩ. Có thể dùng Dự đoán nhanh và xem lịch sử ảnh của mình. |
| Quản trị viên | Quản lý tài khoản, theo dõi hệ thống, đăng ký checkpoint, ingest ảnh đã duyệt, cấu hình retrain và phát hành mô hình. |

Hồ sơ mô phỏng có luồng riêng. Bác sĩ có thể chạy AI trên ảnh soi da của hồ sơ đang xử lý. Các dự đoán này được tách khỏi hàng chờ duyệt và tập dữ liệu retrain.

<details>
<summary>Sơ đồ dự đoán, phân quyền và dữ liệu nghiệp vụ</summary>

![Thứ tự xử lý một yêu cầu dự đoán và phát sự kiện Kafka](docs/images/hinh-4-02-luong-du-doan.png)

![Luồng dự đoán, duyệt nhãn và tiếp nhận hồ sơ theo vai trò](docs/images/hinh-4-03-nghiep-vu-va-phan-quyen.png)

![Quan hệ giữa hồ sơ, ảnh, dự đoán, review và dữ liệu quản trị](docs/images/hinh-4-04-du-lieu-nghiep-vu.png)

</details>

## Chạy dự án

### 1. Chuẩn bị

- Cài Git, Docker Desktop với WSL 2 và Docker Compose. Các lệnh dưới đây dùng PowerShell trên Windows.
- Cài Python 3.11 và DVC có hỗ trợ S3 nếu cần khôi phục hoặc quản lý dữ liệu từ máy host.
- Chuẩn bị quyền đọc snapshot HAM10000 trong MinIO để chạy đánh giá hoặc retrain. Chuẩn bị checkpoint `.pt` đáng tin cậy để chạy dự đoán trên stack mới.

Nếu dự án đã được clone, mở PowerShell tại thư mục chứa `README.md` và bỏ qua hai lệnh clone.

```powershell
git clone https://github.com/HaTranThai/derma-mlops.git
Set-Location derma-mlops
```

### 2. Cấu hình và khởi động

Mở Docker Desktop. Từ thư mục gốc, tạo `code/.env` nếu chưa có.

```powershell
if (-not (Test-Path code/.env)) {
    Copy-Item code/.env.example code/.env
}
```

Thiết lập `POSTGRES_PASSWORD`, `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD` và thông tin quản trị Grafana trong `code/.env`. Thêm `JWT_SECRET` với giá trị ngẫu nhiên đủ dài để phiên đăng nhập dùng cùng secret sau khi API khởi động lại. Giữ `code/.env` ngoài Git. Admin API xác thực bằng JWT của tài khoản có vai trò `admin`.

```powershell
Set-Location code
docker compose config --quiet
docker compose up -d --build
docker compose ps
Invoke-RestMethod http://localhost:8200/health
```

Lần đầu cần Internet để tải image và cài dependencies. API khởi tạo schema, tài khoản demo và các bucket MinIO khi kết nối thành công. Sau khi đã build image, các lần chạy sau có thể dùng `docker compose up -d`.

### 3. Mở dịch vụ

| Thành phần | Địa chỉ hoặc tên service | Chức năng |
| --- | --- | --- |
| Next.js | [Web](http://localhost:3100) · [Quản trị](http://localhost:3100/admin) | Dự đoán, hồ sơ, duyệt ảnh và quản trị |
| FastAPI | [Swagger](http://localhost:8200/docs) · [Health](http://localhost:8200/health) | API nghiệp vụ, suy luận và metrics |
| PostgreSQL | `localhost:5434` | Lưu nghiệp vụ và metadata MLflow |
| MinIO | API `localhost:9000` · [Console](http://localhost:9001) | Kho ảnh, checkpoint, artifact MLflow và snapshot DVC |
| Kafka | `kafka:9092` trong Compose | Topic `prediction-events` |
| Kafka consumers | `consumer`, `alert-consumer` | Xử lý sự kiện và ghi log cảnh báo |
| MLflow | [Tracking và Registry](http://localhost:5000) | Lưu run, metric, artifact và phiên bản mô hình |
| Prefect | [Flow Runs](http://localhost:4200) · `prefect-worker` | Điều phối và chạy flow `retraining/default` |
| Prometheus | [Targets](http://localhost:9090/targets) | Kiểm tra target `skin-api` ở trạng thái `UP` |
| Grafana | [Dashboard](http://localhost:3001) | Hiển thị metrics vận hành |

Database mới có hai tài khoản demo `admin / admin123` và `doctor / doctor123`. Tạo tài khoản `nurse` từ mục **Người dùng** trong Admin. Cấu hình Compose phục vụ môi trường local, với tài khoản demo và quyền Grafana Viewer ẩn danh.

`/health` trả `ok` khi process API đã nạp model. Nếu trả `model_not_loaded`, chuẩn bị dữ liệu validation và thực hiện bước đăng ký, phát hành checkpoint bên dưới.

<details>
<summary>Sơ đồ khởi động và ảnh giao diện các dịch vụ</summary>

![Trình tự khởi động và kiểm tra Docker Compose](docs/images/hinh-4-10-khoi-dong-compose.png)

![Swagger UI của FastAPI](docs/images/hinh-4-14-swagger.png)

![Phiên bản Production và run nguồn trong MLflow](docs/images/hinh-4-15-mlflow.png)

![Checkpoint Production trong MinIO Console](docs/images/hinh-4-16-minio.png)

![Deployment retraining/default trong Prefect](docs/images/hinh-4-17-prefect.png)

![Prometheus scrape target skin-api](docs/images/hinh-4-18-prometheus.png)

![Dashboard Grafana sau một lần dự đoán thử](docs/images/hinh-4-19-grafana.png)

</details>

### 4. Khôi phục dữ liệu HAM10000

Thư mục `data/subset` dùng để train, `data/val` dùng để đánh giá candidate và `data/test` giữ ảnh kiểm thử. Mỗi tập có bảy thư mục nhãn `akiec`, `bcc`, `bkl`, `df`, `mel`, `nv` và `vasc`. Git lưu các con trỏ `.dvc`, còn cache DVC và MinIO lưu nội dung ảnh.

Từ thư mục gốc repo, cài DVC S3 trong môi trường Python rồi cấu hình remote. Nếu vừa chạy Compose theo bước 2, dùng `Set-Location ..` để quay về gốc.

```powershell
python -m pip install "dvc[s3]>=3,<4"
dvc remote modify --local minio_internal endpointurl http://minio:9000

$env:AWS_ACCESS_KEY_ID = Read-Host "MINIO_ROOT_USER"
$minioSecret = Read-Host "MINIO_ROOT_PASSWORD" -AsSecureString
$env:AWS_SECRET_ACCESS_KEY = ([pscredential]::new('minio', $minioSecret)).GetNetworkCredential().Password
dvc pull -r minio data/subset.dvc data/val.dvc data/test.dvc
dvc status data/subset.dvc data/val.dvc data/test.dvc
```

- `minio` dùng từ máy host qua `http://localhost:9000`. Nếu snapshot nằm ở máy khác, cấu hình endpoint của remote này bằng `dvc remote modify --local minio endpointurl "URL_MINIO"` và dùng thông tin truy cập của máy đó.
- `minio_internal` dùng trong container qua `http://minio:9000`. Compose cấp thông tin truy cập từ `code/.env`. Cấu hình `--local` lưu trong `.dvc/config.local`.
- `dvc pull` cần các object khớp con trỏ. Với MinIO mới, khôi phục bucket `dvc-store` từ bản sao hoặc từ workspace có snapshot. Nếu bắt đầu từ HAM10000 gốc, cần chuẩn bị các thư mục lớp và chia tập theo `lesion_id` trước khi tạo snapshot mới. [Dữ liệu HAM10000 trên Kaggle](https://www.kaggle.com/datasets/kmader/skin-cancer-mnist-ham10000)

Để đẩy snapshot đã chuẩn bị từ workspace host vào MinIO local, chạy tại gốc repo với thông tin truy cập của MinIO local.

```powershell
dvc add data/subset data/val data/test
dvc push -r minio data/subset.dvc data/val.dvc data/test.dvc
```

Lưu các con trỏ `.dvc` cùng thay đổi Git tương ứng nếu cần tái lập trên máy khác.

### 5. Đăng ký checkpoint và bật suy luận

1. Đặt `dermalitenet_candidate.pt` vào `models/` để API đọc ở `/app/models/dermalitenet_candidate.pt`, hoặc tải vào bucket `models` với key `staging/dermalitenet_candidate.pt`.
2. Đăng nhập admin, mở **Model Registry → Đăng ký checkpoint**. Nhập đường dẫn container hoặc key MinIO cùng tag phiên bản. Có thể gửi cùng dữ liệu qua `POST /admin/register-checkpoint` với đúng một trong hai trường `model_path` hoặc `model_key`.
3. Kiểm tra run và phiên bản **Staging** trong MLflow. Nút **Promote** cho phép admin phát hành trực tiếp phiên bản đã chọn. API xác minh khả năng nạp checkpoint trước khi đổi Production và ghi lần phát hành vào lịch sử với chế độ `direct`.
4. Xác nhận `/health` trả `ok` cùng `model_version` mong muốn, rồi gửi ảnh thử trên web. API theo dõi `production/meta.json` định kỳ, mặc định mỗi 30 giây. Admin có thể chọn **Nạp lại Production** để yêu cầu đọc lại checkpoint đã công bố.

<details>
<summary>Sơ đồ đăng ký, gate và cách API nạp checkpoint</summary>

![Đăng ký checkpoint vào MLflow Staging và đánh giá trước phát hành](docs/images/hinh-4-08-dang-ky-checkpoint.png)

![Các bucket MinIO và cách API nạp checkpoint Production](docs/images/hinh-4-09-minio-va-production.png)

</details>

## Kiểm thử đầu cuối

1. **Dự đoán.** Đăng nhập bác sĩ, tải một ảnh dermoscopy công khai lên **Dự đoán nhanh**. Kiểm tra top-k, Grad-CAM, `prediction_id` và `model_version`. Tìm lại cùng mã trong **Lịch sử**.
2. **Duyệt nhãn.** Xác nhận ngay trên kết quả, hoặc mở **Duyệt ảnh** để tìm theo `prediction_id` rồi chọn nhãn đúng. Kiểm tra bản ghi chuyển sang trạng thái đã duyệt.
3. **Hồ sơ mô phỏng.** Đăng nhập điều dưỡng, tạo hồ sơ bằng mã bệnh nhân giả, thêm ảnh và gửi. Đăng nhập bác sĩ để mở hồ sơ, yêu cầu bổ sung hoặc hoàn tất. Kiểm tra trạng thái và nhật ký thao tác ở cả hai vai trò.
4. **Ingest.** Dùng ảnh có nhãn đã biết từ bộ ngoài các tập HAM10000 đang dùng. Sau khi bác sĩ duyệt, vào Admin và chọn **Đưa review vào tập train**. Kiểm tra `ingested`, `dvc` và `data_version`. Đối chiếu ảnh trong `data/subset/<nhãn>/`, hash trong `data/subset.dvc` và snapshot trên MinIO.
5. **Retrain.** Chọn `smoke`, lưu cấu hình rồi bấm **Chạy retrain**. Đối chiếu lịch sử Prefect, MLflow và Admin. Ghi lại `data_version` của run, số ảnh train, macro-F1, recall melanoma, accuracy và quyết định gate.
6. **So sánh hai snapshot.** Chạy mốc ban đầu trước khi duyệt lô ảnh mới, sau đó chạy lại sau ingest. Giữ cùng seed, kiến trúc, hyperparameter và tập validation. Tắt warm-start và đối chiếu log khởi tạo để hai run dùng cùng loại trọng số ban đầu. So sánh metric của hai candidate. Nếu gate cho phép phát hành, kiểm tra phiên bản API rồi gửi lại ảnh kiểm thử đã giữ riêng.

![Kết quả dự đoán nhanh có top-k và Grad-CAM](docs/images/hinh-4-11-du-doan-grad-cam.png)

<details>
<summary>Ảnh màn hình duyệt nhãn và danh sách hồ sơ</summary>

![Tìm ảnh đang chờ duyệt bằng mã dự đoán](docs/images/hinh-4-12-duyet-anh.png)

![Danh sách hồ sơ trên tài khoản bác sĩ tại thời điểm chụp](docs/images/hinh-4-13-danh-sach-ho-so.png)

</details>

## DVC, retrain và phát hành

![Phân hoạch train, validation, test và vòng cập nhật DVC](docs/images/hinh-4-05-dvc-va-ingest.png)

Ingest xét ảnh dự đoán nhanh đã được bác sĩ xác nhận và chưa được xử lý. Ảnh cần có nhãn hợp lệ, giải mã được và khác byte với các ảnh trong validation và test. Độ tin cậy của mô hình dùng để giám sát. Ảnh hợp lệ được ghi vào `subset`, sau đó chạy `dvc add` và `dvc push`. Review nhận `data_version` khi push thành công. Worker đọc ảnh từ thư mục dữ liệu cục bộ gắn qua Compose.

| Chế độ retrain | Hành vi |
| --- | --- |
| `artifact` | Dùng checkpoint Staging sẵn có để đánh giá và áp dụng gate. Đây là chế độ mặc định. |
| `smoke` | Chạy preflight ingest, xác nhận snapshot, huấn luyện trên CPU và đăng ký candidate vào MLflow. |

Trong chế độ `smoke`, mặc định chọn DermaLiteNet, 3 epoch, batch size 16, learning rate `0.001`, seed 42, freeze backbone và tắt warm-start. Để trống **Ảnh/lớp** dùng toàn bộ ảnh hợp lệ trong `subset`. Khi đặt giới hạn, trainer vẫn thêm các ảnh đã ingest có tên `pred_…` ngoài mẫu đã chọn. Bật warm-start khi muốn khởi tạo từ checkpoint Production tương thích.

Smoke hỗ trợ DermaLiteNet, MobileNetV3-Small, ShuffleNetV2 ×0,5 và SqueezeNet 1.1. Có thể chạy một kiến trúc, các kiến trúc đã chọn hoặc cả bốn. Khi huấn luyện nhiều kiến trúc, hệ thống chọn candidate theo macro-F1 trước khi áp gate.

Auto-trigger S1–S3 mặc định tắt. Khi bật, hệ thống xét số ảnh đã duyệt đang chờ ingest, tỷ lệ ảnh bất thường hoặc confidence thấp, và accuracy trên các ảnh đã duyệt. Lịch S4 nằm trong deployment Prefect với cron mặc định `0 2 1 * *`. Sau khi đổi lịch, khởi động lại `prefect-worker` để deployment đọc cấu hình mới.

Mỗi tín hiệu S1–S3 được ghi nhận một lần trong đợt đạt ngưỡng. Hệ thống cần quan sát tín hiệu trở về **Chưa đạt ngưỡng** trước khi cho kích hoạt lại. Với `smoke`, hệ thống lưu snapshot trước khi bắt đầu một lần train tự động và bỏ qua nếu vẫn là snapshot đã thử. Admin có thể dùng **Chạy retrain** để chủ động chạy lại.

![Luồng Prefect, kiểm tra candidate và phát hành qua gate](docs/images/hinh-4-06-retrain-va-promote.png)

Prefect chấm lại candidate và Production trên cùng tập validation. Gate mặc định yêu cầu macro-F1 tăng ít nhất 0,5 điểm phần trăm, recall melanoma không giảm và đạt tối thiểu 40%, accuracy giảm tối đa 2 điểm phần trăm. Nút **Promote** trong Model Registry phát hành trực tiếp theo lựa chọn của admin và ghi người thực hiện.

Khi một bản mới được phát hành, bản Production trước đó trở về **Staging** để admin có thể chọn lại.

## Mô hình và kết quả nghiên cứu

DermaLiteNet dùng MobileNetV3-Small làm bộ trích xuất đặc trưng, ECA để điều chỉnh theo kênh, GeM pooling và đầu phân loại tuyến tính bảy lớp. Kiến trúc có **931.053 tham số** và khoảng **0,0549 GMAC** theo quy ước đếm Conv/Linear của báo cáo.

![Kiến trúc DermaLiteNet với MobileNetV3-Small, ECA và GeM](docs/images/hinh-3-01-dermalitenet.png)

Thực nghiệm HAM10000 chia theo tổn thương, gồm **7.018 ảnh train**, **1.507 ảnh validation** và **1.490 ảnh test**. Trung bình qua ba seed, DermaLiteNet đạt **79,08% accuracy**, **59,00% macro-F1** và **56,18% recall melanoma** trên test. Đây là số liệu của thực nghiệm notebook.

<details>
<summary>Biểu đồ phân bố dữ liệu, kết quả đối chứng và ablation</summary>

![Phân bố bảy lớp trong tập train HAM10000](docs/images/hinh-3-02-phan-bo-tap-train.png)

![Macro-F1 validation và test của sáu mô hình](docs/images/hinh-3-03-macro-f1.png)

![Macro-F1 test theo số tham số](docs/images/hinh-3-04-macro-f1-va-tham-so.png)

![Ảnh hưởng của các cấu hình ablation đến recall melanoma](docs/images/hinh-3-05-ablation-melanoma.png)

</details>

Các sơ đồ, biểu đồ và ảnh giao diện trong README trích từ Chương 3 và Chương 4 của khóa luận.

## API, kiểm thử mã nguồn và vận hành

| Route | Chức năng |
| --- | --- |
| `POST /auth/login`, `GET /auth/me` | Nhận JWT và đọc thông tin tài khoản |
| `POST /predict`, `GET /predictions` | Gửi multipart `file` và đọc lịch sử dự đoán |
| `GET /reviews/queue`, `POST /reviews` | Đọc hàng chờ và gửi nhãn đã xác nhận bằng tài khoản bác sĩ |
| `GET /cases`, `POST /cases` | Danh sách hồ sơ và tạo hồ sơ mô phỏng |
| `GET /health`, `GET /metrics` | Model đã nạp và metrics để Prometheus thu thập |
| `GET /monitoring/stats` | Thống kê giám sát dành cho admin |
| `POST /admin/register-checkpoint`, `POST /admin/promote/{version}` | Đăng ký và phát hành checkpoint |
| `POST /admin/ingest-reviews`, `POST /admin/retrain` | Ingest review và gửi yêu cầu retrain đến Prefect |

Swagger liệt kê toàn bộ route và schema. Với route yêu cầu đăng nhập, dùng `Authorization: Bearer <JWT>`. [Swagger UI](http://localhost:8200/docs)

<details>
<summary>Hợp đồng của API dự đoán</summary>

![Đầu vào, đầu ra và mã trạng thái chính của POST /predict](docs/images/hinh-4-07-hop-dong-api.png)

</details>

Từ thư mục gốc repo, chạy backend tests bằng Python 3.11 và build giao diện bằng Node.js 20.

```powershell
Push-Location code/backend
python -m pip install -r requirements-dev.txt
python -m pytest
Pop-Location

Push-Location code/frontend
npm install
npm run build
Pop-Location
```

GitHub Actions chạy hai bước tương ứng. Để chạy thêm nhóm test kiến trúc, cài Torch 2.2.2 và TorchVision 0.17.2 theo cấu hình CPU của backend. [Workflow CI](.github/workflows/ci.yml) · [Backend Dockerfile](code/backend/Dockerfile)

Từ `code/`, kiểm tra log hoặc dừng tạm thời.

```powershell
docker compose logs --tail 100 api prefect-worker mlflow
docker stats --no-stream
docker compose stop
```

Khi máy dùng lại Docker, chạy `docker compose up -d` từ `code/`. `docker compose down -v` xóa các volume Compose nên chỉ dùng khi chủ đích đặt lại dữ liệu.

## Cấu trúc thư mục

| Thư mục | Nội dung |
| --- | --- |
| `code/backend` | FastAPI, mô hình, nghiệp vụ, retrain và backend tests |
| `code/frontend` | Next.js và các route proxy |
| `code/monitoring` | Cấu hình Prometheus, provisioning và dashboard Grafana |
| `code/prefect` · `code/mlflow` · `code/postgres` | Cấu hình điều phối, registry và cơ sở dữ liệu |
| `data` · `.dvc` | Các con trỏ dataset và cấu hình remote |
| `models` | Checkpoint local để đăng ký |
| `notebooks` | [Notebook thực nghiệm DermaLiteNet](notebooks/DermaLiteNet.ipynb) |
| `docs/images` | Hình kiến trúc, biểu đồ và ảnh chụp từ khóa luận |
