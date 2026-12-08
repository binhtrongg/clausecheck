# So sánh truy xuất trên tập dev

## dense (câu gốc)

| Nhóm | recall@5 / hit@5 | recall@10 / hit@10 | recall@20 / hit@20 | recall@50 / hit@50 |
|---|---|---|---|---|
| A | 0.398 / 0.889 | 0.435 / 0.889 | 0.639 / 0.889 | 0.861 / 1.000 |
| B | 0.806 / 1.000 | 0.861 / 1.000 | 0.861 / 1.000 | 1.000 / 1.000 |
| C | 0.389 / 0.667 | 0.500 / 0.667 | 0.500 / 0.667 | 0.667 / 1.000 |
| D | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| E | 0.750 / 1.000 | 0.750 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| all | 0.595 / 0.909 | 0.640 / 0.909 | 0.746 / 0.909 | 0.898 / 1.000 |

## rewrite_mode = rewrite

| Nhóm | recall@5 / hit@5 | recall@10 / hit@10 | recall@20 / hit@20 | recall@50 / hit@50 |
|---|---|---|---|---|
| A | 0.398 / 0.778 | 0.500 / 0.889 | 0.685 / 0.889 | 0.944 / 1.000 |
| B | 0.861 / 1.000 | 0.861 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| C | 0.556 / 1.000 | 0.556 / 1.000 | 0.667 / 1.000 | 0.722 / 1.000 |
| D | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| E | 0.750 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| all | 0.633 / 0.909 | 0.697 / 0.955 | 0.826 / 0.955 | 0.939 / 1.000 |

| k | Tốt lên | Giữ nguyên | Tệ đi | Câu tệ đi |
|---|---|---|---|---|
| 5 | 4 | 17 | 1 | q060 |
| 10 | 4 | 18 | 0 | không có |
| 20 | 6 | 14 | 2 | q034, q061 |
| 50 | 3 | 18 | 1 | q306 |

## rewrite_mode = combined

| Nhóm | recall@5 / hit@5 | recall@10 / hit@10 | recall@20 / hit@20 | recall@50 / hit@50 |
|---|---|---|---|---|
| A | 0.398 / 0.778 | 0.537 / 0.889 | 0.667 / 0.889 | 0.917 / 1.000 |
| B | 0.861 / 1.000 | 0.861 / 1.000 | 0.861 / 1.000 | 1.000 / 1.000 |
| C | 0.500 / 1.000 | 0.500 / 1.000 | 0.722 / 1.000 | 0.722 / 1.000 |
| D | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| E | 0.750 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| all | 0.625 / 0.909 | 0.705 / 0.955 | 0.788 / 0.955 | 0.928 / 1.000 |

| k | Tốt lên | Giữ nguyên | Tệ đi | Câu tệ đi |
|---|---|---|---|---|
| 5 | 4 | 17 | 1 | q060 |
| 10 | 5 | 16 | 1 | q306 |
| 20 | 3 | 18 | 1 | q034 |
| 50 | 3 | 17 | 2 | q034, q306 |

## Từng câu

### q018 (E), recall@5: n/a → n/a → n/a

- Gốc: Tôi làm ở công ty cũ hai tháng không có hợp đồng và bị khấu trừ 10% thu nhập. Sau đó chuyển sang công ty mới có mã số thuế, vậy khoản thuế đã bị khấu trừ trước đó có được hoàn lại không?
- Viết lại: Người lao động làm việc tại công ty cũ 02 tháng không giao kết hợp đồng lao động và bị khấu trừ 10% thu nhập; sau đó chuyển sang làm việc tại công ty mới có mã số thuế; khoản thuế thu nhập cá nhân đã bị khấu trừ trước đó có được hoàn lại không?

### q021 (A), recall@5: 0.50 → 0.50 → 0.50

- Gốc: Ngày nào em cũng về trễ 2-3 tiếng, công ty không có chủ trương OT nên nhân viên cũng không đăng ký tăng ca, nhưng hệ thống vẫn có giờ vào ra. Vậy công ty có vi phạm luật lao động không hay người lao động tự ở lại làm thì tự chịu?
- Viết lại: Người lao động hằng ngày ở lại làm việc thêm 2-3 giờ; người sử dụng lao động không có chủ trương làm thêm giờ nên người lao động không đăng ký làm thêm giờ, nhưng hệ thống chấm công vẫn ghi nhận thời gian vào ra thì người sử dụng lao động có vi phạm pháp luật về lao động không, hay được xác định là người lao động tự nguyện ở lại làm việc và tự chịu trách nhiệm?

