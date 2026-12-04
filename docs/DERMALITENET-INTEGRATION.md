# Tích hợp DermaLiteNet vào DermaMLOps

## 1. Kiến trúc đang được hỗ trợ

DermaLiteNet trong `notebooks/DermaLiteNet.ipynb` sử dụng:

- MobileNetV3-Small làm feature extractor.
- Efficient Channel Attention (ECA).
- Generalized Mean Pooling (GeM).
- Dropout và một linear classifier cho 7 lớp HAM10000.
- Temperature scaling được fit trên validation để calibration confidence.

Backend dùng cùng source kiến trúc tại `code/backend/app/models/dermalitenet.py`. Serving không cần file Python được notebook export; chỉ cần checkpoint `.pt` vì kiến trúc đã được version hóa trong source hệ thống.

## 2. Contract của artifact

Artifact notebook phải có tối thiểu các trường:

```text
architecture = dermalitenet
model_state_dict
class_names = [akiec, bcc, bkl, df, mel, nv, vasc]
image_size
mean
std
temperature
```

Backend còn đọc `split_signature`, `val_metrics`, `test_metrics`, `calibration`, `status` và `format_version` khi có. Contract checkpoint dạng `model_name`, `classes`, `state_dict`, `version` vẫn được dùng cho các baseline nhẹ.

## 3. Các model dùng để so sánh

DermaLiteNet vẫn là model chính và không thay đổi kiến trúc. Ba model đối chứng đều thuộc nhóm nhẹ, phù hợp chạy CPU:

| Model | Số tham số với 7 lớp |
|---|---:|
| `dermalitenet` | 931.053 |
| `mobilenet_v3_small` | 1.525.031 |
| `shufflenet_v2_x0_5` | 348.967 |
| `squeezenet1_1` | 726.087 |

### Chế độ retrain và so sánh

- `single`: chỉ train model trong trường `smoke.arch` (mặc định là `dermalitenet`).
- `selected`: train tuần tự các model trong `smoke.archs`.
- `all`: train tuần tự cả bốn model trong bảng trên.

Mọi candidate dùng cùng tập train, tập validation, seed và cấu hình cơ bản. Hệ thống ghi từng candidate thành một MLflow run, chọn candidate có `macro_f1` cao nhất, sau đó mới chấm lại checkpoint Production cũ trên cùng `data/val` và áp promotion gate. Nếu Macro-F1 bằng nhau, hệ thống ưu tiên melanoma recall rồi đến P95 latency thấp hơn. Mặc định `warm_start_production=false` để benchmark kiến trúc công bằng; nếu bật, chỉ model cùng kiến trúc với Production được warm-start từ checkpoint cũ.

Mỗi candidate ghi thêm các chỉ số hiệu năng:

- Thời gian train, evaluation và tổng thời gian run.
- Latency CPU batch 1 P50/P95 và throughput; không gồm đọc ảnh/preprocessing/I/O.
- Tổng tham số, tham số trainable, kích thước FP32 và kích thước checkpoint.
- RSS trước/sau, peak RSS, CPU time/mức sử dụng CPU của process, số core/thread và tổng RAM của máy chạy worker.

Các số latency chỉ so sánh hợp lệ khi các model chạy trên cùng worker và không có tải nền lớn. Peak RSS là mức cao nhất của process retrain, không phải bộ nhớ tensor riêng tuyệt đối của từng model.

## 4. Quy trình đưa candidate vào hệ thống

1. Chạy toàn bộ notebook trên Kaggle.
2. Lấy file `dermalitenet_candidate.pt` trong thư mục output.
3. Upload file vào bucket `models` của MinIO, khuyến nghị key:

   ```text
   staging/dermalitenet_candidate.pt
   ```

4. Đăng nhập bằng admin, mở Admin → Model Registry.
5. Nhập key trên và version tag, sau đó chọn **Đăng ký checkpoint**.

Backend sẽ:

- Kiểm tra schema artifact, class order, mean/std và temperature.
- Dựng đúng kiến trúc DermaLiteNet.
- Chấm lại checkpoint trên `data/val` của hệ thống.
- Log params, metrics và artifact vào MLflow.
- Tạo model version ở stage Staging.
- Sao chép checkpoint vào vùng staging của MinIO.

Có thể gọi API trực tiếp:

```bash
curl -X POST http://localhost:8200/admin/register-checkpoint \
  -H "Authorization: Bearer $DERMA_ADMIN_JWT" \
  -H "Content-Type: application/json" \
  -d '{
    "model_key": "staging/dermalitenet_candidate.pt",
    "version_tag": "dermalitenet"
  }'
```

## 5. Serving và monitoring

Serving thực hiện đúng pipeline notebook:

```text
RGB → Resize bicubic → ToTensor → Normalize(mean, std)
    → logits / temperature → softmax
```

Response `/predict` có thêm:

- `entropy`: độ phân tán của toàn bộ phân phối xác suất.
- `confidence_margin`: chênh lệch giữa xác suất top-1 và top-2.
- `temperature`: hệ số calibration lấy từ artifact.

Ba giá trị này được ghi cùng prediction vào PostgreSQL/Kafka. Monitoring hiển thị entropy và confidence margin trung bình, đồng thời Prometheus xuất histogram `skin_prediction_entropy` và `skin_confidence_margin`.

## 6. Grad-CAM

Target layer của DermaLiteNet là block cuối trong `model.features`. Grad-CAM chạy backward trên logits chưa calibration; calibration chỉ được áp dụng khi chuyển logits thành xác suất.

## 7. Promote và reload

- Promote thủ công từ Admin đồng bộ artifact MLflow sang `models/production/model.pt`, rồi reload model serving ngay.
- Promote do Prefect worker thực hiện được API phát hiện qua `production/meta.json` và tự reload trong tối đa `MODEL_REFRESH_SECONDS` (mặc định 30 giây).
- Gate tiếp tục so sánh `macro_f1`, `melanoma_recall` và `accuracy` trên validation cố định của hệ thống.

## 8. Lưu ý an toàn

- Chỉ import checkpoint từ nguồn tin cậy vì checkpoint PyTorch được deserialize bằng `torch.load`.
- `status=candidate_not_approved` là metadata của artifact. Prefect phát hành qua gate. Admin có thể chọn bản Staging để Promote trực tiếp sau kiểm tra khả năng nạp và lưu nhật ký. Phiên bản đang phục vụ được đối chiếu qua MLflow, manifest MinIO và `/health`.
- Confidence đã calibration vẫn không phải độ chắc chắn lâm sàng và không thay thế chẩn đoán bác sĩ.
- `resume_last.pt` là checkpoint nội bộ của training, không được dùng cho serving.
