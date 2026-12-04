# Khởi chạy và kiểm thử tay DermaMLOps trên Windows

Áp dụng cho bản mã 6978861 ở `D:\works\KLTN\Code`. Các lệnh dưới đây dành cho **PowerShell trên máy Windows**, trừ khối ghi rõ chạy trong container. Thực hiện lần lượt. Các mục **Đạt khi** là kết quả mong đợi để đối chiếu khi bạn tự chạy.

## 1. Kiểm tra Docker, dữ liệu và checkpoint

Mở Docker Desktop, đợi Linux Engine sẵn sàng, rồi mở PowerShell.

```powershell
Set-Location 'D:\works\KLTN\Code\code'
docker version
docker compose version
if (!(Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose config --services
Get-Item ..\models\dermalitenet_candidate.pt | Select-Object Name,Length
Get-FileHash ..\models\dermalitenet_candidate.pt -Algorithm SHA256
foreach ($split in 'subset','val','test') {
    $files = Get-ChildItem "..\data\$split" -Recurse -File -Filter *.jpg
    "$split  $($files.Count) JPG"
}
```

**Đạt khi** `docker version` có cả Client và Server, cấu hình Compose hợp lệ, có 12 service và checkpoint có dữ liệu. Với snapshot ban đầu, train/val/test có 7.018/1.507/1.490 ảnh. Train có thể tăng sau ingest. Nếu thiếu Server hoặc thấy lỗi `dockerDesktopLinuxEngine`, xử lý Docker Desktop/WSL 2 trước. Lần build đầu cần Internet nếu máy chưa có đủ image và package.

## 2. Khởi động từng nhóm dịch vụ

Chạy **từng khối**, vẫn đứng trong thư mục chứa `docker-compose.yml`.

**Cơ sở dữ liệu, kho object, Kafka và Prefect server**

```powershell
docker compose up -d postgres minio kafka prefect-server
docker compose ps
docker compose exec postgres pg_isready -U skin -d skinlesion
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --list
```