### q027 (A), recall@5: 0.33 → 0.67 → 0.67

- Gốc: Công ty liên tục lập biên bản vì cho rằng mình không hoàn thành công việc và không nghe theo sắp xếp của cấp trên. Nếu họ lấy lý do này để sa thải thì có đúng luật không?
- Viết lại: Người sử dụng lao động liên tục lập biên bản với lý do người lao động không hoàn thành công việc và không chấp hành sự phân công, sắp xếp công việc của cấp trên; nếu người sử dụng lao động lấy lý do này để xử lý kỷ luật sa thải người lao động thì có phù hợp với pháp luật lao động không?

### q028 (A), recall@5: 0.25 → 0.25 → 0.25

- Gốc: Em chưa ký hợp đồng chính thức nhưng công ty đã cho em làm nhân viên chính thức. Em báo trước 7-10 ngày để nghỉ thì HR nói phải báo trước 30 ngày. Nếu em không thể chờ đủ 30 ngày thì có bị yêu cầu bồi thường không?
- Viết lại: Người lao động chưa giao kết hợp đồng lao động chính thức nhưng đã được công ty cho làm việc như nhân viên chính thức; người lao động báo trước 7 đến 10 ngày để chấm dứt quan hệ lao động, bộ phận nhân sự yêu cầu phải báo trước 30 ngày; trường hợp không thể chờ đủ 30 ngày thì có bị yêu cầu bồi thường do vi phạm thời hạn báo trước không?

### q031 (A), recall@5: 0.50 → 0.50 → 0.50

- Gốc: Em làm ở công ty được 8 tháng, ký hợp đồng 1 năm nhưng công ty gặp khó khăn tài chính nên hai bên thống nhất kết thúc hợp đồng trước hạn. Công ty đã báo trước 1 tháng, vậy em có được nhận trợ cấp thôi việc không?
- Viết lại: Người lao động làm việc tại công ty được 08 tháng, giao kết hợp đồng lao động xác định thời hạn 01 năm, nhưng người sử dụng lao động gặp khó khăn về tài chính nên hai bên thống nhất chấm dứt hợp đồng lao động trước thời hạn; người sử dụng lao động đã báo trước 01 tháng; người lao động có được hưởng trợ cấp thôi việc không?

### q034 (A), recall@5: 0.50 → 0.50 → 0.50

- Gốc: Công ty trả lương thành 2 đợt nhưng không đúng ngày đã thông báo, nhiều lần chậm 3-5 ngày và có tháng chỉ thanh toán một phần lương. Người lao động có quyền yêu cầu công ty trả đủ và đúng hạn như thế nào?
- Viết lại: Người lao động có quyền yêu cầu người sử dụng lao động trả đủ tiền lương và đúng thời hạn đã thông báo như thế nào khi người sử dụng lao động trả lương thành hai đợt, nhiều lần chậm 3-5 ngày và có tháng chỉ thanh toán một phần tiền lương?

### q036 (A), recall@5: 0.00 → 0.00 → 0.00

- Gốc: em làm intern từ đầu mà nghỉ xong cty còn nợ mấy tháng lương, ko có hđlđ hay bảo hiểm gì hết, giờ muốn đòi lại tiền thì có kiện đc ko hay coi như mất trắng vậy mn?
- Viết lại: Người lao động làm thực tập sinh từ khi bắt đầu làm việc, khi nghỉ việc mà người sử dụng lao động còn nợ tiền lương của nhiều tháng, không có hợp đồng lao động và không tham gia bảo hiểm xã hội thì có quyền khởi kiện yêu cầu thanh toán tiền lương hay không?

### q040 (E), recall@5: n/a → n/a → n/a

- Gốc: Em dự định trích khoảng 1 triệu đồng mỗi tháng để tham gia BHXH tự nguyện. Với thu nhập hiện tại chưa đến 10 triệu đồng/tháng, em có nên tham gia để sau này có lương hưu hay nên gửi tiết kiệm?
- Viết lại: Người lao động có thu nhập chưa đến 10 triệu đồng/tháng, dự định trích khoảng 1 triệu đồng/tháng để tham gia bảo hiểm xã hội tự nguyện, cần xem xét lựa chọn giữa tham gia bảo hiểm xã hội tự nguyện để hưởng lương hưu sau này và gửi tiết kiệm như thế nào?

