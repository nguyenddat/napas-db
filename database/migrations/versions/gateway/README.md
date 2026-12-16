# Revision thuộc gateway

Thư mục này nhóm các revision thay đổi dữ liệu liên quan đến service gateway.
Chưa có revision tạo bảng nghiệp vụ.

Khi một module cần thay đổi schema, đặt revision tại `<ten_module>/<revision_id>_<mo_ta>.py`.
Ví dụ đường dẫn dự kiến: `database/migrations/versions/gateway/ingress/`.
Chỉ tạo thư mục module khi bắt đầu viết revision thực sự; không tạo revision rỗng để giữ chỗ.

Baseline chung `a10d00000001` nằm ở thư mục cha. `down_revision` nối tới head toàn cục,
kể cả khi revision trước thuộc service/module khác. Không tạo baseline/nhánh riêng cho gateway.

Xem [quy ước migration](../../../../docs/handbook/du-lieu-va-migration.md).