PostgreSQL phải báo `accepting connections`. Lệnh Kafka phải kết nối được, danh sách topic có thể trống trên máy mới. Mở [MinIO Console](http://localhost:9001) và [Prefect](http://localhost:4200). MinIO dùng thông tin trong `code/.env`.

**Backend, registry, worker và hai consumer**

```powershell
docker compose up -d --build mlflow api consumer alert-consumer prefect-worker
docker compose ps -a
docker compose logs --tail 35 api consumer alert-consumer prefect-worker
Invoke-RestMethod http://localhost:8200/health
```

Đợi API hoàn tất khởi tạo. MinIO phải có bốn bucket `models`, `predictions`, `mlflow`, `dvc-store`. Mở [MLflow](http://localhost:5000). Trong Prefect, tìm deployment `retraining/default`. Nếu worker chưa đăng ký được sau khi Prefect sẵn sàng, xem log worker rồi chạy `docker compose restart prefect-worker`. Nếu API trả `model_not_loaded`, tiếp tục bước 4 để nạp model.

**Web và monitoring**

```powershell
docker compose up -d --build frontend prometheus grafana
docker compose ps -a
```

Mở [Web](http://localhost:3100), [Swagger của FastAPI](http://localhost:8200/docs), [Prometheus Targets](http://localhost:9090/targets) và [Grafana](http://localhost:3001). Target API trong Prometheus phải chuyển sang **UP**. Nếu một container liên tục restart, xem `docker compose logs --tail 80 TEN_SERVICE` trước khi sang phần phụ thuộc vào nó.

## 3. Kiểm tra đăng nhập và phân quyền

1. Trong Swagger mở `POST /auth/login` → **Try it out**. Với database demo mới, gửi `{"username":"admin","password":"admin123"}`. Nếu đã đổi mật khẩu, dùng mật khẩu hiện tại.
2. Copy giá trị `access_token`, bấm **Authorize**, dán riêng chuỗi token vào ô HTTP Bearer. Gọi `GET /auth/me` và `GET /admin/config`. Kiểm tra đúng username, role và cấu hình được trả về.
3. Muốn test quyền, đăng nhập bằng tài khoản demo `doctor / doctor123`, thay token trong Swagger rồi gọi `GET /admin/config`. Kỳ vọng **403**. Sau đó đổi lại token admin. Đăng nhập web riêng để test giao diện.

## 4. Nạp checkpoint ban đầu và kiểm tra model đang phục vụ

1. Gọi `GET /health` và `GET /admin/models`. Nếu đã có đúng model DermaLiteNet cần kiểm tra ở Production và health trả `ok`, ghi phiên bản rồi sang bước 5.
2. Trên môi trường demo mới, mở `POST /admin/register-checkpoint` trong Swagger và gửi:

```json
{
  "model_path": "/app/models/dermalitenet_candidate.pt",
  "version_tag": "ham10000-demo-01"
}
```

3. Đợi hoàn tất đánh giá trên validation. Lưu số `version` trong response. Mở MLflow, kiểm tra có run nhập model, artifact, metrics và version **Staging**. Nếu thiếu metrics validation hệ thống, kiểm tra mount `/app/data/val` và log API.
4. **Chỉ khi muốn đặt version này làm model phục vụ trên stack demo**, gọi `POST /admin/promote/{version}` bằng đúng số version vừa ghi. Thao tác này thay model Production và bỏ qua gate. Nếu stack đã có Production cần giữ, dừng tại Staging.
5. Gọi lại `/health`. **Đạt khi** status là `ok`, `model_version` khớp `serving_model` từ lần Promote, và manifest `models/production/meta.json` trong MinIO trỏ tới checkpoint bất biến theo `model_key`. Đối chiếu version với registry. Bản Production được thay thế chuyển về Staging.

## 5. Upload một ảnh và theo nó qua từng dịch vụ

Chọn một ảnh JPEG có nhãn đã biết. Để test ngay có thể lấy một ảnh từ `D:\works\KLTN\Code\data\test\mel`. Giữ nguyên file này làm mẫu kiểm tra chống đưa ảnh test vào train ở bước 7.

1. Trên Web, đăng nhập, mở trang dự đoán, chọn ảnh và gửi. Kiểm tra nhãn, confidence, top-k và ảnh Grad-CAM hiển thị. Để lấy đúng mã của **lần gửi trên web**, mở DevTools → Network → chọn request predict → Response. Cách khác là upload bằng `POST /predict` trong Swagger. Mỗi lần gửi tạo một ID mới.
2. Lưu `prediction_id`, `model_version`, `data_version`, `predicted_class`, `confidence`, `is_low_confidence` và `latency_ms`. FastAPI đọc RGB, resize/normalize, suy luận với temperature, tính entropy và confidence margin, rồi tính chất lượng ảnh và Grad-CAM. Kiểm tra nhãn đầu của top-k và model version so với health.
3. API lưu ảnh gốc vào MinIO và ghi lịch sử PostgreSQL trước khi trả kết quả. Tác vụ nền phát sự kiện Kafka sau phản hồi. Trong PowerShell, dùng ID thật dạng `pred_…` để tìm bằng chứng.

```powershell
$predictionId = Read-Host 'Dán prediction_id'
if ($predictionId -notmatch '^pred_[0-9a-f]{12}$') { throw 'Kiểm tra lại prediction_id' }
docker compose logs --since 15m consumer | Select-String -SimpleMatch $predictionId
docker compose exec -T postgres psql -U skin -d skinlesion -c "SELECT prediction_id, image_key, predicted_class, confidence, model_version, data_version FROM predictions WHERE prediction_id='$predictionId';"
```

4. **Đạt khi** consumer có dòng ghi đúng ID, PostgreSQL có đúng một bản ghi và dùng `image_key` trong bản ghi mở được đúng ảnh ở bucket `predictions`. Mở trang lịch sử hoặc `GET /predictions` để xác nhận người dùng tra lại được. Consumer chạy bất đồng bộ nên có thể cần tải lại. Nếu có bản ghi nhưng thiếu log consumer, xem log API tìm đường ghi PostgreSQL dự phòng khi publish Kafka lỗi.
5. Trong Prometheus chạy truy vấn `sum(skin_predictions_total)`. So số đếm trước và sau một lần gửi mới, đợi một kỳ scrape rồi xem dashboard Grafana. Với alert-consumer, xem `docker compose logs --tail 50 alert-consumer`. Một ảnh hợp lệ chưa nhất thiết tạo cảnh báo.

**Test lỗi bằng Swagger.** Bỏ token và gửi ảnh hợp lệ → **401**. Với token hợp lệ và model đã nạp, gửi file text có MIME text/plain → **400**. Gửi file có MIME ảnh nhưng byte hỏng → **422**. Ảnh vượt giới hạn mặc định 15 MiB → **413**. Sau đó cấp lại token admin trước khi test phần quản trị.

## 6. Kiểm tra DVC trong đúng container chạy ingest

Mở shell của API:

```powershell
docker compose exec api sh
```

Trong shell Linux này, chạy:

```sh
cd /app
dvc root
dvc remote list
dvc status
```

Remote `minio_internal` của dự án khai báo bucket `s3://dvc-store`. Khi chưa cấu hình truy cập từ container, đặt endpoint và thông tin đăng nhập lấy từ môi trường đang chạy:

```sh
dvc remote modify --local minio_internal endpointurl http://minio:9000
dvc remote modify --local minio_internal access_key_id "$MINIO_ACCESS_KEY"
dvc remote modify --local minio_internal secret_access_key "$MINIO_SECRET_KEY"
dvc status -c -r minio_internal data/subset.dvc
exit
```

Các tùy chọn `--local` lưu vào `.dvc/config.local` trên volume dùng chung. Nếu remote còn thiếu object lần đầu, trạng thái chưa đồng bộ là có thể dự kiến. Nếu bị lỗi kết nối/quyền hoặc `dvc root` lỗi, xử lý bước này trước khi ingest review. `dvc status` cục bộ chỉ cho biết dữ liệu khớp con trỏ trên máy.

## 7. Review và thử hai nhánh ingest

**Ca A — ảnh trùng tập test.** Dùng tài khoản bác sĩ để gọi `POST /reviews` với ID ở bước 5 và nhãn gốc của ảnh. Với ảnh thuộc lớp mel, gửi payload sau.

```json
{"prediction_id":"THAY_BANG_ID_THAT","review_label":"mel"}
```

Kỳ vọng **201**, `GET /reviews` có đúng ID. Gọi `POST /admin/ingest-reviews`. Nếu đây là review mới duy nhất, kỳ vọng `leaked=1`, `ingested=0`. Hệ thống so byte với val/test nên dùng nguyên file gốc. Hàng chờ `GET /reviews/queue?status=pending` liệt kê dự đoán nhanh chưa duyệt ở mọi mức confidence. API lấy tên bác sĩ từ token đã xác thực.

**Ca B — ảnh mới đủ điều kiện train.** Upload một ảnh dermoscopy có nhãn đã biết, được phép dùng và thuộc tổn thương nằm ngoài train/val/test. Lưu ID mới, review đúng nhãn rồi gọi ingest. Endpoint xử lý toàn bộ review đang chờ, vì vậy ghi số lượng trước khi test. Kiểm tra:

- File xuất hiện ở `D:\works\KLTN\Code\data\subset\<nhãn>\<prediction_id>.jpg`.
- Response có `ingested` tăng, có `data_version` và `dvc: pushed`. MinIO có dữ liệu trong `dvc-store`. Kiểm tra remote bằng `docker compose exec api dvc status -c -r minio_internal data/subset.dvc`.
- Thay ID bằng ID của ca B trong câu SQL dưới đây để kiểm tra review. Giá trị `used_in_data_version` phải khớp phiên bản ingest khi DVC push thành công. Khi push lỗi, review hợp lệ còn chờ để thử lại.
- Gọi ingest lần nữa khi không có review mới. Kỳ vọng `ingested=0`.

```sql
SELECT prediction_id, review_label, used_in_data_version
FROM reviews WHERE prediction_id = 'THAY_BANG_ID_THAT';
```

Có thể nhập SQL ở trên sau khi mở `docker compose exec postgres psql -U skin -d skinlesion`. Gõ `\q` để thoát. Nếu chưa có ảnh mới phù hợp, ghi ca B **chưa thử**. Vẫn có thể chạy retrain thủ công bằng snapshot train hiện tại.

## 8. Chạy retrain thủ công và theo dõi đến quyết định cuối

1. Mở [Admin](http://localhost:3100/admin) hoặc Swagger `GET /admin/config`. Lưu toàn bộ JSON cấu hình hiện tại. Ghi version Production, `model_version` của health và mã DVC của train trước khi chạy.
2. Chọn `mode = smoke`, `auto_trigger_enabled = false`, kiến trúc `dermalitenet`. Để test nhanh trên CPU, có thể dùng `comparison_mode = single`, `epochs = 1`, `subset_per_class = 8` trong phần `smoke`. Đây là cấu hình thử luồng. Giữ bộ validation cố định và chính sách gate hiện tại. Nếu dùng Swagger `PUT /admin/config`, gửi **toàn bộ** JSON đã lấy và chỉ sửa các trường trên, vì endpoint thay cả cấu hình. Đọc lại bằng GET.
3. Gọi `POST /admin/retrain` một lần. Worker ở mode smoke kiểm tra ingest và snapshot trước khi train. Nếu vừa ingest ở bước 7 và không có review mới thì `ingested=0` là đúng. Mode `artifact` chấm bản Staging có số version cao nhất.
4. Lưu `run.flow_run_id` từ phản hồi `via=prefect`, rồi theo dõi đúng run đến trạng thái cuối. Khi API báo lỗi xác nhận, đối chiếu Flow Runs trước khi thử lại. Dùng `docker compose logs -f prefect-worker` ở cửa sổ thứ hai để xem tiến trình. Ctrl+C chỉ ngừng xem log.
5. Trong MLflow tìm **run mới** của lần smoke. Kiểm tra kiến trúc, số ảnh train/val, `data_version`, macro-F1, recall melanoma, accuracy, artifact checkpoint và candidate version. Xác nhận có log huấn luyện và candidate dùng đúng snapshot vừa ghi. Xác nhận Production và candidate dùng cùng tập validation khi so sánh.
6. Gọi `GET /admin/runs`, tìm lượt vừa chạy theo thời gian và candidate tag. Xem `gate_passed`, `promoted` và từng điều kiện trong `detail`. Gate mặc định yêu cầu macro-F1 tăng ít nhất 0,005, recall melanoma không giảm và đạt ít nhất 0,40, accuracy giảm tối đa 0,02.
7. **Nếu trượt gate**, giữ Production cũ. Gửi lại ảnh kiểm tra và xác nhận response mang version cũ. Đây là kết quả đạt của ca kiểm tra từ chối candidate. **Nếu qua gate**, đối chiếu Production trên MLflow với `models/production/meta.json` ở MinIO. Đợi API cập nhật, mặc định kiểm tra khoảng 30 giây một lần, rồi xem `/health` và upload lại chính ảnh cũ. Kỳ vọng ID prediction mới và `model_version` của candidate vừa phát hành. Nếu registry đổi mà response vẫn dùng model cũ, xem log đồng bộ MinIO và log API.
8. Ghi riêng trường hợp `no_candidate` nếu thiếu một trong hai model để so sánh. Trạng thái Prefect Completed chỉ cho biết flow kết thúc. Kết luận phát hành dựa trên quyết định gate và model thực sự trả dự đoán. Khi đánh giá gate, để workflow tự quyết định, vì nút Promote thủ công bỏ qua bước này.

## 9. Thử tự động, lưu bằng chứng và dừng

- **S1, S2, S3.** `GET /admin/trigger-status` cho biết ngưỡng, số mẫu, `fired`, `cooldown_ok` và `waiting_for_reset`. S1 đếm review chờ ingest. S2 và S3 tính trên cửa sổ gộp dự đoán nhanh, có thể chứa nhiều phiên bản model. Mỗi đợt đạt ngưỡng chỉ ghi nhận một lần trước khi chờ trở về chưa đạt. Bật công tắc S1–S3 trong Admin và lưu cấu hình để kiểm thử. Khôi phục cấu hình sau thử.
- **S4.** Trong Prefect kiểm tra deployment, lịch và thời điểm kế tiếp. Một run do scheduler tạo với reason S4 là bằng chứng cho lịch. Với mode smoke, preflight xử lý review, xác nhận snapshot và bỏ qua nếu snapshot tự động đã được thử hoặc huấn luyện.
- **Bằng chứng tối thiểu.** Lưu ảnh đầu vào và nhãn đã biết, response predict, log consumer, dòng PostgreSQL, object MinIO, kết quả ingest, Prefect run ID, MLflow version, kết quả gate và response predict cuối. Với mỗi ca ghi mong đợi, thực tế và Đạt/Chưa đạt/Chưa thử. Tránh chụp token hay mật khẩu vào biên bản.
- **Dừng sau buổi test.** Từ cùng thư mục Compose chạy `docker compose stop`. Khi tiếp tục với các container hiện có, chạy `docker compose start`. Dữ liệu đã ingest trong thư mục train và các bản ghi thử vẫn tồn tại.