### q042 (E), recall@5: 1.00 → 1.00 → 1.00

- Gốc: Em đã nghỉ công ty cũ và chuyển sang công ty mới được khoảng 2 tháng, nhưng trên VssID chỉ thấy quá trình đóng ở công ty mới. Tra cứu dịch vụ công thì sổ BHXH cũ chưa được chốt; em nên liên hệ công ty cũ hay làm thủ tục gì tiếp theo?
- Viết lại: Người lao động đã chấm dứt hợp đồng lao động với người sử dụng lao động cũ và giao kết hợp đồng lao động với người sử dụng lao động mới được khoảng 02 tháng, nhưng trên VssID chỉ thể hiện quá trình đóng bảo hiểm xã hội tại người sử dụng lao động mới; tra cứu dịch vụ công cho thấy sổ bảo hiểm xã hội tại người sử dụng lao động cũ chưa được chốt; người lao động nên liên hệ người sử dụng lao động cũ hay thực hiện thủ tục gì tiếp theo?

### q056 (A), recall@5: 0.50 → 0.50 → 0.50

- Gốc: Công ty thông báo chuyển em sang làm công việc cơ sở vật chất và dự kiến giảm lương vì cho rằng em không hoàn thành công việc hiện tại. Em có quyền từ chối quyết định điều chuyển và yêu cầu công ty giữ nguyên mức lương không?
- Viết lại: Người sử dụng lao động thông báo điều chuyển người lao động sang làm công việc cơ sở vật chất và dự kiến giảm tiền lương với lý do người lao động không hoàn thành công việc hiện tại thì người lao động có quyền từ chối quyết định điều chuyển và yêu cầu người sử dụng lao động giữ nguyên mức lương hay không?

### q060 (A), recall@5: 0.33 → 0.00 → 0.00

- Gốc: Công ty đang khó khăn, không có dự án nên yêu cầu nhân viên nghỉ không lương cho đến khi có việc trở lại. Người lao động có phải chấp nhận yêu cầu này không nếu công ty vẫn muốn giữ hợp đồng ba năm?
- Viết lại: Người sử dụng lao động gặp khó khăn, không có dự án nên yêu cầu người lao động nghỉ không hưởng tiền lương cho đến khi có việc làm trở lại; người lao động có bắt buộc phải chấp nhận yêu cầu này không nếu người sử dụng lao động vẫn muốn duy trì hợp đồng lao động xác định thời hạn 03 năm?

### q061 (A), recall@5: 0.67 → 0.67 → 0.67

- Gốc: Em nộp đơn nghỉ rồi, muốn dùng hết 12 ngày phép sau đó nghỉ không lương luôn vì công việc ít, gần như không có gì để bàn giao. Có làm được vậy không nhỉ?
- Viết lại: Người lao động đã nộp đơn xin nghỉ việc, có được sử dụng hết 12 ngày nghỉ hằng năm sau đó tiếp tục nghỉ không hưởng lương do khối lượng công việc ít, gần như không có nội dung bàn giao công việc hay không?

### q121 (E), recall@5: 0.50 → 0.50 → 0.50

- Gốc: Nghị định 337/2025/NĐ-CP về hợp đồng lao động điện tử có phải là quy định khiến người làm freelancer trong nước cũng bắt buộc phải ký hợp đồng lao động điện tử không? Nếu nghị định có hiệu lực từ 01/01/2026 nhưng việc triển khai nền tảng là từ 01/07/2026 thì hai mốc này khác nhau thế nào?
- Viết lại: Quy định về hợp đồng lao động điện tử có làm phát sinh nghĩa vụ bắt buộc giao kết hợp đồng lao động điện tử đối với người lao động làm việc tự do tại Việt Nam không; thời điểm có hiệu lực từ ngày 01/01/2026 và thời điểm triển khai nền tảng từ ngày 01/07/2026 khác nhau như thế nào?

### q133 (E), recall@5: n/a → n/a → n/a

- Gốc: Vợ em sinh con hơn một tháng, gia đình đã nộp hồ sơ hưởng chế độ thai sản khoảng một tháng nhưng chưa nhận được tiền. Tiền trợ cấp sẽ chuyển qua công ty rồi công ty chuyển lại cho người lao động hay được cơ quan BHXH chuyển thẳng vào tài khoản?
- Viết lại: Vợ tôi đã sinh con hơn một tháng, gia đình đã nộp hồ sơ hưởng chế độ thai sản khoảng một tháng nhưng chưa nhận được trợ cấp thai sản; trợ cấp thai sản được chuyển qua người sử dụng lao động rồi người sử dụng lao động chuyển lại cho người lao động hay được cơ quan bảo hiểm xã hội chuyển trực tiếp vào tài khoản của người lao động?

