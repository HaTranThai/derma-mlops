# BÁO CÁO KẾT QUẢ UNIT TEST

## Hệ thống MLOps phân loại tổn thương da DermaMLOps

**Ngày kiểm thử:** 06/09/2026  
**Phạm vi:** Backend FastAPI và các dịch vụ nghiệp vụ có thể kiểm thử độc lập  
**Công cụ:** Python 3.12.3, pytest 8.2.0, pytest-cov 5.0.0  
**Trạng thái cuối cùng:** Đạt

---

## 1. Mục đích của kiểm thử

DermaMLOps xử lý ảnh tổn thương da và tự động hóa nhiều bước quan trọng như dự đoán, thu thập nhãn chuyên gia, cập nhật dữ liệu, huấn luyện lại và đưa model mới vào Production. Sai sót ở các bước này có thể gây ra các hậu quả lớn hơn một lỗi giao diện thông thường, ví dụ:

- Người dùng không hợp lệ truy cập được chức năng quản trị.
- Ảnh thuộc tập validation hoặc test bị đưa vào tập train, làm sai lệch kết quả đánh giá model.
- Candidate không đạt tiêu chuẩn vẫn được promote thành Production.
- Hệ thống mất khả năng retrain khi Prefect tạm thời không hoạt động.
- Token hết hạn hoặc mật khẩu không hợp lệ vẫn được chấp nhận.
- Một thay đổi source code làm hỏng hành vi cũ nhưng không được phát hiện trước khi triển khai.

Vì vậy, unit test được sử dụng để xác minh từng đơn vị logic nhỏ trong trạng thái cô lập. Mục tiêu của lần kiểm thử này là:

1. Xác nhận các quy tắc nghiệp vụ cốt lõi hoạt động đúng.
2. Kiểm tra các nhánh lỗi và cơ chế dự phòng, không chỉ trường hợp thành công.
3. Ngăn regression khi sửa hoặc mở rộng source code.
4. Cho phép kiểm tra nhanh mà không cần khởi động toàn bộ 12 container.
5. Tạo số liệu coverage để nhận diện phần source code chưa được kiểm thử đầy đủ.

---

## 2. Phạm vi kiểm thử

### 2.1. Thành phần được kiểm thử

Lần chạy bao gồm toàn bộ test backend hiện có và 16 unit test mới. Các nhóm chức năng được kiểm tra gồm:

| Nhóm chức năng | Nội dung kiểm tra |
|---|---|
| Authentication | Hash và kiểm tra mật khẩu bcrypt; tạo, giải mã và từ chối JWT hết hạn |
| Authorization | Yêu cầu Bearer token; ánh xạ token lỗi thành HTTP 401; kiểm tra quyền admin và HTTP 403 |
| Drift ảnh | Phát hiện ảnh quá tối, quá sáng, bị mờ và ảnh bình thường |
| Population drift | Chuẩn hóa phân bố lớp, tính PSI và phân loại mức drift |
| Promote gate | So sánh macro-F1, melanoma recall, accuracy tolerance và ngưỡng an toàn tuyệt đối |
| Auto-trigger | Các tín hiệu S1, S2, S3 và retraining cooldown |
| Review API | Lấy hàng đợi review, chấp nhận nhãn hợp lệ và từ chối nhãn sai |
| Ingest dữ liệu | Ghi ảnh hợp lệ; loại ảnh trùng holdout; xử lý nhãn sai, ảnh hỏng và queue rỗng |
| Retraining | Retry lỗi tạm thời, ghi nhận trường hợp không có candidate, promote khi gate đạt và fallback khi Prefect lỗi |
| Kafka | Gửi prediction event đúng topic và gọi flush producer |
| Health/monitoring API | Trạng thái model và các trường thống kê drift |
| Cấu hình | Kiểm tra các khóa bắt buộc của trigger, smoke training và promote rules |

### 2.2. Thành phần chưa thuộc phạm vi unit test

