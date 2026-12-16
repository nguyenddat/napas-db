# Triển khai PostgreSQL NAPAS trên EC2

Hướng dẫn demo trên một EC2 Ubuntu 24.04 có 2 vCPU, 4 GiB RAM, ổ hệ điều hành 8 GiB và ổ dữ liệu EBS gp3 20 GiB. CloudNativePG chạy một primary và hai standby trên cùng máy. Máy app kết nối đến public IPv4 của EC2 DB qua TCP `30432` và xác minh chứng chỉ TLS.

## 1. Đăng nhập, cập nhật và cài dependencies

Trong AWS Console vùng Sydney (`ap-southeast-2`), mở instance `ec2-napas-db`, bấm **Connect → EC2 Instance Connect → Connect** với user `ubuntu`.

Chạy khối lệnh sau trên **EC2 DB**.

```bash
sudo apt-get update &&
sudo apt-get install -y ca-certificates curl e2fsprogs git nano openssl python3
```

## 2. Mount ổ dữ liệu EBS

Nếu ổ đã mount đúng tại `/srv/napas-db`, sang bước 3.

### 2.1. Xác định ổ dữ liệu và tạo filesystem lần đầu

Trong **EC2 → Instance → Storage**, lấy ID của ổ dữ liệu 20 GiB. Trên **EC2 DB**, dùng cột `SERIAL` để tìm ổ có ID đó. AWS có thể hiển thị số serial dạng `vol…` liền nhau và thiết bị trong Ubuntu có tên `/dev/nvme…`. [Cách đối chiếu volume EBS với thiết bị NVMe](https://docs.aws.amazon.com/ebs/latest/userguide/identify-nvme-ebs-device.html)

```bash
lsblk -p -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS,SERIAL
read -r -p 'Đường dẫn thiết bị của ổ EBS 20 GiB: ' db_disk
lsblk -p -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS,SERIAL "$db_disk"
sudo wipefs --no-act "$db_disk"
```

Chỉ chạy lệnh tạo filesystem sau khi xác nhận đây là **ổ dữ liệu mới, đúng volume ID, không có phân vùng hoặc mount point và `wipefs` không hiện chữ ký**. Nếu ổ đã có ext4, dùng UUID hiện tại và sang bước 2.2. Nếu phát hiện phân vùng hoặc filesystem khác, dừng để xác định cấu hình hiện tại.

```bash
sudo mkfs.ext4 "$db_disk"
```

### 2.2. Mount ổ theo UUID

```bash
sudo install -d /srv/napas-db
sudo blkid -s UUID -o value "$db_disk"
sudo nano /etc/fstab
```

Thay `<UUID>` bằng UUID vừa in ra, rồi thêm dòng sau vào `/etc/fstab`. Nếu đã có dòng cho `/srv/napas-db`, kiểm tra UUID và chỉ giữ một dòng cho mount point này. Trong nano, nhấn **Ctrl+O**, **Enter**, rồi **Ctrl+X**.

```fstab
UUID=<UUID> /srv/napas-db ext4 defaults,nofail 0 2
```

```bash
sudo systemctl daemon-reload
sudo findmnt --verify && sudo mount -a
findmnt --mountpoint /srv/napas-db -o SOURCE,UUID,FSTYPE,TARGET
df -h / /srv/napas-db
```

Chỉ tiếp tục khi `findmnt` hiện `/srv/napas-db` với UUID của ổ dữ liệu. [Hướng dẫn mount EBS của AWS](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-using-volumes.html)

## 3. Clone repo DB trên EC2

```bash
git clone https://github.com/nguyenddat/napas-db.git ~/napas-db
cd ~/napas-db
```

Nếu đã clone trước đó, chạy `git pull --ff-only` trong checkout. File [postgres.yaml](postgres.yaml) là manifest dùng trực tiếp từ Git.

## 4. Triển khai PostgreSQL và chạy Alembic

```bash
bash deploy.sh
```

Script kiểm tra mount EBS và cấu hình `local-path`, cài k3s nếu cần, cài CloudNativePG và áp manifest từ Git. Cụm hiện có dùng lại Secret `napas-db-app`. Sau khi đủ ba pod sẵn sàng, script xuất CA vào `~/napas-db/napas-db-ca.crt` rồi chạy Alembic từ [thư mục database](database/README.md) ngay trong checkout DB.

Script chạy `alembic -c database/alembic.ini upgrade head` rồi kiểm tra `current --check-heads`. Khi ứng dụng có migration mới, đồng bộ các file revision và `version_locations` từ bản backend tương ứng vào repo DB, rồi chạy lại sau khi `git pull --ff-only`. [Tài liệu Alembic](https://alembic.sqlalchemy.org/en/latest/tutorial.html) · [Cài CloudNativePG](https://cloudnative-pg.io/docs/1.30/installation_upgrade/)

## 5. Xác minh cụm DB

```bash
k() { sudo k3s kubectl "$@"; }
k -n napas get cluster,pods,pvc,svc
k -n napas get endpointslice -l kubernetes.io/service-name=napas-db-external
```

Cụm cần hiện `READY=3`, ba pod phải `Running` và ba PVC phải `Bound`. Service `napas-db-external` cần có NodePort `30432` và endpoint của primary.

## 6. Kết nối máy app và chạy migration

### 6.1. Dùng public IPv4 của EC2 DB

Máy app kết nối trực tiếp đến `16.179.19.132:30432`. Security group `ec2-napas-db-sg` của máy demo đã có inbound **Custom TCP**, port **30432**, nguồn **Anywhere-IPv4 (`0.0.0.0/0`)**. Mọi IPv4 có thể thử kết nối đến cổng này. PostgreSQL yêu cầu TLS và mật khẩu. Cổng `5432` dùng trong cụm.

Nếu dựng lại instance, cấu hình rule trên cho security group của máy DB. Lấy public IPv4 hiện tại ở trang **Instance details** vì AWS có thể cấp IP khác sau khi stop/start. [Quy tắc security group](https://docs.aws.amazon.com/vpc/latest/userguide/security-group-rules.html)

### 6.2. Chép CA và lấy mật khẩu

Trên **EC2 DB**, lấy CA công khai đã được xuất khi chạy script.

```bash
cd ~/napas-db
openssl x509 -in napas-db-ca.crt -noout -fingerprint -sha256
cat napas-db-ca.crt
```

Trên **EC2 app**, mở tệp đích, dán nguyên khối PEM từ `BEGIN CERTIFICATE` đến `END CERTIFICATE`, rồi lưu.

```bash
sudo install -d -m 0755 /etc/napas
sudo nano /etc/napas/napas-db-ca.crt
openssl x509 -in /etc/napas/napas-db-ca.crt -noout -fingerprint -sha256
```

Đối chiếu fingerprint giữa hai máy. Lấy mật khẩu từ Secret trong phiên quản trị riêng trên **EC2 DB**. Không chạy lệnh bên dưới khi đang chia sẻ màn hình demo.

```bash
k -n napas get secret napas-db-app -o jsonpath='{.data.password}' | base64 -d
printf '\n'
```

### 6.3. Khai báo URL và chạy Alembic

Trên **EC2 app**, đặt biến môi trường sau qua cấu hình riêng của bản triển khai. Thay `<PASSWORD>` và `<DB_PUBLIC_IP>` bằng giá trị thực. Giữ file chứa mật khẩu ngoài Git. `hostaddr` là IP để kết nối, còn `napas-db.example.internal` là tên trong chứng chỉ được kiểm tra bởi `verify-full`. [Tham số kết nối PostgreSQL](https://www.postgresql.org/docs/18/libpq-connect.html)

```dotenv
NAPAS_DATABASE_URL=postgresql+psycopg://napas:<PASSWORD>@napas-db.example.internal:30432/napas?hostaddr=<DB_PUBLIC_IP>&sslmode=verify-full&sslrootcert=/etc/napas/napas-db-ca.crt&connect_timeout=5
```

Sau khi nạp biến, chạy các service backend theo README của repo app server. Job Alembic của app kiểm tra và đưa schema lên head tương ứng với bản app trước khi rollout. [Repo app server](https://github.com/nguyenddat/napas-app-server)

## 7. Kiểm tra failover cho demo

Từ app, ghi một bản ghi thử. Khi cả ba pod đã sẵn sàng, chạy khối lệnh sau trên **EC2 DB**.

```bash
primary=$(k -n napas get cluster napas-db -o jsonpath='{.status.currentPrimary}')
test -n "$primary" && k -n napas delete pod "$primary" --wait=false
k -n napas get cluster napas-db -w
```

Chờ `currentPrimary` đổi, sau đó dùng app để đọc bản ghi cũ và ghi bản ghi mới qua cùng địa chỉ. Bài kiểm tra mô phỏng lỗi một pod. Nếu EC2 ngừng chạy, cả ba pod cùng ngừng phục vụ.

## 8. Seed dữ liệu demo

Trên EC2 app, chạy `bash seed-settlement.sh` từ checkout repo DB để nạp 100 triệu VND cho mỗi `BANK_A` đến `BANK_E` vào sổ quyết toán mô phỏng. Script dùng API settlement và mã nạp cố định, giữ nguyên tài khoản đã có, rồi kiểm tra đối soát. Tổng nguồn ban đầu là 500 triệu VND. Giao diện NHNN đọc số dư này từ settlement.

Trên EC2 DB, sau khi Alembic đã lên head, chạy từ checkout `~/napas-db`.

```bash
bash seed-banks.sh
```

Script chạy seed gốc từ `napas-python` cho năm kho `napas_bank_a` đến `napas_bank_e`. Mỗi kho có ba tài khoản khách hàng và một tài khoản `ops`. Chạy lại giữ số dư và lịch sử. Mật khẩu PostgreSQL của các kho nằm trong thư mục trạng thái riêng trên EC2 DB.

Trên EC2 app, dùng checkout riêng của repo DB để đăng ký thành viên qua service participants. Chạy khi `participants` và `member-web` đã sẵn sàng.

```bash
git clone https://github.com/nguyenddat/napas-db.git ~/napas-db-seed
cd ~/napas-db-seed
bash seed-members.sh http://3.104.106.62:30830
```

Đổi địa chỉ theo public IPv4 hiện tại của EC2 app. Script đăng ký `BANK_A` đến `BANK_E`, nhận khóa qua đường nội bộ, xác nhận sở hữu rồi kích hoạt. Hồ sơ đã `ACTIVE` được giữ nguyên khi chạy lại. Khóa demo lưu ngoài Git trong `~/.local/state/napas-seed/keys`. Dùng tài khoản mẫu này với dữ liệu giả vì cổng thành viên demo chạy HTTP.
