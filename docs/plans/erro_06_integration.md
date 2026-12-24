# Tích hợp Erro 06

## Phạm vi

Dùng một file `erro_06.btw` theo PD027504 Rev A cho bốn mã hàng `0001H`, `0002H`, `0003H`, `0005H`. Dữ liệu sản phẩm lấy từ bốn file gốc. Số lượng thùng lần lượt là 1000, 190, 50, 20. Định danh thùng theo Product và Carton ID. Mỗi Product có bộ đếm riêng bắt đầu từ `0001`, reset đầu năm và dùng ngày in lần đầu cho cả `Date` và phần `YMD`. Bộ đếm độc lập với Erro 04.

## Trình tự TDD

1. **Đóng cân và xem số tiếp theo.** Qua API, kiểm tra hai Product cùng tiền tố có thể cấp cùng Carton ID, mỗi bộ đếm tự tăng và reset đầu năm. Kiểm tra API xem trước và BTXML cùng dùng một quy tắc. Tái sử dụng bảng mã ngày và bảng ký tự đang có, khóa theo Product khi cấp số thật. Kiểm tra BTXML có SKU, UPC, Supplier PN, mô tả, Rev, Qty, PO, Date và Carton ID.
2. **Danh mục và công lệnh.** Tạo bốn Product cùng một mẫu. Ưu tiên các cặp Factory P/N và `WADL01` đã xác minh ở bảng dưới. Với Factory P/N dùng chung, thiếu `WADL01` hoặc mã hàng khách ngoài cặp đã chốt phải báo lỗi. Test qua API bằng các phản hồi ShopFloorDW giả lập. Admin nhập cân mục tiêu và dung sai thực tế của trạm.
3. **Admin, lịch sử và in lại.** Kiểm tra Admin tạo số thủ công trong dải hợp lệ ở đúng Product và năm. Bảo đảm tra cứu, đếm số lượt in và in lại không gộp hai Product có cùng Carton ID. In lại giữ Carton ID và ngày gốc.
4. **Print Agent và mẫu chung.** Chuẩn hóa bản sao của một mẫu gốc, kiểm tra khoảng trắng mã vạch và dữ liệu của cả bốn SKU. Qua API Print Agent, kiểm tra dữ liệu động đi vào đúng đối tượng và thiếu trường bắt buộc làm lệnh in thất bại. Xuất ảnh hoặc PDF bằng BarTender rồi đối chiếu. Trạm cần in thử trên máy thực tế và quét lại các mã vạch.
5. **Giao diện và hồi quy.** Đăng ký mẫu và đường dẫn chuẩn, thêm vào cấu hình Product, màn hình đóng cân, xem trước, Admin và danh sách mẫu Print Agent. Chạy các nhóm test liên quan và build frontend. Đối chiếu Erro 01–05 và UI sau thay đổi lịch sử.

## Cặp Factory P/N và mã hàng khách đã xác minh trong ShopFloorDW

| WADL01 | WALITM |
|---|---|
| `2M21-00508-0001H` | `1LAE0091C2U011MAA` |
| `2M21-00508-0002H` | `1LAX0091C2U006MAAP` |
| `2M21-00508-0003H` | `1LA90091C2U003NME`, `1LA90091C2U003NMES`, `1LAX0091C2U006MAAP` |
| `2M21-00508-0005H` | `1LAE0091C2U012MAA` |

## Đưa vào trạm

Trong BarTender, gắn các **Named Data Sources** `UPC`, `SKU`, `CartonID`, `SupplierPN`, `PO`, `Date`, `QTY`, `Rev` và `SKUDescription`. Với trường có cả mã vạch và dòng chữ, gắn cùng nguồn dữ liệu vào cả hai đối tượng. Đặt các tiền tố hiển thị như `UPC:` và `Carton ID:` riêng trên tem để barcode chỉ chứa giá trị. Print Agent dùng `SetNamedSubStringValue` và trả lỗi nếu tên nguồn bắt buộc còn thiếu.

1. Cập nhật backend, frontend và Print Agent cùng đợt. Cài Print Agent đã hỗ trợ Erro 06 trước khi đặt file tem vào thư mục trạm. Đặt `templates/erro/erro_06.btw` vào `localTemplateDir` của trạm, mặc định `D:\PAT\Templates`. Với luồng in tập trung qua COM Windows, đặt cùng file tại thư mục mẫu máy in trung tâm.
2. Trong Admin, chọn bốn Product có mẫu Erro 06, nhập cân mục tiêu và giới hạn min/max theo kg. API đóng cân và Admin Carton chặn cấp số nếu thiếu PO hoặc khoảng cân hợp lệ.
3. Quét công lệnh của từng mã hàng và đối chiếu Product, PO, Qty và preview. In thử và quét đủ bảy mã vạch với đúng máy in và giấy 77 × 102 mm tại trạm. Bản raster 203 dpi từ PDF chưa đọc ổn định, nên cần kiểm tra trực tiếp nếu trạm dùng máy 203 dpi.
4. Tra Lịch sử theo mã hàng và Carton ID khi Carton ID xuất hiện trên nhiều Product. In lại từ đúng bản ghi trong Lịch sử để dùng dữ liệu của lần in gốc.