### q136 (E), recall@5: n/a → n/a → n/a

- Gốc: Em thấy mỗi tháng người lao động phải đóng đoàn phí công đoàn, nhưng khi tham gia hoạt động lại có khoản hỗ trợ hoặc quà tặng cao hơn số tiền đã đóng. Nguồn tiền này được hình thành và phân bổ như thế nào?
- Viết lại: Người lao động hằng tháng đóng đoàn phí công đoàn; khi tham gia hoạt động công đoàn lại được hưởng khoản hỗ trợ hoặc quà tặng có giá trị cao hơn số đoàn phí đã đóng. Nguồn hình thành và việc phân bổ nguồn tài chính công đoàn để chi trả các khoản hỗ trợ, quà tặng này được quy định như thế nào?

### q201 (B), recall@5: 0.50 → 0.50 → 0.50

- Gốc: Em làm ở công ty 8 năm, 3 năm đầu công ty chưa đóng bảo hiểm thất nghiệp cho em, 5 năm sau đóng đầy đủ. Lương bình quân 6 tháng gần nhất của em là 15 triệu đồng. Hai bên thỏa thuận chấm dứt hợp đồng lao động, vậy công ty phải trả em trợ cấp thôi việc bao nhiêu?
- Viết lại: Người lao động làm việc tại công ty 08 năm, trong đó 03 năm đầu người sử dụng lao động chưa đóng bảo hiểm thất nghiệp cho người lao động và 05 năm sau đã đóng đầy đủ; tiền lương bình quân 06 tháng liền kề trước khi chấm dứt hợp đồng lao động là 15 triệu đồng; hai bên thỏa thuận chấm dứt hợp đồng lao động. Xác định mức trợ cấp thôi việc người sử dụng lao động phải trả cho người lao động.

### q202 (B), recall@5: 0.33 → 0.67 → 0.67

- Gốc: Công ty em thay đổi cơ cấu nên cắt giảm vị trí của em. Em làm 10 năm, trong đó 9 năm đã đóng bảo hiểm thất nghiệp. Lương bình quân 6 tháng gần nhất là 12 triệu đồng. Em được trợ cấp mất việc bao nhiêu?
- Viết lại: Người lao động bị người sử dụng lao động chấm dứt hợp đồng lao động do thay đổi cơ cấu, công nghệ hoặc vì lý do kinh tế dẫn đến cắt giảm vị trí việc làm; thời gian làm việc là 10 năm, trong đó 9 năm đã đóng bảo hiểm thất nghiệp; tiền lương bình quân 06 tháng liền kề trước khi chấm dứt hợp đồng lao động là 12 triệu đồng; mức trợ cấp mất việc làm được tính như thế nào?

### q203 (B), recall@5: 1.00 → 1.00 → 1.00

- Gốc: Lương em 12 triệu đồng/tháng. Công ty quy định tiền lương mỗi giờ bằng lương tháng chia 26 ngày rồi chia 8 giờ. Thứ Ba tuần này em làm thêm 3 tiếng ban ngày, từ 17h30 đến 20h30. Tiền làm thêm giờ tối thiểu em được nhận là bao nhiêu?
- Viết lại: Mức lương tháng 12.000.000 đồng; quy định của công ty về tiền lương giờ bằng tiền lương tháng chia 26 ngày chia 8 giờ; người lao động làm thêm giờ 03 giờ vào ban ngày từ 17 giờ 30 phút đến 20 giờ 30 phút vào Thứ Ba tuần này; mức tiền lương làm thêm giờ tối thiểu được nhận là bao nhiêu?

### q205 (B), recall@5: 1.00 → 1.00 → 1.00

- Gốc: Em làm công việc bình thường ở một công ty được 11 năm. Năm nay số ngày phép năm của em là bao nhiêu?
- Viết lại: Người lao động làm công việc bình thường tại một công ty với thời gian làm việc 11 năm thì năm nay được bao nhiêu ngày nghỉ hằng năm?

### q207 (B), recall@5: 1.00 → 1.00 → 1.00

