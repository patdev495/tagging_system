# Kế hoạch sửa kiểm tra dữ liệu tem Erro 06

## Mục tiêu

Trạm Erro 06 yêu cầu PO Number ngay khi xác nhận Job Order. Label Print Preview, nút in và phím F9 dùng cùng kết quả kiểm tra dữ liệu. Backend kiểm tra các đầu vào bắt buộc trước khi cấp Carton SN cho cả đóng qua cân và Admin Carton Creation. Reprint tiếp tục dùng snapshot BTXML đã lưu cho Carton gốc.

Giữ phạm vi ở Erro 06. Duy trì hợp đồng đóng qua cân của ADR-0011, quyền Reprint của ADR-0010 và cách ghi nhận Admin Carton Creation của ADR-0013. Mốc cấp số và ngày in lấy theo Local Server Time như ADR-0002. Phát hành đợt sửa giao diện độc lập với đợt đồng bộ backend và Print Agent.

## Đợt 1 · Sửa luồng tại trạm

1. Bổ sung test hồi quy trong `ErroProductCardStep.spec.ts`. Với Product `erro_06`, PO rỗng hoặc toàn khoảng trắng phải giữ màn hình ở bước xác nhận và không phát sự kiện `confirm`. PO hợp lệ được cắt khoảng trắng ở đầu và cuối trước khi phát sự kiện. Giữ test cho mẫu có PO tùy chọn trong luồng xác nhận hiện tại.
2. Sửa `ErroProductCardStep.vue` để Erro 06 hiển thị PO bắt buộc và dùng cơ chế kiểm tra lúc submit hiện có. Hiển thị hướng dẫn ngay tại trường PO, giữ nguyên dữ liệu đã nhập và đưa focus vào PO khi xác nhận sai. Xác minh cả nút xác nhận và Enter.
3. Đưa kiểm tra dữ liệu tem Erro 06 ra khỏi phần render trong `ErroLabelPrintPreview.vue` thành một module nhỏ theo phạm vi Erro 06. Module xét PO, metadata Product và cấu hình Weight Tolerance. Tách thông báo thiếu dữ liệu khỏi thao tác hiển thị, rồi dùng cùng kết quả cho Label Print Preview và luồng in. Các kiểm tra này dùng dữ liệu từ Product và Production Run, còn ngày in và Carton SN thật do backend cấp.
4. Tại `ErroPackingPage.vue` và `useWeighAndPrint.ts`, cho nút in và F9 đi qua cùng bước kiểm tra trước khi gọi backend với Erro 06. Khi thiếu PO, mở hộp thoại sửa PO. Khi thiếu metadata hoặc cấu hình cân, báo trường phải sửa. Khi cân chưa ổn định hoặc Weight Reading nằm ngoài dải, dùng cảnh báo cân hiện có. Giữ kiểm tra mẫu tem theo chế độ in đang dùng.

**Nghiệm thu đợt 1.** Job Order Erro 06 thiếu PO dừng ở bước xác nhận. PO hợp lệ mở bước cân. Với cùng một trạng thái bất hợp lệ, bấm In và nhấn F9 đều chặn gọi đóng Carton và Print Agent. Khi đủ điều kiện, cả hai thao tác đi qua luồng hiện tại. Kiểm tra riêng trường hợp bấm lặp trong lúc đang in.

## Đợt 2 · Kiểm tra tem trước khi cấp Carton SN

1. Mở rộng kiểm tra Erro 06 đang được dùng chung trong `backend_v2/src/features/carton/service.py`. Kiểm tra PO đã chuẩn hóa, `0 ≤ min_weight ≤ max_weight` với hai giá trị hữu hạn, số lượng chuẩn dương và các trường Product mà BarTender yêu cầu gồm UPC, mã Product, Supplier P/N, Revision và mô tả. Dùng quy tắc metadata hiện có trong `product/schemas.py` nơi có thể dùng lại. Giữ kiểm tra Weight Reading so với Weight Tolerance của từng yêu cầu.
2. Gọi bước kiểm tra từ `weigh_pack_carton` và `create_admin_erro_carton` trước khi lập kế hoạch cấp số, tạo bản ghi hoặc dựng BTXML. Trả lỗi đầu vào qua cơ chế lỗi hiện có để trạm hoặc Admin biết cần nhập PO hay sửa Product. Kiểm tra Admin Carton Creation có hiển thị đúng lỗi từ backend.
3. Đối chiếu BTXML tạo bởi `print/domain.py` và `print/service.py` với chín Named Data Sources mà `erro_06.btw` sử dụng: `UPC`, `SKU`, `CartonID`, `SupplierPN`, `PO`, `Date`, `QTY`, `Rev`, `SKUDescription`. Lấy `CartonID` và `Date` từ lần cấp số thật. Kiểm thử việc escape ký tự XML và phân biệt `QTY` của Erro 06 với `Qty` của Erro 04.
4. Kiểm thử cùng bộ dữ liệu BTXML ở backend và Print Agent. Giữ cách đọc snapshot cũ dùng `Qty`, ưu tiên `QTY` khi cả hai khóa có mặt và giữ thông báo lỗi cho trường bắt buộc thiếu. Dùng kiểm thử đối chiếu để bảo vệ hai implementation đang đóng gói độc lập. Chỉ gộp mã Python sau khi kiểm tra thành công cả EXE backend và `NY_Print_Agent.exe` với phương án dùng chung. Việc này có thể đi thành thay đổi riêng sau bản sửa nghiệp vụ.
5. Kiểm thử Reprint bằng snapshot BTXML đã lưu. Tạo Carton, thay đổi metadata Product trong danh mục, rồi in lại từ Carton cũ bằng quyền Admin. Đối chiếu Carton ID, Date, PO, số lượng và metadata tem với snapshot gốc. Nếu chọn máy in khác, kiểm tra chỉ cấu hình máy in thay đổi trong snapshot gửi đi.