Unit test sử dụng mock nên không xác minh trực tiếp:

- Kết nối thật tới PostgreSQL, MinIO, Kafka, MLflow và Prefect.
- Khả năng phối hợp giữa 12 service trong Docker Compose.
- Độ chính xác thực tế của model trên HAM10000.
- Quá trình inference và Grad-CAM bằng PyTorch với checkpoint thật.
- Giao diện Next.js trên trình duyệt.
- Hiệu năng, tải đồng thời, bảo mật xâm nhập và khả năng phục hồi hạ tầng.

Các nội dung trên cần integration test, end-to-end test, model evaluation và performance test riêng.

---

## 3. Phương pháp kiểm thử

### 3.1. Kiểm thử hộp trắng

Test được xây dựng dựa trên cấu trúc và các nhánh xử lý trong source code. Mỗi test tập trung vào một hành vi cụ thể và kiểm tra cả kết quả trả về lẫn side effect quan trọng như:

- Candidate nào được promote.
- Retraining run nào được ghi nhận.
- Ảnh nào được ghi vào dataset.
- Review nào được đánh dấu đã ingest.
- Producer Kafka có gửi và flush event hay không.

### 3.2. Mẫu Arrange – Act – Assert

Các test được tổ chức theo ba bước:

1. **Arrange:** chuẩn bị dữ liệu và thay dependency thật bằng fake hoặc mock.
2. **Act:** gọi hàm hoặc API cần kiểm thử.
3. **Assert:** đối chiếu kết quả, trạng thái HTTP, file đầu ra hoặc lời gọi dependency.

Ví dụ với ingest dữ liệu:

- Arrange: tạo dataset tạm, tạo ảnh JPEG trong bộ nhớ và mock MinIO/repository.
- Act: gọi `ingest_reviews()`.
- Assert: ảnh được ghi đúng class, DVC version được trả về và review được đánh dấu đúng version.

### 3.3. Mock các dependency bên ngoài

`pytest.monkeypatch` và các fake object được sử dụng để thay thế:

- PostgreSQL repository.
- MinIO storage.
- Prefect API.
- Kafka producer.
- MLflow promote operation.
- Hàm sleep trong retry logic.

Phương pháp này giúp test có các đặc tính:

- Chạy nhanh và lặp lại được.
- Không phụ thuộc mạng hoặc trạng thái container.
- Có thể chủ động tạo lỗi như Prefect offline hoặc ảnh MinIO bị hỏng.
- Không làm thay đổi dữ liệu thật.

### 3.4. Temporary filesystem

Test ingest sử dụng fixture `tmp_path` của pytest. Mỗi test nhận một thư mục tạm biệt lập, vì vậy không ghi vào `data/subset` thật và không làm thay đổi DVC version của dự án.

### 3.5. Đo code coverage

`pytest-cov` đo tỷ lệ statement đã được thực thi trong quá trình test. Cấu hình dự án yêu cầu coverage tối thiểu 25%:

```ini
[pytest]
pythonpath = .
testpaths = tests
addopts = -q --cov=app --cov-report=term-missing --cov-fail-under=25
```

Coverage là chỉ báo về phạm vi thực thi, không tự chứng minh chất lượng test. Vì vậy, các assertion được thiết kế xoay quanh quy tắc nghiệp vụ thay vì chỉ gọi hàm để tăng phần trăm coverage.

---

## 4. Các unit test được bổ sung

### 4.1. Authentication service

File: `code/backend/tests/test_auth_service.py`

| Test | Kết quả mong đợi |
|---|---|
| Hash và kiểm tra đúng mật khẩu | Hash khác plaintext và mật khẩu đúng được chấp nhận |
| Sai mật khẩu | Bị từ chối |
| Hash bcrypt sai định dạng | Trả về `False`, không làm hệ thống crash |
| JWT hợp lệ | Giữ đúng username, role và thời gian hết hạn |
| JWT hết hạn | Phát sinh `ExpiredSignatureError` |

