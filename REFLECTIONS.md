# Reflections — AWS Cost Control Engineering Insights (Group 6)

Dưới đây là phần phân tích chuyên sâu và trả lời chi tiết cho toàn bộ 5 câu hỏi định hướng từ đề bài của Nhóm 6:

### 1. Multi-account Architecture Expansion
* **Vấn đề:** Để mở rộng công cụ `costctl` chạy trên quy mô 100 tài khoản AWS thay vì chỉ một tài khoản cá nhân, chúng ta không thể sử dụng cơ chế cấu hình tĩnh (Hardcoded Credentials) hoặc lặp qua danh sách AWS Profiles cục bộ vì nó rất khó quản lý và bảo mật kém.
* **Giải pháp kiến trúc:** 1. Chúng ta cần triển khai mô hình **Phân quyền chéo tài khoản (Cross-Account IAM Roles)**. Tài khoản chạy CLI sẽ đóng vai trò Central Hub, sử dụng API `sts:AssumeRole` để lấy thông tin xác thực tạm thời từ các tài khoản thành viên (Spoke Accounts).
  2. Về mặt mã nguồn, thay vì khởi tạo một `boto3.client()` mặc định, hệ thống sẽ nhận vào một danh sách các Account IDs (hoặc quét tự động qua AWS Organizations), thực hiện vòng lặp giả định quyền hạn (Assume Role loop), sau đó thực thi các tác vụ thu thập dữ liệu (List/Cost) rồi kết xuất (Aggregate) thành một file báo cáo tổng hợp dạng CSV hoặc JSON chung cho toàn tổ chức.

### 2. `idle` Command vs AWS Trusted Advisor Metrics Analysis
* **Cơ chế đo lường:** Lệnh `idle` trong CLI của chúng ta sử dụng một cửa sổ thời gian ngắn (24 giờ) để kiểm tra CPU trung bình qua CloudWatch. Trong khi đó, AWS Trusted Advisor (TA) quét dữ liệu với chu kỳ dài hơn rất nhiều (14 ngày liên tục) và kết hợp thêm nhiều chỉ số khác như Network I/O.
* **Khi nào tin cậy `idle` CLI hơn:** Rất hữu ích trong môi trường phát triển (Dev/Staging) hoặc các khóa học ngắn hạn. Khi một kỹ sư bật hàng loạt instance lên để thử nghiệm trong ngày rồi quên tắt, lệnh `idle` sẽ phát hiện ra ngay lập tức sau 24 giờ để chúng ta hạ tầng kịp thời, tránh việc phải đợi tới 14 ngày của Trusted Advisor khiến tài khoản bị thâm hụt ngân sách nặng nề.
* **Khi nào tin cậy Trusted Advisor hơn:** Trong môi trường sản phẩm thực tế (Production). Có những ứng dụng xử lý dữ liệu đặc thù chỉ chạy một lần vào cuối tuần hoặc cuối tháng (Batch jobs). Nếu chỉ nhìn vào cửa sổ 24 giờ của `idle` CLI, chúng ta sẽ đánh giá sai tài nguyên đó đang rảnh rỗi và vô tình xóa nhầm, trong khi Trusted Advisor sẽ ghi nhận chu kỳ 14 ngày để đưa ra khuyến nghị chính xác hơn.

### 3. Reducing the Blast Radius of `clean --apply`
* **Operational Risk:** Executing a bulk-cleanup event like `clean --tag Environment=dev --apply` in an enterprise multi-tenant account introduces extreme blast-radius exposure if tags overlap across engineering squads.
* **Strategic Guardrails:** To enforce absolute structural safety, we require:
    1.  **Mandatory Dry-Run Baselines:** Enforcing a default visual ledger of target identifiers before applying structural delete actions.
    2.  **Attribute-Based Access Control (ABAC):** Applying rigid IAM policies containing specific target conditions (`aws:ResourceTag/Owner == "${aws:username}"`) so engineers can only purge assets they explicitly created.
    3.  **Active Resource Locks:** Utilizing AWS Native Termination Protection across production relational storage (RDS) and critical compute blocks to explicitly reject programmatic deletion APIs unless explicitly decoupled manually beforehand.

### 4. AI Copilot Integration & Modification Boundaries
* **Automated Scaffolding (~70%):** AI assisted in quickly generating standard Python control flow loops, handling standard boilerplate conversions for dictionary mapping, and looking up precise AWS Boto3 payload signatures (e.g., structure arrays inside `get_cost_and_usage`).
* **Manual Human Refinement (~30%):** Manual interception was critical to integrate precise exception blocks (`ClientError` wrappers), standardize data cast typings to adhere to rigid testing frameworks, và xử lý các tình huống biên (Edge cases) như việc lấy dữ liệu trống (`No Data` entries) out of CloudWatch streams to preserve program resilience.

### 5. W7 Carry-Over Strategy (Production Multi-Account Evolution)
* **Các lệnh giữ lại:** `list`, `cost`, và `migrate-gp3`. Lý do là khi bước sang tuần W7 (quản lý hệ thống production quy mô lớn trên nhiều tài khoản), việc quan sát hạ tầng (Visibility) và lập kế hoạch tối ưu hóa chi phí (Cost Optimizations) từ xa như nâng cấp ổ đĩa hàng loạt từ gp2 sang gp3 là cực kỳ quan trọng và an toàn.
* **Các lệnh loại bỏ hoặc hạn chế:** `terminate` và `clean`. Lý do là trên môi trường production lớn, tất cả các hành động xóa bỏ tài nguyên phải được quản lý thông qua quy trình **Hạ tầng dưới dạng mã (Infrastructure as Code - IaC)** như Terraform hoặc CloudFormation để đảm bảo tính nhất quán của trạng thái hệ thống (State). Việc dùng một công cụ CLI can thiệp trực tiếp để xóa tài nguyên theo tag ngoài luồng (Ad-hoc) rất dễ làm rách file state, gây ra xung đột cấu hình hệ thống nghiêm trọng.