# Schema PostgreSQL NAPAS

`alembic.ini` và các revision trong `migrations/versions/` lấy từ thư mục `database/` của [napas-app-server, commit 896cfed](https://github.com/nguyenddat/napas-app-server/tree/896cfed90d96a20f16dc44008459ab43781beeec/database).

Repo DB dùng Alembic để áp các revision có sẵn. `env.py` chạy trực tiếp theo revision, với cùng cấu hình `NAPAS_DATABASE_URL` và psycopg như backend. Các migration mới được tạo ở repo backend, nơi có model ORM, rồi đồng bộ vào repo DB trước khi triển khai.

Chạy từ gốc repo để xem revision mới nhất:

```bash
uv run --locked --no-dev --group database alembic -c database/alembic.ini heads
```

Script [deploy.sh](../deploy.sh) nạp URL từ Secret trên k3s, chạy `upgrade head` và xác minh revision hiện tại.