### 4.2. API authentication dependencies

File: `code/backend/tests/test_api_dependencies.py`

| Test | Kết quả mong đợi |
|---|---|
| Không có Bearer credentials | HTTP 401 |
| Token hợp lệ | Trả về username và role |
| Token không giải mã được | HTTP 401 |
| User có role admin | Được phép tiếp tục |
| User không phải admin | HTTP 403 |

### 4.3. Ingest service

File: `code/backend/tests/test_ingest_service.py`

| Test | Kết quả mong đợi |
|---|---|
| Ảnh review hợp lệ | Ghi đúng thư mục class và đánh dấu DVC version |
| Ảnh trùng holdout | Không ghi vào train; đánh dấu `leak_skipped` |
| Review label không tồn tại | Không ghi vào dataset; đánh dấu `invalid` |
| Dữ liệu không phải ảnh | Không ghi vào dataset; đánh dấu `invalid` |
| Không có review mới | Bỏ qua MinIO/DVC và giữ data version hiện tại |

### 4.4. Retraining service

File: `code/backend/tests/test_retrain_service.py`

| Test | Kết quả mong đợi |
|---|---|
| Lỗi tạm thời rồi thành công | Retry đủ số lần và trả kết quả cuối |
| Lỗi liên tục | Ném lại lỗi cuối cùng |
| Gate đạt | Promote đúng candidate và ghi retraining run |
| Không có candidate | Không promote; ghi trạng thái `no_candidate` |
| Prefect offline | Chạy retraining bằng fallback nội bộ |

---

## 5. Môi trường và cách thực thi

Một virtual environment cục bộ `.venv` được tạo tại thư mục gốc của dự án. Thư mục này đã nằm trong `.gitignore`.

Dependency được cài bằng:

```bash
python3 -m venv .venv
.venv/bin/pip install -r code/backend/requirements-dev.txt
```

Toàn bộ test suite được chạy bằng:

```bash
cd code/backend
../../.venv/bin/pytest
```

Không cần khởi động Docker Compose vì dependency bên ngoài đã được mock.

---

## 6. Kết quả kiểm thử

### 6.1. Kết quả tổng hợp

| Chỉ số | Kết quả |
|---|---:|
| Tổng số test | 52 |
| Test có sẵn | 36 |
| Test bổ sung | 16 |
| Passed | 52 |
| Failed | 0 |
| Error | 0 |
| Tỷ lệ test thành công | 100% |
| Code coverage | 41,89% |
| Coverage tối thiểu yêu cầu | 25% |
| Thời gian chạy | 4,00 giây |
| Kết luận | Đạt |

Kết quả cuối cùng của pytest:

```text
....................................................                     [100%]

Required test coverage of 25% reached. Total coverage: 41.89%
52 passed, 20 warnings in 4.00s
```

### 6.2. Coverage của một số module quan trọng

| Module | Coverage |
|---|---:|
| `app/api/deps.py` | 100% |
| `app/services/auth_service.py` | 100% |
| `app/services/drift_service.py` | 100% |
| `app/api/routers/monitoring.py` | 92% |
| `app/api/routers/health.py` | 89% |
| `app/api/routers/reviews.py` | 76% |
| `app/repositories/monitoring_repository.py` | 75% |
| `app/services/kafka_service.py` | 71% |
| `app/services/retrain_service.py` | 66% |
| `app/services/auto_trigger.py` | 47% |
| Toàn bộ `app` | 41,89% |

### 6.3. Cảnh báo

Test suite phát sinh 20 warning, chủ yếu gồm:

- Starlette cảnh báo API multipart và `BlockingPortal` sắp deprecated.
- MLflow 2.11.3 sử dụng `pkg_resources` đã deprecated.
- MLflow sử dụng validator theo kiểu Pydantic V1 trong khi môi trường đang dùng Pydantic V2.

