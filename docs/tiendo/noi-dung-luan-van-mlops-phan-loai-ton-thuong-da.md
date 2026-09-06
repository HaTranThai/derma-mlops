# THIẾT KẾ VÀ TRIỂN KHAI KIẾN TRÚC HỆ THỐNG MLOPS CHO PHÂN LOẠI TỔN THƯƠNG DA TỪ ẢNH DERMOSCOPY

> Luận văn trình bày mô hình phân loại tổn thương da và kiến trúc MLOps quản lý vòng đời dữ liệu, thí nghiệm, mô hình và vận hành hệ thống. Hệ thống chỉ phục vụ **hỗ trợ sàng lọc/tham khảo**, không thay thế chẩn đoán hay chỉ định điều trị của bác sĩ chuyên khoa.

---

## Thông tin bìa

**Trường:** Trường Đại học Công nghiệp Thành phố Hồ Chí Minh  
**Khoa:** Công nghệ Thông tin  
**Tên đề tài:** Thiết kế và triển khai kiến trúc hệ thống MLOps cho phân loại tổn thương da từ ảnh dermoscopy  
**Học viên:** Trần Thái Hà  
**MSHV:** `[Bổ sung]`  
**Lớp / Khóa:** `[Bổ sung]`  
**Giảng viên hướng dẫn:** `[Bổ sung]`  
**Thành phố Hồ Chí Minh, năm 2026**

---

# MỤC LỤC