- Gốc: Lương chính thức của vị trí em ứng tuyển là 18 triệu đồng. Công ty đề nghị lương thử việc 14 triệu đồng. Như vậy có hợp lệ không, mức thấp nhất công ty được trả là bao nhiêu?
- Viết lại: Mức lương theo công việc của vị trí người lao động ứng tuyển là 18 triệu đồng; người sử dụng lao động đề nghị mức lương trong thời gian thử việc là 14 triệu đồng. Việc trả mức lương thử việc này có phù hợp với quy định của pháp luật lao động không và mức lương thấp nhất mà người sử dụng lao động được trả trong thời gian thử việc là bao nhiêu?

### q210 (B), recall@5: 1.00 → 1.00 → 1.00

- Gốc: Tháng này em đã làm thêm 36 giờ rồi. Công ty bảo vẫn còn làm thêm thêm 10 giờ nữa được. Như vậy có đúng không, một tháng em được làm thêm tối đa bao nhiêu giờ?
- Viết lại: Người lao động đã làm thêm giờ 36 giờ trong tháng, người sử dụng lao động thông báo vẫn có thể làm thêm giờ 10 giờ nữa thì có đúng quy định pháp luật lao động về giới hạn giờ làm thêm trong tháng không và một tháng người lao động được làm thêm giờ tối đa bao nhiêu giờ?

### q213 (D), recall@5: 1.00 → 1.00 → 1.00

- Gốc: Năm 2027 người lao động được nghỉ bao nhiêu ngày lễ, Tết hưởng nguyên lương?
- Viết lại: Năm 2027, người lao động được nghỉ bao nhiêu ngày nghỉ lễ, Tết và hưởng nguyên lương theo quy định của pháp luật lao động?

### q215 (D), recall@5: 1.00 → 1.00 → 1.00

- Gốc: Công ty em muốn kinh doanh cho thuê lại lao động. Hiện nay có cần xin giấy phép không, và nghe nói sắp tới quy định này đổi, đổi thế nào, từ khi nào?
- Viết lại: Doanh nghiệp hoạt động cho thuê lại lao động hiện nay có phải xin giấy phép hoạt động cho thuê lại lao động không; quy định về giấy phép hoạt động cho thuê lại lao động sắp tới được sửa đổi như thế nào và từ thời điểm nào?

### q305 (C), recall@5: 1.00 → 1.00 → 1.00

- Gốc: Trong hợp đồng của em (đính kèm) có một điều khoản ghi nếu nghỉ trước 36 tháng thì phải trả 50 triệu tiền đào tạo, ngoài ra không có hợp đồng đào tạo hay chi tiết khóa học nào. Nếu em nghỉ thì công ty đòi số tiền này có đúng không?
- Viết lại: Thỏa thuận trong hợp đồng lao động về cam kết làm việc 36 tháng sau đào tạo và hoàn trả 50 triệu đồng chi phí đào tạo khi người lao động đơn phương chấm dứt hợp đồng lao động trước thời hạn, trong khi không có hợp đồng đào tạo nghề và không có tài liệu chi tiết khóa học: người sử dụng lao động yêu cầu hoàn trả chi phí đào tạo có đúng pháp luật lao động không?

### q306 (C), recall@5: 0.17 → 0.50 → 0.33

- Gốc: Em đã gửi email xin nghỉ và nhận được phản hồi của phòng nhân sự (đính kèm). Hợp đồng của em là không xác định thời hạn. Em báo trước 15 ngày như vậy có hợp lệ không, và công ty đòi bồi thường rồi giữ lương tháng cuối thì có đúng không?
- Viết lại: Người lao động làm việc theo hợp đồng lao động không xác định thời hạn đã gửi văn bản thông báo xin nghỉ việc và nhận được phản hồi của phòng nhân sự (đính kèm), báo trước 15 ngày thì việc đơn phương chấm dứt hợp đồng lao động có đúng quy định pháp luật không; công ty yêu cầu bồi thường và giữ lương tháng cuối có đúng quy định pháp luật không?

### q307 (C), recall@5: 0.00 → 0.17 → 0.17

- Gốc: e gui mail xin nghi nhu file dinh kem r, ben hr bao k hop le va doi den bu, vay co dung k ad
- Viết lại: Người lao động gửi thư điện tử xin nghỉ phép kèm tệp đính kèm, bộ phận nhân sự cho rằng không hợp lệ và yêu cầu bồi thường thì có đúng quy định pháp luật lao động không?