Các warning này không làm test thất bại và chưa ảnh hưởng hành vi hiện tại. Tuy nhiên, chúng cho thấy cần kiểm tra tương thích trước khi nâng Python, Pydantic, Starlette hoặc MLflow.

---

## 7. Vấn đề được phát hiện trong quá trình kiểm thử

Lần chạy baseline ban đầu không thể collect toàn bộ test do lỗi:

```text
ModuleNotFoundError: No module named 'pkg_resources'
```

Nguyên nhân là `mlflow-skinny==2.11.3` vẫn import `pkg_resources`, trong khi môi trường Python 3.12 mới không tự bảo đảm package này tồn tại. Ngoài ra, import `ingest_service` cần MinIO SDK nhưng dependency test chưa khai báo MinIO.

File `code/backend/requirements-dev.txt` đã được bổ sung:

```text
setuptools<81
minio==7.2.7
```

Pin `setuptools<81` vừa cung cấp `pkg_resources`, vừa phù hợp với cảnh báo tương thích của MLflow 2.11.3. Sau khi bổ sung dependency, test suite có thể được cài đặt và chạy lặp lại từ môi trường sạch.

---

## 8. Đánh giá

### 8.1. Điểm đạt được

- Toàn bộ 52 test đều pass.
- Coverage 41,89% vượt ngưỡng 25% của dự án.
- Các quy tắc có rủi ro cao như JWT/RBAC, chống data leak, promote gate và retraining fallback đã có test.
- Test không kết nối hoặc thay đổi dữ liệu trong các service thật.
- Thời gian chạy ngắn, phù hợp để thực thi trong mỗi commit hoặc pull request.
- Dependency test đã được sửa để tương thích và tái lập được trên Python 3.12.

### 8.2. Hạn chế

- Coverage tổng thể chưa cao vì các module `api/main.py`, `routers/admin.py`, `routers/predict.py`, `model_service.py`, `trainer.py` và Grad-CAM chưa được unit test đầy đủ.
- Chưa kiểm tra model checkpoint thật hoặc tensor inference vì môi trường unit test không cài PyTorch.
- Mock xác minh logic của ứng dụng nhưng không phát hiện sai cấu hình kết nối giữa các container.
- Chưa có test tự động cho frontend Next.js.

---

## 9. Kiến nghị tiếp theo

1. Bổ sung integration test bằng Docker Compose cho PostgreSQL, MinIO, Kafka, MLflow và Prefect.
2. Thêm test cho endpoint `/predict` với model nhỏ hoặc model stub để kiểm tra upload, response schema, persistence fallback và các mã lỗi 400/413/422/503.
3. Thêm test cho toàn bộ admin API, đặc biệt là create/delete user, promote và reload model.
4. Kiểm tra việc promote có thực sự reload model đang phục vụ hay không.
5. Thêm frontend test bằng React Testing Library và Playwright.
6. Nâng coverage backend theo từng giai đoạn lên tối thiểu 60–70%, ưu tiên theo mức rủi ro thay vì chỉ theo số dòng.
7. Theo dõi và xử lý các warning tương thích của MLflow/Pydantic trước khi nâng dependency lớn.

---

## 10. Kết luận

Unit test hiện tại xác nhận các logic backend cốt lõi được kiểm tra đều hoạt động đúng trong môi trường cô lập. Kết quả **52/52 test pass**, không có failure hoặc error, và coverage đạt **41,89%**, vượt yêu cầu tối thiểu của dự án.

Kết quả này cho thấy hệ thống có nền tảng kiểm thử phù hợp cho phát triển và chống regression. Tuy nhiên, unit test không thay thế kiểm thử tích hợp với hạ tầng thật hoặc đánh giá chất lượng model. Trước khi triển khai trong môi trường thực tế, dự án vẫn cần integration test, end-to-end test và model validation bổ sung.