1. [Chương 1. Giới thiệu chung](#chương-1-giới-thiệu-chung)
2. [Chương 2. Cơ sở lý thuyết và các nghiên cứu có liên quan](#chương-2-cơ-sở-lý-thuyết-và-các-nghiên-cứu-có-liên-quan)
3. [Chương 3. Mô hình phân loại tổn thương da từ ảnh dermoscopy](#chương-3-mô-hình-phân-loại-tổn-thương-da-từ-ảnh-dermoscopy)
4. [Chương 4. Hệ thống MLOps cho phân loại tổn thương da](#chương-4-hệ-thống-mlops-cho-phân-loại-tổn-thương-da)
5. [Chương 5. Kết luận và hướng phát triển](#chương-5-kết-luận-và-hướng-phát-triển)
6. [Công trình công bố](#công-trình-công-bố)
7. [Phụ lục](#phụ-lục)
8. [Tài liệu tham khảo](#tài-liệu-tham-khảo)

---

# CHƯƠNG 1. GIỚI THIỆU CHUNG

## 1.1. Lý do thực hiện đề tài

Các tổn thương da có nguy cơ ác tính, đặc biệt là u hắc tố (*melanoma*), cần được phát hiện và theo dõi sớm. Ảnh dermoscopy cung cấp nhiều thông tin trực quan về cấu trúc sắc tố, rìa và màu sắc của tổn thương. Sự phát triển của học sâu đã cho thấy tiềm năng đáng kể trong việc khai thác loại dữ liệu này; điển hình, Esteva và cộng sự đã chứng minh khả năng phân loại ung thư da của mạng nơ-ron tích chập trên tập dữ liệu chuẩn [1].

Tuy vậy, một mô hình có kết quả tốt trong môi trường thí nghiệm chưa đồng nghĩa với một sản phẩm có thể vận hành đáng tin cậy. Dữ liệu ảnh da thường mất cân bằng giữa các lớp; chất lượng và nguồn ảnh thực tế có thể khác dữ liệu huấn luyện; mô hình cũng có thể suy giảm khi phân phối dữ liệu thay đổi. Bên cạnh đó, việc lưu trữ dữ liệu, truy vết thí nghiệm, thay thế mô hình, quan sát vận hành và tiếp nhận phản hồi chuyên môn đều là những vấn đề ngoài bản thân mô hình [2], [3].

Vì thế, đề tài tiếp cận bài toán theo góc nhìn MLOps. Mục tiêu không phải xây dựng công cụ chẩn đoán tự động thay thế bác sĩ, mà là thiết kế và hiện thực một hệ thống hỗ trợ sàng lọc có quy trình quản lý vòng đời mô hình rõ ràng: dữ liệu có phiên bản, thực nghiệm có thể tái lập, dự đoán được ghi nhận, các trường hợp cần xem xét được đưa vào hàng chờ review, và mô hình mới chỉ được đưa vào phục vụ sau khi vượt qua cổng đánh giá.

## 1.2. Mục đích nghiên cứu

### 1.2.1. Mục tiêu tổng quát

Thiết kế và triển khai kiến trúc hệ thống MLOps hướng sự kiện, phân lớp và đóng gói container cho bài toán phân loại tổn thương da từ ảnh dermoscopy; qua đó bảo đảm khả năng tái lập, truy vết, quan sát và thay thế mô hình một cách có kiểm soát.

### 1.2.2. Mục tiêu cụ thể

- Xây dựng, huấn luyện và đánh giá mô hình phân loại bảy lớp tổn thương da trên dữ liệu HAM10000; ưu tiên chỉ số phù hợp dữ liệu mất cân bằng như macro-F1 và recall của lớp melanoma.
- Thiết kế kiến trúc nhiều lớp gồm giao diện, API phục vụ suy luận, lưu trữ, luồng sự kiện, giám sát, điều phối workflow và quản lý vòng đời mô hình.
- Quản lý phiên bản dữ liệu bằng DVC, theo dõi thí nghiệm và artifact bằng MLflow, lưu trữ đối tượng bằng MinIO, và điều phối retraining bằng Prefect.
- Tích hợp Grad-CAM để trực quan hóa vùng ảnh mà mô hình chú ý; tích hợp cơ chế xác thực, phân quyền và hàng chờ review.
- Xây dựng luồng retraining có cổng kiểm duyệt (*promote gate*) để chỉ đưa mô hình đạt yêu cầu vào môi trường Production.
- Đóng gói hệ thống bằng Docker Compose, kiểm thử các luồng API và đánh giá các yêu cầu vận hành cơ bản.

## 1.3. Đối tượng và phạm vi nghiên cứu

### 1.3.1. Đối tượng nghiên cứu

- Kiến trúc MLOps cho hệ thống học máy, đặc biệt là kiến trúc hướng sự kiện và nguyên tắc tách biệt trách nhiệm.
- Quy trình quản lý dữ liệu, thí nghiệm, artifact mô hình, phục vụ suy luận, monitoring và retraining.
- Mô hình học sâu phân loại ảnh dermoscopy, kỹ thuật knowledge distillation, xử lý mất cân bằng lớp và Grad-CAM.
- Bộ dữ liệu ảnh dermoscopy HAM10000 gồm bảy nhóm tổn thương.

### 1.3.2. Phạm vi nghiên cứu

Đề tài giới hạn ở ảnh dermoscopy công khai và bài toán phân loại bảy lớp: `akiec`, `bcc`, `bkl`, `df`, `mel`, `nv` và `vasc`. Hệ thống được triển khai trong môi trường cục bộ bằng Docker Compose, đồng thời mô phỏng các năng lực quản lý dữ liệu, dự đoán, review, giám sát và retraining.

Các nội dung ngoài phạm vi gồm: chẩn đoán lâm sàng chính thức, ảnh chụp điện thoại chưa được kiểm định, tích hợp hồ sơ bệnh án, triển khai đa vùng/HA trên cloud, và các yêu cầu tuân thủ pháp lý để sử dụng trong bệnh viện. Những nội dung này được nêu ở phần hướng phát triển.

## 1.4. Phương pháp nghiên cứu

Đề tài kết hợp nghiên cứu lý thuyết với thực nghiệm. Phần lý thuyết tổng hợp CNN, học chuyển giao, xử lý mất cân bằng, khả năng giải thích, MLOps, kiến trúc hướng sự kiện và các công cụ liên quan. Phần thực nghiệm huấn luyện mô hình trên HAM10000, đo lường các chỉ số phân loại, sau đó tích hợp mô hình vào hệ thống container hóa và kiểm chứng các luồng dữ liệu–mô hình–vận hành.

Việc đánh giá được thực hiện trên tập validation trong giai đoạn lựa chọn cấu hình và tập test giữ cố định để báo cáo kết quả cuối. Với dữ liệu mất cân bằng, accuracy được xem là chỉ số bổ trợ; macro-F1, recall melanoma, báo cáo theo từng lớp và ma trận nhầm lẫn là các chỉ số quan trọng để phân tích sâu hơn.

## 1.5. Ý nghĩa khoa học và thực tiễn

### 1.5.1. Ý nghĩa khoa học

Đề tài minh họa cách kết hợp một thành phần học sâu với kiến trúc MLOps hoàn chỉnh thay vì xem mô hình là điểm kết thúc. Các quyết định như tách serving khỏi xử lý hậu kỳ bằng sự kiện, quản lý dữ liệu bằng DVC, lưu artifact tập trung, registry thí nghiệm và cổng promote đều góp phần làm rõ mối liên hệ giữa chất lượng mô hình và chất lượng vận hành hệ thống.

Về đánh giá mô hình, đề tài sử dụng macro-F1 và recall melanoma bên cạnh accuracy để phản ánh tác động của mất cân bằng lớp. Về kiến trúc, đề tài đưa ra một mẫu triển khai nhỏ gọn, tái lập được và có thể tham khảo cho các bài toán thị giác máy tính khác.

### 1.5.2. Ý nghĩa thực tiễn

Hệ thống cung cấp giao diện hỗ trợ sàng lọc ảnh tổn thương da, hiển thị dự đoán, độ tin cậy, top-k và Grad-CAM. Quy trình có khả năng lưu lịch sử dự đoán, tiếp nhận nhãn review của người có thẩm quyền và đưa dữ liệu review vào quy trình cải tiến mô hình sau khi kiểm tra.

Việc đóng gói bằng Docker Compose cùng với cơ chế Git–DVC–MinIO–MLflow giúp hệ thống dễ tái lập trên môi trường khác. Tuy nhiên, đầu ra của hệ thống chỉ có ý nghĩa hỗ trợ tham khảo; không được sử dụng độc lập để kết luận bệnh lý hay quyết định điều trị.

## 1.6. Bố cục báo cáo

Luận văn gồm năm chương. Chương 1 giới thiệu bài toán, mục tiêu, phạm vi và ý nghĩa. Chương 2 trình bày cơ sở lý thuyết và các nghiên cứu có liên quan. Chương 3 trình bày thiết kế, thực nghiệm và kết quả của mô hình DermaLiteNet. Chương 4 trình bày kiến trúc hệ thống MLOps end-to-end, các luồng vận hành và kết quả hiện thực. Chương 5 tổng kết đóng góp, hạn chế và hướng phát triển.

---

# CHƯƠNG 2. CƠ SỞ LÝ THUYẾT VÀ CÁC NGHIÊN CỨU CÓ LIÊN QUAN

## 2.1. Các mô hình xử lý ảnh và phân loại tổn thương da

### 2.1.1. Nền tảng mô hình học sâu xử lý ảnh

Các kiến trúc học sâu xử lý ảnh thường gặp gồm CNN, Vision Transformer, mô hình lai CNN–Transformer và mô hình đa phương thức. Với DermaLiteNet, nền tảng chính là mạng nơ-ron tích chập (*Convolutional Neural Network – CNN*), có khả năng học các đặc trưng không gian trực tiếp từ ảnh. Các lớp convolution phát hiện đặc trưng cục bộ, các hàm kích hoạt tạo phi tuyến, còn pooling hoặc convolution stride giúp giảm kích thước đặc trưng. Các tầng sâu hơn kết hợp các đặc trưng cấp thấp thành đặc trưng ngữ nghĩa phục vụ phân loại.

AlexNet mở đầu cho sự phát triển mạnh của CNN trên ImageNet; VGG chứng minh hiệu quả của việc xếp chồng các convolution nhỏ; ResNet đưa vào kết nối phần dư để huấn luyện mạng sâu ổn định hơn [4]–[6]. Với bài toán bị giới hạn tài nguyên, EfficientNet cân bằng độ sâu, độ rộng và độ phân giải [7], trong khi MobileNetV3 sử dụng depthwise separable convolution để giảm chi phí tính toán [8].

### 2.1.2. Học chuyển giao và mô hình gọn nhẹ

Học chuyển giao (*transfer learning*) khởi tạo mô hình bằng trọng số đã học từ dữ liệu lớn như ImageNet, rồi tinh chỉnh cho dữ liệu ảnh y tế. Cách tiếp cận này hữu ích khi dữ liệu gán nhãn trong miền mục tiêu có quy mô vừa phải [9].

Trong đề tài, mô hình student DermaLiteNet được thiết kế để giảm số tham số. Student sử dụng stem convolution, chín khối MSIR và classifier bảy lớp. Khối MSIR mở rộng kênh bằng convolution 1×1, khai thác song song depthwise convolution 3×3 và 5×5, trộn hai nhánh theo trọng số học được, sau đó áp dụng coordinate attention và projection 1×1. Khi kích thước phù hợp, residual connection được dùng để bảo toàn thông tin. Sau backbone, hybrid pooling kết hợp global average pooling và global max pooling, đi qua dropout 0,25 và fully connected layer.

### 2.1.3. Knowledge distillation, mất cân bằng lớp và Grad-CAM

Knowledge distillation (KD) huấn luyện một student nhỏ học theo phân phối dự đoán mềm của teacher lớn. Trong cấu hình huấn luyện, teacher là ResNet50 khởi tạo từ ImageNet; student học đồng thời từ nhãn thật và logits của teacher với nhiệt độ `T = 6`. Teacher chỉ dùng trong huấn luyện; khi triển khai chỉ nạp student, nhờ đó giảm chi phí suy luận.

Dữ liệu y tế thường mất cân bằng, vì vậy mô hình dễ thiên lệch về lớp phổ biến. Các giải pháp gồm lấy mẫu có trọng số, class-weighted loss, Focal Loss và đánh giá bằng macro-F1 thay vì chỉ accuracy [10], [11]. DermaLiteNet áp dụng hai giai đoạn: giai đoạn đầu huấn luyện student có KD; giai đoạn sau đóng băng backbone và cân bằng lại classifier bằng `WeightedRandomSampler` để cải thiện chất lượng ở các lớp ít mẫu.

Grad-CAM tạo bản đồ nhiệt bằng gradient của lớp dự đoán đối với feature map cuối. Bản đồ này không phải bằng chứng y khoa hay lời giải thích nhân quả, nhưng là công cụ trực quan giúp người dùng kiểm tra xem vùng được mô hình chú ý có nằm gần tổn thương hay không [12].

## 2.2. Bài toán hỗ trợ sàng lọc tổn thương da từ ảnh

Bài toán nghiên cứu là **phân loại đa lớp có hỗ trợ chuyên gia**. Với ảnh đầu vào \(x\), mô hình dự đoán một phân phối xác suất trên bảy lớp \(p(y\mid x)\). Hệ thống trả về lớp có xác suất cao nhất, danh sách top-k, độ tin cậy và bản đồ Grad-CAM.

Vì ảnh đầu vào có thể không thuộc cùng phân phối với dữ liệu huấn luyện, confidence cao không được hiểu là chẩn đoán chắc chắn. Hệ thống do đó cần cảnh báo phù hợp, lưu dữ liệu vận hành và cung cấp hàng chờ review. Nhãn do người review xác nhận là nguồn dữ liệu tiềm năng cho retraining, sau khi qua kiểm tra chất lượng và tách biệt nghiêm ngặt với validation/test.

## 2.3. MLOps

MLOps là tập hợp nguyên tắc và thực hành nhằm đưa mô hình học máy vào vòng đời phần mềm có thể tái lập, kiểm thử, triển khai, quan sát và cải tiến liên tục [2], [3]. MLOps mở rộng DevOps bằng cách đưa thêm dữ liệu, pipeline huấn luyện, thí nghiệm, artifact mô hình và chất lượng sau triển khai vào phạm vi quản trị.

Các năng lực cốt lõi trong đề tài gồm:

| Năng lực | Vai trò trong hệ thống |
| --- | --- |
| Quản lý phiên bản mã | Git lưu mã nguồn, cấu hình và metadata DVC. |
| Quản lý phiên bản dữ liệu | DVC liên kết commit mã với phiên bản dữ liệu và remote storage. |
| Theo dõi thực nghiệm | MLflow lưu tham số, metric, artifact và thông tin run. |
| Lưu trữ đối tượng | MinIO lưu model, artifact MLflow, DVC remote và ảnh/binary. |
| Điều phối pipeline | Prefect chạy training/retraining theo lịch hoặc trigger. |
| Serving | FastAPI nạp model Production, phục vụ dự đoán và Grad-CAM. |
| Streaming | Kafka tách prediction path khỏi ghi log và monitoring hậu kỳ. |
| Monitoring | Prometheus thu metric; Grafana hiển thị dashboard/cảnh báo. |

Một pipeline MLOps có trách nhiệm với cả vòng đời: thu thập dữ liệu → kiểm tra/chia dữ liệu → versioning → huấn luyện → đánh giá → đăng ký artifact → promote có điều kiện → serving → giám sát → review → retraining. Mức tự động hóa phải phù hợp rủi ro của miền y tế: một mô hình mới không nên tự động thay thế Production chỉ vì có run mới [13].

## 2.4. Các nghiên cứu có liên quan

### 2.4.1. Tổng quan và phân tích

| Nghiên cứu | Nội dung chính | Điểm mạnh | Hạn chế/liên hệ với đề tài |
| --- | --- | --- | --- |
| Esteva et al. (2017) [1] | CNN cho phân loại ung thư da. | Chứng minh tiềm năng của deep learning trong da liễu. | Tập trung vào hiệu năng mô hình; chưa giải quyết toàn bộ vòng đời MLOps. |
| Tschandl et al. (2018) [14] | Công bố HAM10000, 10.015 ảnh dermoscopy, 7 lớp. | Nguồn dữ liệu công khai, phổ biến để thực nghiệm. | Mất cân bằng lớp; dữ liệu không thay thế dữ liệu lâm sàng đa trung tâm. |
| Buda et al. (2018) [10] | Khảo sát mất cân bằng trong CNN. | Cơ sở chọn macro-F1, lấy mẫu có trọng số và phân tích theo lớp. | Không chuyên biệt cho tổn thương da hay vận hành sau triển khai. |
| Selvaraju et al. (2017) [12] | Grad-CAM giải thích trực quan quyết định CNN. | Cung cấp công cụ kiểm tra trực quan và tăng khả năng giao tiếp kết quả. | Bản đồ nhiệt không bảo đảm tính đúng đắn lâm sàng, cần chuyên gia đánh giá. |
| Sculley et al. (2015) [2] | “Nợ kỹ thuật” ẩn trong hệ thống ML. | Đặt nền tảng cho việc xem dữ liệu/hạ tầng/vận hành là phần cốt lõi. | Không đưa ra một kiến trúc triển khai cụ thể cho ảnh y tế. |
| Gama et al. (2014) [15] | Tổng quan concept drift. | Cơ sở lý thuyết cho monitoring và trigger retraining. | Phát hiện drift không tự động suy ra chất lượng lâm sàng giảm. |
| Kreuzberger et al. (2023) [3] | Tổng quan định nghĩa và kiến trúc MLOps. | Nêu rõ nguyên lý tái lập, tự động hóa, cộng tác. | Khung tổng quát; cần cụ thể hóa thành dịch vụ và luồng dữ liệu. |
| Tschandl et al. (2020) [16] | Cộng tác người–máy trong nhận diện ung thư da. | Củng cố vai trò hỗ trợ chuyên gia thay vì thay thế chuyên gia. | Không phải một hệ thống MLOps end-to-end. |

Các công trình về mô hình gọn nhẹ cung cấp tham khảo về sự đánh đổi giữa số tham số và hiệu năng. Do các nghiên cứu có thể sử dụng bộ dữ liệu, protocol chia dữ liệu và biến thể F1 khác nhau, các số liệu không được xem là benchmark trực tiếp với DermaLiteNet.

| Mô hình | Số tham số | Chỉ số công bố | Phạm vi so sánh |
| --- | ---: | ---: | --- |
| TinyStudent (Kabir et al., 2024) | 0,35M | Accuracy 85,45% | Không quy đổi sang macro-F1. |
| Custom CNN (Al Mamun et al., 2025) | 0,693M | Accuracy 87,05% | Chỉ số F-score và protocol được diễn giải theo bài báo gốc. |
| LGGC-Net (Sarker et al., 2026) | 0,813M | Average F1 76,15% | Không đồng nhất với macro-F1. |
| MobileNet (Chaturvedi et al.) | khoảng 4,25M | Weighted F1 83,10% | Khác loại F1. |
| Wide-ShuffleNet (Hoang et al., 2022) | 1,8M | Macro-F1 72,61% | Cần đối chiếu dữ liệu và cách chia tập. |
| DermaLiteNet | khoảng 0,495M | Test accuracy 79,57%; macro-F1 59,61% | Kết quả theo protocol thực nghiệm của đề tài. |

### 2.4.2. Khoảng trống nghiên cứu

Thứ nhất, nhiều nghiên cứu phân loại tổn thương da tập trung tối ưu một lần trên bộ dữ liệu chuẩn, trong khi quy trình lưu dữ liệu, theo dõi prediction, review, phát hiện suy giảm và cập nhật model thường không được mô tả đầy đủ. Thứ hai, các tài liệu MLOps có tính khái quát cao, ít cụ thể hóa các yêu cầu an toàn, mất cân bằng lớp và khả năng giải thích của một bài toán ảnh y tế.

Đóng góp của đề tài là một hiện thực end-to-end ở quy mô đồ án: mô hình gọn nhẹ có thể thay thế, data/model lineage rõ ràng, serving tách khỏi luồng hậu kỳ, và mô hình mới phải qua cổng đánh giá trước khi được phục vụ.

### 2.4.3. Các đề xuất nghiên cứu

**Đề xuất 1 – Mô hình gọn nhẹ có cân bằng lớp.** Sử dụng DermaLiteNet với MSIR, knowledge distillation và classifier rebalancing để cân bằng giữa chi phí suy luận và chất lượng dự đoán. Đánh giá ưu tiên macro-F1 cùng recall melanoma để giảm nguy cơ accuracy bị chi phối bởi lớp phổ biến.

**Đề xuất 2 – Diễn giải đầu ra cho người dùng.** Tích hợp Grad-CAM vào luồng dự đoán để cung cấp dấu hiệu trực quan về vùng ảnh được mô hình chú ý. Kết quả diễn giải được trình bày như thông tin hỗ trợ, không phải xác nhận lâm sàng.

**Đề xuất 3 – Data lineage có thể tái lập.** Kết hợp Git, DVC và MinIO để liên kết mã nguồn, file metadata và nội dung dữ liệu lớn. Mỗi thử nghiệm cần ghi nhận được commit mã, phiên bản dữ liệu và artifact tương ứng.

**Đề xuất 4 – Serving và hậu xử lý tách rời.** FastAPI phục vụ dự đoán theo đường đồng bộ; Kafka phân phối event cho ghi log, theo dõi và xử lý hậu kỳ. Cách tổ chức này giảm phụ thuộc của đường phục vụ vào các tác vụ không cần phản hồi ngay.

**Đề xuất 5 – Retraining có kiểm duyệt.** Prefect điều phối workflow; MLflow theo dõi candidate; promote gate chỉ cho phép chuyển model khi các metric mục tiêu trên tập test cố định đạt điều kiện. Điều này phù hợp hơn với miền rủi ro cao so với tự động thay model không kiểm soát.

**Đề xuất 6 – Quan sát được vận hành.** Thu thập metric kỹ thuật và tín hiệu chất lượng như confidence, phân phối lớp, tỷ lệ ảnh low-confidence và dữ liệu đã review. Monitoring được dùng để ưu tiên kiểm tra, không thay thế đánh giá y khoa về drift.

---

# CHƯƠNG 3. MÔ HÌNH PHÂN LOẠI TỔN THƯƠNG DA TỪ ẢNH DERMOSCOPY

## 3.1. Phát biểu bài toán

Cho ảnh dermoscopy \(x\), mô hình cần dự đoán một trong bảy lớp \(\mathcal{Y}=\{akiec, bcc, bkl, df, mel, nv, vasc\}\). Bài toán được mô hình hóa là phân loại đa lớp:

\[
\hat{y}=\underset{y\in\mathcal{Y}}{\arg\max}\;p(y\mid x;\theta).
\]

Trong đó \(\theta\) là tham số của mô hình. Ngoài nhãn dự đoán, hệ thống trả về xác suất top-k và bản đồ Grad-CAM. Do sự chênh lệch số mẫu theo lớp, mục tiêu không chỉ là tối đa hóa accuracy mà còn phải cải thiện khả năng nhận diện đều giữa các lớp.

## 3.2. Dữ liệu và tiền xử lý

### 3.2.1. Bộ dữ liệu

HAM10000 gồm 10.015 ảnh dermoscopy của bảy nhóm tổn thương da [14]. Dữ liệu thực nghiệm được tổ chức thành ba tập `train`, `val` và `test`, với tổng số mẫu tương ứng 6.959, 1.529 và 1.527; tổng cộng 10.015 ảnh.

| Mã lớp | Diễn giải ngắn |
| --- | --- |
| `akiec` | Actinic keratoses / intraepithelial carcinoma |
| `bcc` | Basal cell carcinoma |
| `bkl` | Benign keratosis-like lesions |
| `df` | Dermatofibroma |
| `mel` | Melanoma |
| `nv` | Melanocytic nevi |
| `vasc` | Vascular lesions |

### 3.2.2. Tiền xử lý và kiểm soát rò rỉ

Ảnh được resize về 224×224 và chuẩn hóa theo pipeline thí nghiệm. Việc chia dữ liệu cần bảo đảm cùng một tổn thương hoặc cùng bệnh nhân (nếu metadata cho phép) không xuất hiện đồng thời ở train và validation/test. Augmentation chỉ áp dụng cho train; validation và test phải dùng tiền xử lý xác định để đánh giá công bằng.

Khi đưa dữ liệu review vào train, hệ thống cần: kiểm tra định dạng và nhãn, chống trùng lặp, loại dữ liệu trùng với validation/test, ghi nhận nguồn và phiên bản DVC. Đây là điều kiện tiên quyết để kết quả retraining có ý nghĩa.

## 3.3. Giải pháp đề xuất: DermaLiteNet

### 3.3.1. Ý tưởng thiết kế

Giải pháp sử dụng teacher ResNet50 và student DermaLiteNet. Teacher giàu năng lực biểu diễn hơn được dùng ở giai đoạn huấn luyện để cung cấp soft target. Student được thiết kế gọn nhẹ để phục vụ suy luận. Sau khi student học từ teacher và nhãn thật, classifier được tinh chỉnh lại với lấy mẫu có trọng số nhằm giảm thiên lệch do mất cân bằng lớp.

### 3.3.2. Kiến trúc student

| Khối | Cấu hình chính |
| --- | --- |
| Input | 224×224×3 |
| Stem | Conv 3×3, stride 2, 24 channels, BatchNorm, SiLU |
| Stage 1 | MSIR 24→32, stride 2; MSIR 32→32, stride 1 |
| Stage 2 | MSIR 32→48, stride 2; MSIR 48→48, stride 1 |
| Stage 3 | MSIR 48→80, stride 2; MSIR 80→80, stride 1 |
| Stage 4 | MSIR 80→128, stride 2; MSIR 128→128; MSIR 128→192 |
| Head | Hybrid pooling (GAP + GMP) → Dropout 0,25 → FC 192→7 |

Mỗi MSIR gồm expansion convolution 1×1, hai nhánh depthwise convolution 3×3 và 5×5, trộn có trọng số học được, coordinate attention và projection 1×1. Residual được sử dụng khi số kênh và stride tương thích. Mô hình student có khoảng **0,495 triệu tham số**; đây là model được lưu/serving, không phải teacher ResNet50.

`[Hình 3.1. Kiến trúc DermaLiteNet với two-stage KD và classifier rebalancing]`

### 3.3.3. Huấn luyện hai giai đoạn

Ở giai đoạn KD, hàm mục tiêu kết hợp loss theo nhãn thật và loss distillation theo logits của teacher. Tham số thực nghiệm gồm temperature `T = 6`, hệ số KD cực đại `0,15`, warm-up/ramp cho KD và EMA với decay `0,999`.

Ở giai đoạn classifier rebalancing (cRT), backbone được đóng băng; chỉ fully connected classifier được tối ưu với `WeightedRandomSampler`. Việc này hướng đến phân bố học cân bằng hơn ở tầng phân loại, đặc biệt với những lớp có ít mẫu.

## 3.4. Thiết lập thực nghiệm và chỉ số đánh giá

### 3.4.1. Thiết lập thực nghiệm

Cấu hình thực nghiệm đặt seed 42, kích thước ảnh 224, batch size 32, số lớp 7. Số epoch cấu hình lần lượt là 30 epoch cho teacher, 90 epoch cho student stage 1 và 15 epoch cho cRT; cơ chế early stopping được dùng theo từng giai đoạn. Thông tin phần cứng, phiên bản thư viện, thời gian huấn luyện và augmentation được trình bày trong Phụ lục A.

### 3.4.2. Chỉ số đánh giá

Accuracy đo tỷ lệ dự đoán đúng trên toàn bộ mẫu:

\[
Accuracy=\frac{\text{số dự đoán đúng}}{\text{tổng số mẫu}}.
\]

Với mỗi lớp, precision, recall và F1-score lần lượt phản ánh độ chính xác của dự đoán dương, khả năng tìm được mẫu dương và trung bình điều hòa giữa hai đại lượng. Macro-F1 là trung bình F1 không trọng số của các lớp, nên không bị lớp `nv` chi phối như accuracy/weighted-F1. Recall lớp `mel` được báo cáo riêng vì bỏ sót melanoma là vấn đề cần đặc biệt quan tâm trong bối cảnh hỗ trợ sàng lọc.

## 3.5. Kết quả thực nghiệm

### 3.5.1. Kết quả tổng hợp

| Tập đánh giá | Accuracy | Macro-F1 | Recall melanoma |
| --- | ---: | ---: | ---: |
| Validation | 80,84% | 63,00% | 48,08% |
| Test | **79,57%** | **59,61%** | **43,55%** |

Kết quả trên test thấp hơn validation một mức vừa phải. Điều này cho thấy mô hình có khả năng tổng quát hóa ở mức ban đầu, song hiệu quả chưa đồng đều giữa các lớp. Vì thế, không nên kết luận chất lượng model chỉ dựa vào accuracy gần 80%.

### 3.5.2. Báo cáo theo lớp trên tập test

| Lớp | Precision | Recall | F1-score | Support |
| --- | ---: | ---: | ---: | ---: |
| akiec | 55,35% | 52,08% | 53,19% | 48 |
| bcc | 61,43% | 65,15% | 63,24% | 66 |
| bkl | 62,73% | 58,72% | 60,61% | 172 |
| df | 30,00% | 30,00% | 30,00% | 10 |
| mel | 52,94% | 43,55% | 47,79% | 186 |
| nv | 88,71% | 92,82% | 90,72% | 1.016 |
| vasc | 79,17% | 65,52% | 71,70% | 29 |
| **Macro average** | **61,48%** | **58,26%** | **59,61%** | **1.527** |
| **Weighted average** | **78,60%** | **79,57%** | **78,98%** | **1.527** |

Lớp `nv` có số lượng mẫu vượt trội nên đạt F1 cao và ảnh hưởng mạnh đến weighted average/accuracy. Trong khi đó, `df` chỉ có 10 mẫu test và `mel` có recall 43,55%, cho thấy vấn đề mất cân bằng vẫn cần tiếp tục xử lý. Do đó, macro-F1 59,61% phản ánh trung thực hơn hiệu năng đồng đều giữa các lớp.

`[Hình 3.2. Ma trận nhầm lẫn trên tập test]`  
`[Hình 3.3. Ví dụ dự đoán và Grad-CAM]`

### 3.5.3. Thảo luận kết quả

Với khoảng 0,495M tham số, DermaLiteNet phù hợp mục tiêu mô hình gọn nhẹ để tích hợp vào hệ thống. Tuy nhiên, kết quả chưa đủ để sử dụng trong môi trường chẩn đoán thực tế: recall melanoma còn thấp, các lớp hiếm có độ bất định cao, và chưa có đánh giá đa trung tâm hay trên ảnh chụp điện thoại.

Hướng cải thiện trong phần mô hình gồm: kiểm soát chia dữ liệu theo lesion/patient, augmentation phù hợp miền ảnh dermoscopy, điều chỉnh loss/lấy mẫu cho lớp hiếm, hiệu chỉnh confidence, ensemble hoặc transfer learning mạnh hơn và đánh giá external validation. Mọi cải tiến cần so sánh trên cùng split test cố định và được lưu run trong MLflow.

---

# CHƯƠNG 4. HỆ THỐNG MLOPS CHO PHÂN LOẠI TỔN THƯƠNG DA

## 4.1. Yêu cầu và nguyên tắc thiết kế

### 4.1.1. Yêu cầu chức năng

- Người dùng đăng nhập, tải ảnh, xem dự đoán, top-k, confidence và Grad-CAM.
- Phân quyền vai trò cho người dùng, bác sĩ/reviewer và quản trị viên.
- Lưu lịch sử prediction và phát sinh dữ liệu review cho các trường hợp cần kiểm tra.
- Quản lý cấu hình mô hình; nạp/reload model Production; theo dõi artifact và run.
- Quản lý dữ liệu có phiên bản, điều phối training/retraining và ghi nhận kết quả đánh giá.
- Quan sát metric vận hành và các chỉ dấu hỗ trợ phát hiện suy giảm.

### 4.1.2. Yêu cầu phi chức năng

| Thuộc tính | Cách đáp ứng |
| --- | --- |
| Tái lập | Git lưu code/config; DVC lưu metadata phiên bản dữ liệu; MLflow lưu run và artifact. |
| Khả năng bảo trì | Mỗi dịch vụ có trách nhiệm rõ ràng, giao tiếp qua HTTP hoặc event. |
| Hiệu năng | Serving đồng bộ chỉ thực hiện công việc cần để trả kết quả; hậu xử lý đi qua Kafka. |
| Khả năng mở rộng | API serving được thiết kế phi trạng thái để có thể nhân bản; có thể thêm consumer Kafka độc lập. |
| Tính quan sát được | Prometheus thu metric, Grafana trực quan hóa dashboard. |
| An toàn cơ bản | JWT, RBAC, kiểm tra định dạng upload, tách secrets vào biến môi trường. |
| Quản trị model | Candidate phải qua gate trước khi có thể trở thành Production. |

## 4.2. Thiết kế tổng quát của hệ thống

Hệ thống được tổ chức thành các lớp giao tiếp rõ ràng. Frontend cung cấp giao diện; FastAPI là lớp phục vụ nghiệp vụ và suy luận; PostgreSQL/MinIO là lớp lưu trữ; Kafka xử lý event; MLflow, Prefect, DVC quản lý vòng đời ML; Prometheus/Grafana quan sát vận hành.

```mermaid
flowchart LR
    U[Người dùng / Bác sĩ / Quản trị viên] --> FE[Next.js Frontend]
    FE -->|JWT + HTTP| API[FastAPI API]
    API --> MODEL[PyTorch: DermaLiteNet + Grad-CAM]
    API --> PG[(PostgreSQL)]
    API --> MINIO[(MinIO: models, artifacts, ảnh)]
    API -->|prediction event| KAFKA[Kafka]
    KAFKA --> LOG[Consumer ghi log]
    KAFKA --> MON[Consumer monitoring/drift]
    LOG --> PG
    MON --> PROM[Prometheus]
    PROM --> GRAF[Grafana]
    DVC[DVC + Git] <--> MINIO
    PREFECT[Prefect workflow] --> TRAIN[Huấn luyện / Đánh giá]
    TRAIN --> MLFLOW[MLflow Tracking / Registry]
    TRAIN --> MINIO
    MLFLOW --> GATE[Promote Gate]
    GATE -->|Đạt điều kiện| MINIO
    MINIO -->|Reload có kiểm soát| API
```

`[Hình 4.1. Kiến trúc tổng thể của hệ thống]`

### 4.2.1. Thành phần và trách nhiệm

| Lớp/thành phần | Công nghệ | Trách nhiệm |
| --- | --- | --- |
| Giao diện | Next.js, React, Tailwind CSS | Đăng nhập, upload ảnh, hiển thị kết quả/lịch sử/review/quản trị. |
| API serving | FastAPI, PyTorch | Xác thực JWT, RBAC, tiền xử lý, suy luận, Grad-CAM, quản lý model. |
| CSDL nghiệp vụ | PostgreSQL | Người dùng, lịch sử prediction, review, dữ liệu quản trị. |
| Object storage | MinIO | Model, artifact, DVC remote, ảnh/binary theo chính sách lưu trữ. |
| Event streaming | Apache Kafka | Phát và tiêu thụ event prediction không đồng bộ. |
| Tracking/registry | MLflow | Params, metrics, artifact, candidate/registry. |
| Orchestration | Prefect | Training, retraining, retry/lịch chạy/trạng thái workflow. |
| Data versioning | DVC + Git | Liên kết phiên bản dữ liệu với commit mã nguồn. |
| Monitoring | Prometheus, Grafana | Thu thập metric, dashboard, cảnh báo. |
| Đóng gói | Docker Compose | Khởi động đồng bộ môi trường nhiều dịch vụ. |

### 4.2.2. Luồng phục vụ dự đoán

1. Người dùng đăng nhập và nhận JWT.
2. Người dùng tải ảnh lên qua giao diện Next.js; frontend chuyển yêu cầu đến FastAPI.
3. FastAPI xác thực token, kiểm tra quyền và kiểm tra dữ liệu đầu vào.
4. Ảnh được tiền xử lý rồi truyền vào model Production đã nạp trong RAM.
5. API trả về nhãn dự đoán, top-k, confidence và Grad-CAM; đồng thời lưu/đẩy event theo thiết kế.
6. Event prediction được consumer xử lý để lưu lịch sử và cập nhật tín hiệu monitoring mà không làm chậm phản hồi chính.

`[Hình 4.2. Luồng phục vụ dự đoán]`

### 4.2.3. Luồng dữ liệu, Git, DVC và MinIO

Git quản lý source code, cấu hình và file `.dvc`; Git không nên chứa trực tiếp ảnh/mô hình lớn. DVC tạo metadata trỏ đến nội dung dữ liệu; MinIO là remote object storage giữ blob dữ liệu thực. Khi muốn tái lập một thí nghiệm, người dùng checkout đúng commit Git, sau đó chạy `dvc pull` để nhận đúng phiên bản dữ liệu tương ứng.

```text
Kaggle / nguồn dữ liệu đã được phê duyệt
        │
        ├─> kiểm tra cấu trúc, nhãn, split và rò rỉ
        ├─> dvc add / cập nhật metadata
        ├─> git commit file .dvc + code/config
        └─> dvc push dữ liệu thật lên MinIO (dvc-store)

Máy/máy chủ khác: git clone → git checkout <commit> → dvc pull
```

MinIO cũng lưu model đã được promote ở đường dẫn logic như `models/production/model.pt`. Backend tải artifact Production từ object storage vào bộ nhớ khi khởi động hoặc khi nhận lệnh reload hợp lệ. Việc upload một file model vào MinIO không tự động đổi model đang phục vụ: model đó còn cần đúng key/metadata, qua gate và được reload rõ ràng.

`[Hình 4.3. Luồng quản lý phiên bản dữ liệu với Git, DVC và MinIO]`

## 4.3. Dữ liệu trực tuyến và quản lý dữ liệu vận hành

Dữ liệu trực tuyến bao gồm ảnh upload, metadata tối thiểu, prediction, confidence, thời điểm, model version và phản hồi review. Chỉ những dữ liệu đã có cơ sở pháp lý/đồng ý phù hợp mới được lưu; cần hạn chế dữ liệu định danh cá nhân và có chính sách retention rõ ràng. Trong môi trường minh họa, dữ liệu được lưu cục bộ/MinIO; khi triển khai thực tế phải có chính sách bảo mật, mã hóa, phân quyền, audit và tuân thủ quy định tương ứng.

Ảnh low-confidence hoặc được người dùng/bác sĩ đánh dấu có thể đi vào review queue. Reviewer xác nhận hoặc hiệu chỉnh nhãn. Dữ liệu review không đi thẳng vào train: trước tiên phải kiểm tra chất lượng nhãn, trùng lặp, leakage với validation/test, phân bố lớp và version bằng DVC.

## 4.4. Công nghệ sử dụng

Hệ thống sử dụng **Python, PyTorch và FastAPI** ở backend để hiện thực suy luận, API và Grad-CAM. **Next.js/React** được dùng cho giao diện web, nơi người dùng tương tác với prediction, lịch sử, review và trang quản trị. **PostgreSQL** phù hợp lưu dữ liệu có cấu trúc, còn **MinIO** cung cấp object storage tương thích S3 cho file lớn như model, artifact và dữ liệu DVC.

Ở phần MLOps, **DVC** giải quyết quản lý phiên bản dữ liệu nhưng không thay thế Git; **MLflow** ghi lại thí nghiệm, metric và artifact; **Prefect** điều phối workflow huấn luyện; **Kafka** truyền event; **Prometheus/Grafana** thu thập và hiển thị metric. **Docker Compose** tạo môi trường nhất quán để các dịch vụ khởi động cùng nhau. Tập công nghệ này được lựa chọn vì mã nguồn mở, phổ biến, có giao diện tích hợp rõ ràng và phù hợp quy mô triển khai cục bộ của đề tài.

## 4.5. Mô hình huấn luyện và retraining trong hệ thống

### 4.5.1. Training ban đầu

Training ban đầu dùng phiên bản dữ liệu DVC xác định và cấu hình được lưu cùng code. Workflow thực hiện: tải dữ liệu → kiểm tra schema/split → huấn luyện teacher/student → classifier rebalancing → đánh giá validation/test → log metric/params/artifact vào MLflow → lưu model artifact vào MinIO. Kết quả được đăng ký như một candidate, chưa mặc định là Production.

### 4.5.2. Điều kiện kích hoạt retraining

Retraining có thể được kích hoạt bởi một hoặc nhiều tín hiệu sau:

- số lượng mẫu đã review và được xác nhận đủ ngưỡng;
- tỷ lệ dự đoán low-confidence tăng;
- phân phối confidence/lớp có dấu hiệu thay đổi so với baseline;
- đánh giá online trên dữ liệu đã review suy giảm;
- lịch định kỳ để tái đánh giá khi có dữ liệu mới.

Các tín hiệu này có vai trò kích hoạt kiểm tra hoặc workflow, không phải bằng chứng tự động rằng model đã sai. Ở bài toán y tế, quyết định đưa dữ liệu mới vào train hoặc thay model cần có người chịu trách nhiệm phê duyệt.

### 4.5.3. Training đến khi nào?

Mỗi giai đoạn huấn luyện dừng khi đạt số epoch cấu hình hoặc early stopping không thấy cải thiện metric validation trong số patience đã định. Không sử dụng test set để quyết định dừng epoch hay tinh chỉnh siêu tham số. Test chỉ được dùng trong bước đánh giá/gate cuối để tránh rò rỉ thông tin.

### 4.5.4. Chọn model tốt nhất và Promote Gate

Candidate được so với model Production trên cùng dữ liệu đánh giá cố định. Một ví dụ chính sách gate là: macro-F1 không thấp hơn Production quá ngưỡng cho phép; recall melanoma không giảm; artifact tải được; API smoke test thành công; metadata về data/model/code version đầy đủ. Ngưỡng cụ thể cần được cấu hình và lưu cùng run, không quyết định thủ công sau khi xem kết quả.

Khi đạt gate, artifact được gắn trạng thái Production/copy vào key production trong MinIO. Backend được reload có kiểm soát để dùng model mới. Nếu không đạt, candidate vẫn được lưu trong MLflow để truy vết, nhưng không thay thế model đang phục vụ.

```mermaid
flowchart LR
    A[Prediction low-confidence / Review / Drift signal] --> B[Review queue]
    B --> C[Nhãn được xác nhận]
    C --> D[Kiểm tra chất lượng và leakage]
    D --> E[DVC: phiên bản dữ liệu mới]
    E --> F[Prefect retraining]
    F --> G[MLflow: run + candidate]
    G --> H{Promote gate}
    H -->|Không đạt| I[Giữ Staging / phân tích]
    H -->|Đạt| J[Production artifact trên MinIO]
    J --> K[FastAPI reload model]
```

`[Hình 4.4. Luồng retraining và promote gate]`

## 4.6. Hệ thống online, monitoring và review queue

Serving và monitoring được tách thành hai đường. Đường serving ưu tiên phản hồi dự đoán cho người dùng. Đường hậu xử lý tiếp nhận event từ Kafka để ghi log, tổng hợp metric, cập nhật dashboard và phát hiện tín hiệu bất thường. Nếu một consumer gặp vấn đề, API không nên phụ thuộc trực tiếp vào việc consumer hoàn tất để trả prediction; cơ chế xử lý lỗi và retry vẫn cần được kiểm thử.

Prometheus thu thập metric kỹ thuật như số request, lỗi, độ trễ, trạng thái dịch vụ; Grafana trực quan hóa theo thời gian. Các chỉ số mô hình có thể gồm confidence trung bình, tỷ lệ low-confidence, tần suất theo lớp dự đoán và số review. Drift dựa trên những chỉ số này chỉ là heuristic trong phạm vi đề tài; nó không thay thế external validation hay thẩm định chuyên môn.

`[Hình 4.5. Monitoring, Kafka và review queue]`

## 4.7. Kết quả hiện thực hệ thống

Phần này nên minh họa bằng ảnh chụp màn hình từ hệ thống đã chạy, mỗi hình có chú thích ngắn và mô tả giá trị chức năng. Không dùng ảnh chứa token, mật khẩu, thông tin nhận dạng hoặc dữ liệu người bệnh thật.

| Hình cần chèn | Nội dung chứng minh |
| --- | --- |
| Hình 4.6 – Đăng nhập và Swagger Authorize | JWT/RBAC và gọi API có xác thực. |
| Hình 4.7 – Trang dự đoán | Upload ảnh, nhãn dự đoán, top-k và confidence. |
| Hình 4.8 – Grad-CAM | Khả năng trực quan hóa vùng model chú ý. |
| Hình 4.9 – Lịch sử prediction/review queue | Lưu vết prediction và quy trình review. |
| Hình 4.10 – MLflow | Run, params, metrics, artifact/candidate. |
| Hình 4.11 – Prefect | Workflow train/retrain và trạng thái chạy. |
| Hình 4.12 – MinIO | Bucket model/artifact/DVC remote. |
| Hình 4.13 – Grafana/Prometheus | Dashboard request, latency, confidence hoặc drift signal. |
| Hình 4.14 – Docker Compose | Các dịch vụ khởi động và health status. |

### 4.7.1. Kịch bản kiểm thử đề xuất

| Kịch bản | Kết quả mong đợi |
| --- | --- |
| Gọi `/auth/me` không có token | Trả lỗi 401. |
| Gọi API bằng token hợp lệ | Đúng thông tin người dùng/role. |
| Upload ảnh hợp lệ | Có nhãn, confidence, top-k và Grad-CAM; event được phát/lưu theo thiết kế. |
| Nạp model chưa tồn tại | API báo lỗi rõ ràng, không làm service crash. |
| Reload model Production hợp lệ | API xác nhận; prediction sau đó dùng model version mới. |
| Review ảnh low-confidence | Review được lưu và có trạng thái truy vết. |
| Candidate không đạt gate | Không đổi model Production. |
| Candidate đạt gate | Artifact chuyển Production và backend reload theo quy trình. |
| Khởi động lại một service phụ trợ | Serving và khôi phục service được quan sát/kiểm tra theo thiết kế. |

### 4.7.2. Đánh giá và giới hạn hiện thực

Hệ thống hiện chứng minh luồng end-to-end ở môi trường local Docker Compose. Đánh giá hiệu năng nên báo cáo theo phép đo tái lập được (ví dụ P50/P95 latency, số VU, cỡ ảnh, cấu hình máy, model version, warm/cold start); không nên đưa ra kết luận về khả năng chịu tải thực tế nếu chưa có test tương ứng.

Các giới hạn chính gồm inference CPU, hạ tầng single-node, chưa có TLS/HA/backup đa vùng đầy đủ, drift heuristic và thiếu đánh giá trên dữ liệu lâm sàng đa trung tâm. Những giới hạn này là lý do để hệ thống chỉ được xem là prototype nghiên cứu/hỗ trợ sàng lọc.

---

# CHƯƠNG 5. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN

## 5.1. Kết luận

Đề tài xây dựng hệ thống MLOps cho bài toán phân loại tổn thương da từ ảnh dermoscopy. Ở lớp mô hình, DermaLiteNet kết hợp kiến trúc gọn nhẹ, knowledge distillation và classifier rebalancing; kết quả trên tập test đạt accuracy 79,57%, macro-F1 59,61% và recall melanoma 43,55%. Mô hình được sử dụng như một thành phần phục vụ trong hệ thống; chất lượng ở các lớp hiếm và melanoma tiếp tục là trọng tâm cải thiện.

Ở lớp hệ thống, đề tài kết nối frontend, FastAPI, model serving/Grad-CAM, PostgreSQL, MinIO, Kafka, DVC, MLflow, Prefect, Prometheus và Grafana. Kiến trúc hướng sự kiện giúp tách prediction path khỏi các tác vụ ghi log/monitoring; Git–DVC–MinIO hỗ trợ truy vết dữ liệu; MLflow và Prefect hỗ trợ quản lý thí nghiệm/retraining; promote gate kiểm soát quá trình thay model Production.

Đóng góp chính của đề tài nằm ở việc đặt mô hình vào một vòng đời vận hành có truy vết và kiểm soát. Hệ thống không phải công cụ chẩn đoán y tế; mọi đầu ra cần được bác sĩ đánh giá trong bối cảnh lâm sàng phù hợp.

## 5.2. Hạn chế

- Kết quả mô hình còn bị ảnh hưởng bởi mất cân bằng lớp; recall melanoma và hiệu năng các lớp hiếm chưa đủ cho sử dụng lâm sàng.
- Dữ liệu thực nghiệm chủ yếu là ảnh dermoscopy công khai; chưa kiểm định nghiêm ngặt trên dữ liệu từ nhiều cơ sở hoặc ảnh chụp điện thoại.
- Monitoring drift hiện chủ yếu dựa vào heuristic; chưa chứng minh được drift đồng nghĩa với giảm chất lượng lâm sàng.
- Hạ tầng đang ở mức local/single-node Docker Compose, chưa có triển khai cloud, TLS, HA, secrets management và backup theo chuẩn production.
- Chưa có nghiên cứu người dùng hoặc đánh giá chuyên gia về mức hữu ích của Grad-CAM và giao diện review.

## 5.3. Hướng phát triển

- Mở rộng benchmark bằng external validation, chia theo patient/lesion và đánh giá calibration/uncertainty.
- Cải thiện model bằng augmentation phù hợp, focal/class-balanced loss, tinh chỉnh threshold và chiến lược nâng recall melanoma.
- Bổ sung phát hiện drift dựa trên embedding/covariate shift, đánh giá dựa trên nhãn review và quy trình human-in-the-loop rõ ràng hơn.
- Đưa hệ thống lên hạ tầng có bảo mật và độ sẵn sàng cao hơn: S3/cloud, Kubernetes, TLS, quản lý secrets, sao lưu và audit log.
- Hoàn thiện CI/CD, data validation, model validation, canary/shadow deployment và rollback khi có sự cố.
- Thực hiện đánh giá với chuyên gia da liễu để xác định cách hiển thị confidence, Grad-CAM và cảnh báo phù hợp, an toàn.

---

# CÔNG TRÌNH CÔNG BỐ

Danh mục công trình công bố liên quan đến luận văn được trình bày theo mẫu: Họ tên tác giả. (Năm). *Tên công trình*. Tên hội nghị/tạp chí, tập(số), trang. DOI/URL.

---

# PHỤ LỤC

## Phụ lục A. Cấu hình thí nghiệm cần lưu

- Commit Git của code huấn luyện: `[Bổ sung]`.
- Phiên bản dữ liệu DVC: `[Bổ sung]`.
- Hardware/GPU/CPU, RAM, thời gian train: `[Bổ sung]`.
- Phiên bản Python, PyTorch, CUDA, thư viện: `[Bổ sung]`.
- File config: image size 224, batch size 32, seed 42; teacher/student/cRT epochs theo cấu hình thực nghiệm.
- Artifact model và MLflow run ID: `[Bổ sung]`.

## Phụ lục B. Mẫu metadata truy vết

```json
{
  "model_name": "dermalitenet",
  "model_version": "[version]",
  "git_commit": "[commit]",
  "dvc_data_version": "[dvc-hash-or-tag]",
  "mlflow_run_id": "[run-id]",
  "trained_at": "[ISO-8601]",
  "metrics": {
    "test_accuracy": 0.7956777996070727,
    "test_macro_f1": 0.5961283695481667,
    "test_mel_recall": 0.43548387096774194
  }
}
```

## Phụ lục C. Hồ sơ bảo đảm tái lập và an toàn thông tin

Hồ sơ tái lập gồm thông tin bìa, commit mã nguồn, phiên bản dữ liệu DVC, MLflow run ID, artifact model, cấu hình phần cứng/phần mềm, sơ đồ kiến trúc, ma trận nhầm lẫn và ảnh giao diện có chú thích. Tài liệu và hình ảnh không chứa token, mật khẩu, endpoint nội bộ nhạy cảm hoặc dữ liệu định danh cá nhân.

---

# TÀI LIỆU THAM KHẢO

[1] Esteva, A., Kuprel, B., Novoa, R. A., Ko, J., Swetter, S. M., Blau, H. M., & Thrun, S. (2017). Dermatologist-level classification of skin cancer with deep neural networks. *Nature, 542*(7639), 115–118. https://doi.org/10.1038/nature21056

[2] Sculley, D., Holt, G., Golovin, D., Davydov, E., Phillips, T., Ebner, D., et al. (2015). Hidden technical debt in machine learning systems. *Advances in Neural Information Processing Systems, 28*.

[3] Kreuzberger, D., Kühl, N., & Hirschl, S. (2023). Machine learning operations (MLOps): Overview, definition, and architecture. *IEEE Access, 11*, 31866–31879. https://doi.org/10.1109/ACCESS.2023.3262138

[4] Krizhevsky, A., Sutskever, I., & Hinton, G. E. (2012). ImageNet classification with deep convolutional neural networks. *Advances in Neural Information Processing Systems, 25*.

[5] Simonyan, K., & Zisserman, A. (2015). Very deep convolutional networks for large-scale image recognition. *International Conference on Learning Representations*. https://doi.org/10.48550/arXiv.1409.1556

[6] He, K., Zhang, X., Ren, S., & Sun, J. (2016). Deep residual learning for image recognition. *Proceedings of CVPR*, 770–778. https://doi.org/10.1109/CVPR.2016.90

[7] Tan, M., & Le, Q. (2019). EfficientNet: Rethinking model scaling for convolutional neural networks. *Proceedings of ICML, 97*, 6105–6114. https://doi.org/10.48550/arXiv.1905.11946

[8] Howard, A., Sandler, M., Chu, G., Chen, L.-C., Chen, B., Tan, M., et al. (2019). Searching for MobileNetV3. *Proceedings of ICCV*, 1314–1324. https://doi.org/10.1109/ICCV.2019.00140

[9] Pan, S. J., & Yang, Q. (2010). A survey on transfer learning. *IEEE Transactions on Knowledge and Data Engineering, 22*(10), 1345–1359. https://doi.org/10.1109/TKDE.2009.191

[10] Buda, M., Maki, A., & Mazurowski, M. A. (2018). A systematic study of the class imbalance problem in convolutional neural networks. *Neural Networks, 106*, 249–259. https://doi.org/10.1016/j.neunet.2018.07.011

[11] Lin, T.-Y., Goyal, P., Girshick, R., He, K., & Dollár, P. (2017). Focal loss for dense object detection. *Proceedings of ICCV*, 2980–2988. https://doi.org/10.1109/ICCV.2017.324

[12] Selvaraju, R. R., Cogswell, M., Das, A., Vedantam, R., Parikh, D., & Batra, D. (2017). Grad-CAM: Visual explanations from deep networks via gradient-based localization. *Proceedings of ICCV*, 618–626. https://doi.org/10.1109/ICCV.2017.74

[13] Google Cloud. (2024). *MLOps: Continuous delivery and automation pipelines in machine learning*. https://cloud.google.com/architecture/mlops-continuous-delivery-and-automation-pipelines-in-machine-learning

[14] Tschandl, P., Rosendahl, C., & Kittler, H. (2018). The HAM10000 dataset, a large collection of multi-source dermatoscopic images of common pigmented skin lesions. *Scientific Data, 5*, 180161. https://doi.org/10.1038/sdata.2018.161

[15] Gama, J., Žliobaitė, I., Bifet, A., Pechenizkiy, M., & Bouchachia, A. (2014). A survey on concept drift adaptation. *ACM Computing Surveys, 46*(4), 1–37. https://doi.org/10.1145/2523813

[16] Tschandl, P., Rinner, C., Apalla, Z., Argenziano, G., Codella, N., Halpern, A., et al. (2020). Human-computer collaboration for skin cancer recognition. *Nature Medicine, 26*(8), 1229–1234. https://doi.org/10.1038/s41591-020-0942-0

[17] Iterative. (2024). *DVC documentation*. https://dvc.org/doc

[18] Databricks. (2024). *MLflow documentation*. https://mlflow.org/docs/latest/

[19] Prefect Technologies. (2024). *Prefect documentation*. https://docs.prefect.io/

[20] Apache Software Foundation. (2024). *Apache Kafka documentation*. https://kafka.apache.org/documentation/

[21] MinIO Inc. (2024). *MinIO object storage documentation*. https://min.io/docs/minio/linux/index.html

[22] Paszke, A., Gross, S., Massa, F., Lerer, A., Bradbury, J., Chanan, G., et al. (2019). PyTorch: An imperative style, high-performance deep learning library. *Advances in Neural Information Processing Systems, 32*.

[23] Bass, L., Clements, P., & Kazman, R. (2012). *Software architecture in practice* (3rd ed.). Addison-Wesley.

[24] Kleppmann, M. (2017). *Designing data-intensive applications*. O'Reilly Media.

[25] Merkel, D. (2014). Docker: Lightweight Linux containers for consistent development and deployment. *Linux Journal, 2014*(239), 2.