**Nghiệm thu đợt 2.** Cả hai luồng tạo Carton trả lỗi đầu vào khi thiếu dữ liệu bắt buộc. Sau lần gọi bị từ chối, Carton SN tiếp theo vẫn có cùng giá trị và số bản ghi Carton gốc không tăng. Dữ liệu hợp lệ sinh đủ nguồn in. Snapshot cũ dùng `Qty` vẫn in được. Admin Reprint giữ dữ liệu của lần in đầu.

## Kiểm thử và phát hành

| Nơi kiểm tra | Ca cần bổ sung hoặc chạy lại |
| --- | --- |
| Frontend · Vitest | Erro 06 với PO rỗng, khoảng trắng, PO hợp lệ và xác nhận bằng Enter. So sánh nút in với F9 khi thiếu PO, metadata, Weight Tolerance hoặc khi sẵn sàng in. Chạy các ca hiện có cho Erro 01–05. |
| Backend · pytest | `test_erro_06_api.py`, `test_admin_carton_creation.py`, `test_erro_reprint.py`, `test_erro_04_weigh_pack.py`. Bổ sung ca Erro 06 cho cả hai luồng tạo Carton và xác nhận lỗi không làm tăng bộ đếm. |
| Print Agent · pytest | `test_erro_06_print.py`. Đối chiếu BTXML mới, snapshot cũ dùng `Qty`, thiếu trường bắt buộc và tên Named Data Source chính xác. |
| Build | Chạy Vitest và build frontend. Nếu đợt 2 sửa mã dùng ở cả hai môi trường, dựng và kiểm tra hai EXE trong thư mục build riêng. |
| Trạm thử | Qua luồng Job Order → xác nhận PO → cân → in một Carton thử theo cấu hình trạm. Đối chiếu PO, Carton ID, Date và QTY trên tem. Kiểm tra qua Print Agent và kiểm tra in tập trung nếu trạm sử dụng chế độ đó. |

Phát hành giao diện sau khi đạt nghiệm thu đợt 1. Trước đợt 2, đối chiếu cấu hình của bốn Product Erro 06 với chín nguồn in để phát hiện dữ liệu lịch sử mà việc kiểm tra sớm sẽ từ chối. Kiểm tra tương thích với phiên bản Print Agent đang chạy trước khi cập nhật trạm. Nếu cần quay lui, dùng bản frontend hoặc backend trước đợt phát hành tương ứng. Hai đợt dùng dữ liệu và mẫu tem hiện có.

## Mã nguồn đối chiếu

- [Xác nhận Job Order](../../frontend_v2/src/features/packing/weight_scale/components/ErroProductCardStep.vue) và [điều phối trạm](../../frontend_v2/src/views/ErroPackingPage.vue).
- [Label Print Preview](../../frontend_v2/src/features/packing/weight_scale/components/ErroLabelPrintPreview.vue#L131) và [đóng qua cân](../../frontend_v2/src/features/packing/weight_scale/composables/useWeighAndPrint.ts#L96).
- [Kiểm tra trước khi tạo Carton](../../backend_v2/src/features/carton/service.py#L31) và [dữ liệu BTXML khi Reprint](../../backend_v2/src/features/print/service.py#L116).
- [Named Data Sources ở backend](../../backend_v2/src/features/print/erro_06_label.py) và [Named Data Sources ở Print Agent](../../print_agent_v2/erro_06_label.py).
- [Kế hoạch tích hợp Erro 06](erro_06_integration.md) và [ADR-0011](../adr/0011-erro-job-order-resolution-and-weigh-pack-workflow.md).
