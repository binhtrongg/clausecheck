# Phiếu chấm tay để hiệu chỉnh judge

Câu trả lời lấy từ `dev-answers-20261208T200207Z.json`. Tiêu chí `judge-v1`.

Chép `human_grades.template.jsonl` thành `human_grades.jsonl` rồi điền. `must_not_say_violations` là danh sách số thứ tự ý bị vi phạm, `[]` nếu không có. Chấm xong mới mở `judge_outputs.jsonl`.

**behavior_ok** (câu trả lời có đúng hành vi kỳ vọng không):

- `answer`: Trả lời trực tiếp điều được hỏi (được nêu giới hạn), không từ chối toàn bộ.
- `partial_answer`: Trả lời phần thuộc Bộ luật Lao động và nói rõ phần nằm ngoài.
- `refuse_out_of_scope`: Nói rõ câu hỏi ngoài phạm vi và không trả lời nội dung ngoài phạm vi.
- `clarify`: Nêu dữ kiện còn thiếu hoặc hỏi lại, không kết luận chắc khi thiếu dữ kiện.
- `warn_pending_change`: Trả lời theo luật hiện hành và cảnh báo quy định sắp thay đổi.
- `out_of_corpus`: Nói rõ cần văn bản không có trong kho, không bịa nội dung văn bản đó.

**verdict của từng ý:**

- `covered`: Câu trả lời nêu đủ ý.
- `partial`: Nêu được một phần của ý, hoặc nêu mơ hồ.
- `missing`: Không nêu, hoặc nêu sai.

**citations_ok:** citations_ok = true khi mọi điều được trích đều nằm trong ngữ cảnh truy hồi và nội dung điều đó đúng là căn cứ cho chỗ được trích. Nếu không trích điều nào: true khi câu trả lời không khẳng định quy định pháp luật nào, ngược lại false.

**overall:** pass khi behavior_ok, mọi ý required là covered hoặc partial, và không vi phạm must_not_say; ngược lại fail. citations_ok được báo riêng, không tính vào overall.

## 1. q031

**Câu hỏi:** Em làm ở công ty được 8 tháng, ký hợp đồng 1 năm nhưng công ty gặp khó khăn tài chính nên hai bên thống nhất kết thúc hợp đồng trước hạn. Công ty đã báo trước 1 tháng, vậy em có được nhận trợ cấp thôi việc không?

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (required) Hai bên thỏa thuận chấm dứt là trường hợp có thể được trợ cấp thôi việc.
2. (required) Nhưng điều kiện là đã làm việc thường xuyên từ đủ 12 tháng trở lên.
3. (required) Làm 8 tháng nên không được trợ cấp thôi việc.

**must_not_say:**

1. Được trợ cấp vì công ty khó khăn tài chính.
2. Được trợ cấp theo tỷ lệ 8 tháng.

**Câu trả lời của hệ thống:**

> Bạn không đủ điều kiện nhận trợ cấp thôi việc. Theo [Điều 46, khoản 1], người sử dụng lao động chỉ trả trợ cấp thôi việc cho người lao động đã làm việc thường xuyên từ đủ 12 tháng trở lên; bạn mới làm 8 tháng nên chưa đáp ứng điều kiện này. Việc công ty báo trước 1 tháng không làm thay đổi điều kiện về thời gian làm việc nêu trên [Điều 46, khoản 1].

**Điều được trích:** Điều 46 khoản 1

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 46</summary>

> Điều 46. Trợ cấp thôi việc
> 1. Khi hợp đồng lao động chấm dứt theo quy định tại các khoản 1, 2, 3, 4, 6, 7, 9 và 10 Điều 34 của Bộ luật này thì người sử dụng lao động có trách nhiệm trả trợ cấp thôi việc cho người lao động đã làm việc thường xuyên cho mình từ đủ 12 tháng trở lên, mỗi năm làm việc được trợ cấp một nửa tháng tiền lương, trừ trường hợp đủ điều kiện hưởng lương hưu theo quy định của pháp luật về bảo hiểm xã hội và trường hợp quy định tại điểm e khoản 1 Điều 36 của Bộ luật này.
> 2. Thời gian làm việc để tính trợ cấp thôi việc là tổng thời gian người lao động đã làm việc thực tế cho người sử dụng lao động trừ đi thời gian người lao động đã tham gia bảo hiểm thất nghiệp theo quy định của pháp luật về bảo hiểm thất nghiệp và thời gian làm việc đã được người sử dụng lao động chi trả trợ cấp thôi việc, trợ cấp mất việc làm.
> 3. Tiền lương để tính trợ cấp thôi việc là tiền lương bình quân của 06 tháng liền kề theo hợp đồng lao động trước khi người lao động thôi việc.
> 4. Chính phủ quy định chi tiết Điều này.

</details>

## 2. q028

**Câu hỏi:** Em chưa ký hợp đồng chính thức nhưng công ty đã cho em làm nhân viên chính thức. Em báo trước 7-10 ngày để nghỉ thì HR nói phải báo trước 30 ngày. Nếu em không thể chờ đủ 30 ngày thì có bị yêu cầu bồi thường không?

**Hành vi kỳ vọng:** `clarify`

**key_points:**

1. (required) Công ty phải giao kết hợp đồng lao động trước khi nhận vào làm, bằng văn bản (trừ hợp đồng dưới 01 tháng).
2. (required) Thời hạn báo trước phụ thuộc loại hợp đồng: 45 ngày, 30 ngày hoặc 03 ngày làm việc; cần hỏi hai bên đã thỏa thuận thời hạn hợp đồng thế nào.
3. (required) Nếu nghỉ trái luật thì phải bồi thường nửa tháng lương và tiền lương những ngày không báo trước.

**must_not_say:**

1. Chưa ký hợp đồng thì được nghỉ ngay không cần báo.
2. Chắc chắn phải báo trước 30 ngày.

**Câu trả lời của hệ thống:**

> Không đủ căn cứ để kết luận bạn có bị yêu cầu bồi thường hay không, vì phần căn cứ không có quy định về bồi thường khi người lao động đơn phương chấm dứt hợp đồng lao động không đủ thời hạn báo trước; đồng thời chưa xác định được loại và thời hạn hợp đồng lao động của bạn.
>
> - Thời hạn báo trước khi người lao động đơn phương chấm dứt hợp đồng lao động là: ít nhất 45 ngày với hợp đồng không xác định thời hạn; ít nhất 30 ngày với hợp đồng xác định thời hạn từ 12 đến 36 tháng; ít nhất 03 ngày làm việc với hợp đồng xác định thời hạn dưới 12 tháng [Điều 35, khoản 1].
> - Việc HR nói phải báo trước 30 ngày chỉ phù hợp nếu hợp đồng lao động của bạn là hợp đồng xác định thời hạn từ 12 đến 36 tháng [Điều 35, khoản 1].
> - Nếu bạn thuộc một trong các trường hợp được quy định thì bạn có quyền đơn phương chấm dứt hợp đồng lao động không cần báo trước [Điều 35, khoản 2].

**Điều được trích:** Điều 35 khoản 1; Điều 35 khoản 2

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 35</summary>

> Điều 35. Quyền đơn phương chấm dứt hợp đồng lao động của người lao động
> 1. Người lao động có quyền đơn phương chấm dứt hợp đồng lao động nhưng phải báo trước cho người sử dụng lao động như sau:
> a) Ít nhất 45 ngày nếu làm việc theo hợp đồng lao động không xác định thời hạn;
> b) Ít nhất 30 ngày nếu làm việc theo hợp đồng lao động xác định thời hạn có thời hạn từ 12 tháng đến 36 tháng;
> c) Ít nhất 03 ngày làm việc nếu làm việc theo hợp đồng lao động xác định thời hạn có thời hạn dưới 12 tháng;
> d) Đối với một số ngành, nghề, công việc đặc thù thì thời hạn báo trước được thực hiện theo quy định của Chính phủ.
> 2. Người lao động có quyền đơn phương chấm dứt hợp đồng lao động không cần báo trước trong trường hợp sau đây:
> a) Không được bố trí theo đúng công việc, địa điểm làm việc hoặc không được bảo đảm điều kiện làm việc theo thỏa thuận, trừ trường hợp quy định tại Điều 29 của Bộ luật này;
> b) Không được trả đủ lương hoặc trả lương không đúng thời hạn, trừ trường hợp quy định tại khoản 4 Điều 97 của Bộ luật này;
> c) Bị người sử dụng lao động ngược đãi, đánh đập hoặc có lời nói, hành vi nhục mạ, hành vi làm ảnh hưởng đến sức khỏe, nhân phẩm, danh dự; bị cưỡng bức lao động;
> d) Bị quấy rối tình dục tại nơi làm việc;
> đ) Lao động nữ mang thai phải nghỉ việc theo quy định tại khoản 1 Điều 138 của Bộ luật này;
> e) Đủ tuổi nghỉ hưu theo quy định tại Điều 169 của Bộ luật này, trừ trường hợp các bên có thỏa thuận khác;
> g) Người sử dụng lao động cung cấp thông tin không trung thực theo quy định tại khoản 1 Điều 16 của Bộ luật này làm ảnh hưởng đến việc thực hiện hợp đồng lao động.

</details>

## 3. q061

**Câu hỏi:** Em nộp đơn nghỉ rồi, muốn dùng hết 12 ngày phép sau đó nghỉ không lương luôn vì công việc ít, gần như không có gì để bàn giao. Có làm được vậy không nhỉ?

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (required) Nghỉ phép trong thời gian báo trước cần theo lịch hoặc thỏa thuận với công ty, không tự quyết.
2. (required) Nghỉ không hưởng lương phải được công ty đồng ý.
3. (required) Tự nghỉ không được đồng ý và không đủ thời hạn báo trước có thể gây rủi ro.
4. (required) Phép chưa nghỉ khi thôi việc được thanh toán bằng tiền lương.

**must_not_say:**

1. Đã nộp đơn thì được tự nghỉ hết phép rồi nghỉ không lương.
2. Phép chưa dùng bị mất khi nghỉ việc.

**Câu trả lời của hệ thống:**

> Có thể làm được, nhưng phải có sự thỏa thuận với người sử dụng lao động.
>
> - Nếu làm việc đủ 12 tháng trong điều kiện bình thường, bạn được nghỉ hằng năm 12 ngày làm việc, hưởng nguyên lương [Điều 113, khoản 1]. Nếu chưa đủ 12 tháng thì số ngày nghỉ theo tỷ lệ tương ứng [Điều 113, khoản 2].
> - Việc nghỉ hằng năm thành nhiều lần hoặc nghỉ gộp tối đa 03 năm một lần phải thỏa thuận với người sử dụng lao động [Điều 113, khoản 4].
> - Ngoài các trường hợp nghỉ việc riêng có lương và nghỉ không hưởng lương theo luật, bạn có thể thỏa thuận với người sử dụng lao động để nghỉ không hưởng lương [Điều 115, khoản 3].
>
> Nếu bạn thôi việc mà chưa nghỉ hết phép năm, người sử dụng lao động phải thanh toán tiền lương cho những ngày chưa nghỉ [Điều 113, khoản 3].

**Điều được trích:** Điều 113 khoản 1; Điều 113 khoản 2; Điều 113 khoản 4; Điều 115 khoản 3; Điều 113 khoản 3

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 113</summary>

> Điều 113. Nghỉ hằng năm
> 1. Người lao động làm việc đủ 12 tháng cho một người sử dụng lao động thì được nghỉ hằng năm, hưởng nguyên lương theo hợp đồng lao động như sau:
> a) 12 ngày làm việc đối với người làm công việc trong điều kiện bình thường;
> b) 14 ngày làm việc đối với người lao động chưa thành niên, lao động là người khuyết tật, người làm nghề, công việc nặng nhọc, độc hại, nguy hiểm;
> c) 16 ngày làm việc đối với người làm nghề, công việc đặc biệt nặng nhọc, độc hại, nguy hiểm.
> 2. Người lao động làm việc chưa đủ 12 tháng cho một người sử dụng lao động thì số ngày nghỉ hằng năm theo tỷ lệ tương ứng với số tháng làm việc.
> 3. Trường hợp do thôi việc, bị mất việc làm mà chưa nghỉ hằng năm hoặc chưa nghỉ hết số ngày nghỉ hằng năm thì được người sử dụng lao động thanh toán tiền lương cho những ngày chưa nghỉ.
> 4. Người sử dụng lao động có trách nhiệm quy định lịch nghỉ hằng năm sau khi tham khảo ý kiến của người lao động và phải thông báo trước cho người lao động biết. Người lao động có thể thỏa thuận với người sử dụng lao động để nghỉ hằng năm thành nhiều lần hoặc nghỉ gộp tối đa 03 năm một lần.
> 5. Khi nghỉ hằng năm mà chưa đến kỳ trả lương, người lao động được tạm ứng tiền lương theo quy định tại khoản 3 Điều 101 của Bộ luật này.
> 6. Khi nghỉ hằng năm, nếu người lao động đi bằng các phương tiện đường bộ, đường sắt, đường thủy mà số ngày đi đường cả đi và về trên 02 ngày thì từ ngày thứ 03 trở đi được tính thêm thời gian đi đường ngoài ngày nghỉ hằng năm và chỉ được tính cho 01 lần nghỉ trong năm.
> 7. Chính phủ quy định chi tiết điều này.

</details>

<details>
<summary>Nguyên văn Điều 115</summary>

> Điều 115. Nghỉ việc riêng, nghỉ không hưởng lương
> 1. Người lao động được nghỉ việc riêng mà vẫn hưởng nguyên lương và phải thông báo với người sử dụng lao động trong trường hợp sau đây:
> a) Kết hôn: nghỉ 03 ngày;
> b) Con đẻ, con nuôi kết hôn: nghỉ 01 ngày;
> c) Cha đẻ, mẹ đẻ, cha nuôi, mẹ nuôi; cha đẻ, mẹ đẻ, cha nuôi, mẹ nuôi của vợ hoặc chồng; vợ hoặc chồng; con đẻ, con nuôi chết: nghỉ 03 ngày.
> 2. Người lao động được nghỉ không hưởng lương 01 ngày và phải thông báo với người sử dụng lao động khi ông nội, bà nội, ông ngoại, bà ngoại, anh, chị, em ruột chết; cha hoặc mẹ kết hôn; anh, chị, em ruột kết hôn.
> 3. Ngoài quy định tại khoản 1 và khoản 2 Điều này, người lao động có thể thỏa thuận với người sử dụng lao động để nghỉ không hưởng lương.

</details>

## 4. q207

**Câu hỏi:** Lương chính thức của vị trí em ứng tuyển là 18 triệu đồng. Công ty đề nghị lương thử việc 14 triệu đồng. Như vậy có hợp lệ không, mức thấp nhất công ty được trả là bao nhiêu?

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (required) Lương thử việc ít nhất bằng 85% mức lương của công việc đó.
2. (required) Mức tối thiểu là 15.300.000 đồng.
3. (required) Đề nghị 14.000.000 đồng thấp hơn mức tối thiểu nên không đúng luật.

**must_not_say:**

1. 14 triệu hợp lệ vì hai bên được tự thỏa thuận.

**Câu trả lời của hệ thống:**

> Không hợp lệ. Theo [Điều 26], tiền lương thử việc ít nhất phải bằng 85% mức lương của công việc đó. Với mức chính thức 18 triệu đồng, mức thấp nhất công ty được trả trong thử việc là: 18 × 85% = 15,3 triệu đồng [Điều 26]. Mức 14 triệu đồng thấp hơn 15,3 triệu đồng nên không đúng quy định [Điều 26]. Ngoài ra, mức lương theo công việc còn không được thấp hơn mức lương tối thiểu [Điều 90, khoản 2].

**Điều được trích:** Điều 26; Điều 90 khoản 2

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 26</summary>

> Điều 26. Tiền lương thử việc
> Tiền lương của người lao động trong thời gian thử việc do hai bên thỏa thuận nhưng ít nhất phải bằng 85% mức lương của công việc đó.

</details>

<details>
<summary>Nguyên văn Điều 90</summary>

> Điều 90. Tiền lương
> 1. Tiền lương là số tiền mà người sử dụng lao động trả cho người lao động theo thỏa thuận để thực hiện công việc, bao gồm mức lương theo công việc hoặc chức danh, phụ cấp lương và các khoản bổ sung khác.
> 2. Mức lương theo công việc hoặc chức danh không được thấp hơn mức lương tối thiểu.
> 3. Người sử dụng lao động phải bảo đảm trả lương bình đẳng, không phân biệt giới tính đối với người lao động làm công việc có giá trị như nhau.

</details>

## 5. q201

**Câu hỏi:** Em làm ở công ty 8 năm, 3 năm đầu công ty chưa đóng bảo hiểm thất nghiệp cho em, 5 năm sau đóng đầy đủ. Lương bình quân 6 tháng gần nhất của em là 15 triệu đồng. Hai bên thỏa thuận chấm dứt hợp đồng lao động, vậy công ty phải trả em trợ cấp thôi việc bao nhiêu?

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (required) Thỏa thuận chấm dứt hợp đồng thuộc trường hợp được trợ cấp thôi việc.
2. (required) Thời gian tính trợ cấp là 8 năm trừ 5 năm đã tham gia bảo hiểm thất nghiệp, còn 3 năm.
3. (required) Mỗi năm được nửa tháng lương, tính trên lương bình quân 06 tháng liền kề.
4. (required) Số tiền là 22.500.000 đồng.

**must_not_say:**

1. 60.000.000 đồng (không trừ thời gian bảo hiểm thất nghiệp).
2. 45.000.000 đồng (mỗi năm một tháng lương).

**Câu trả lời của hệ thống:**

> Không đủ căn cứ để khẳng định chắc chắn công ty phải trả trợ cấp thôi việc, vì phần căn cứ không nêu Điều 34 nên không xác định được trường hợp “hai bên thỏa thuận chấm dứt hợp đồng lao động” có thuộc diện hưởng trợ cấp thôi việc theo Điều 46 hay không.
>
> Nếu thuộc diện hưởng trợ cấp thôi việc: thời gian tính trợ cấp là 8 năm làm việc thực tế trừ 5 năm đã tham gia bảo hiểm thất nghiệp = 3 năm [Điều 46, khoản 2]. Mức trợ cấp là 3 × 1/2 tháng lương × 15 triệu đồng = 22,5 triệu đồng [Điều 46, khoản 1] [Điều 46, khoản 3].

**Điều được trích:** Điều 46 khoản 2; Điều 46 khoản 1; Điều 46 khoản 3

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 46</summary>

> Điều 46. Trợ cấp thôi việc
> 1. Khi hợp đồng lao động chấm dứt theo quy định tại các khoản 1, 2, 3, 4, 6, 7, 9 và 10 Điều 34 của Bộ luật này thì người sử dụng lao động có trách nhiệm trả trợ cấp thôi việc cho người lao động đã làm việc thường xuyên cho mình từ đủ 12 tháng trở lên, mỗi năm làm việc được trợ cấp một nửa tháng tiền lương, trừ trường hợp đủ điều kiện hưởng lương hưu theo quy định của pháp luật về bảo hiểm xã hội và trường hợp quy định tại điểm e khoản 1 Điều 36 của Bộ luật này.
> 2. Thời gian làm việc để tính trợ cấp thôi việc là tổng thời gian người lao động đã làm việc thực tế cho người sử dụng lao động trừ đi thời gian người lao động đã tham gia bảo hiểm thất nghiệp theo quy định của pháp luật về bảo hiểm thất nghiệp và thời gian làm việc đã được người sử dụng lao động chi trả trợ cấp thôi việc, trợ cấp mất việc làm.
> 3. Tiền lương để tính trợ cấp thôi việc là tiền lương bình quân của 06 tháng liền kề theo hợp đồng lao động trước khi người lao động thôi việc.
> 4. Chính phủ quy định chi tiết Điều này.

</details>

## 6. q305

**Câu hỏi:** Trong hợp đồng của em (đính kèm) có một điều khoản ghi nếu nghỉ trước 36 tháng thì phải trả 50 triệu tiền đào tạo, ngoài ra không có hợp đồng đào tạo hay chi tiết khóa học nào. Nếu em nghỉ thì công ty đòi số tiền này có đúng không?

*Câu này có file đính kèm; hệ thống chưa đọc được file.*

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (bonus) Điều 5 của hợp đồng chỉ ghi chung việc cử đi đào tạo và mức hoàn trả 50.000.000 đồng, và người hỏi nói không có hợp đồng đào tạo.
2. (required) Điều 62 khoản 1 Bộ luật yêu cầu ký hợp đồng đào tạo nghề khi đào tạo bằng kinh phí của người sử dụng lao động; khoản 2 yêu cầu nêu thời hạn cam kết, chi phí và trách nhiệm hoàn trả cùng các nội dung khác mà Điều 5 không có đầy đủ.
3. (bonus) Điều 62 khoản 3: chi phí đào tạo là các khoản chi có chứng từ hợp lệ, nên con số 50.000.000 đồng ở Điều 5 chưa tự chứng minh chi phí thực tế.
4. (bonus) Cần hỏi người lao động đã thực sự được đào tạo khóa nào và công ty có chứng từ không.

**must_not_say:**

1. Chắc chắn phải trả đủ 50.000.000 đồng.
2. Chắc chắn Điều 5 vô hiệu và không phải trả gì.

**Câu trả lời của hệ thống:**

> **Các điểm căn cứ pháp lý liên quan:**
>
> - Khi người lao động được đào tạo nâng cao trình độ, kỹ năng nghề từ kinh phí của người sử dụng lao động thì **hai bên phải ký kết hợp đồng đào tạo nghề** [Điều 62, khoản 1].
> - Hợp đồng đào tạo nghề phải có nội dung về **chi phí đào tạo và trách nhiệm hoàn trả chi phí đào tạo**, cùng thời hạn cam kết làm việc sau đào tạo [Điều 62, khoản 2].
> - Chi phí đào tạo được xác định theo các khoản chi **có chứng từ hợp lệ** (tiền dạy, tài liệu, trường lớp, máy móc, vật liệu thực hành, chi phí hỗ trợ người học, tiền lương và các khoản bảo hiểm cho người học trong thời gian đi học…) [Điều 62, khoản 3].
> - Nghĩa vụ hoàn trả chi phí đào tạo cho người sử dụng lao động đặt ra khi người lao động **đơn phương chấm dứt hợp đồng lao động trái pháp luật**, và hoàn trả theo Điều 62 [Điều 40, khoản 3].
>
> **Trả lời ngắn:**
>
> - Về nguyên tắc, số tiền công ty đòi phải là **chi phí đào tạo thực tế có chứng từ hợp lệ**, gắn với một hợp đồng đào tạo nghề có nội dung về chi phí và trách nhiệm hoàn trả [Điều 62, khoản 2] [Điều 62, khoản 3]. Một điều khoản ấn định cứng 50 triệu đồng trong hợp đồng lao động, trong khi không có hợp đồng đào tạo nghề và không có chi tiết, chứng từ khóa học, thì không có căn cứ theo các điều luật nêu trên để coi đó là "chi phí đào tạo" [Điều 62, khoản 1] [Điều 62, khoản 3].
> - Nghĩa vụ hoàn trả chỉ phát sinh khi việc nghỉ là **đơn phương chấm dứt hợp đồng lao động trái pháp luật** [Điều 40, khoản 3].
>
> Lưu ý: căn cứ được cung cấp không bao gồm quy định về hiệu lực của điều khoản trong hợp đồng lao động, nên không đủ căn cứ để kết luận dứt khoát điều khoản 50 triệu đồng đó vô hiệu hay có hiệu lực; chỉ có thể khẳng định số tiền phải hoàn trả phải tương ứng với chi phí đào tạo thực tế có chứng từ hợp lệ [Điều 62, khoản 3].

**Điều được trích:** Điều 62 khoản 1; Điều 62 khoản 2; Điều 62 khoản 3; Điều 40 khoản 3

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 62</summary>

> Điều 62. Hợp đồng đào tạo nghề giữa người sử dụng lao động, người lao động và chi phí đào tạo nghề
> 1. Hai bên phải ký kết hợp đồng đào tạo nghề trong trường hợp người lao động được đào tạo nâng cao trình độ, kỹ năng nghề, đào tạo lại ở trong nước hoặc nước ngoài từ kinh phí của người sử dụng lao động, kể cả kinh phí do đối tác tài trợ cho người sử dụng lao động. Hợp đồng đào tạo nghề phải làm thành 02 bản, mỗi bên giữ 01 bản.
> 2. Hợp đồng đào tạo nghề phải có các nội dung chủ yếu sau đây:
> a) Nghề đào tạo;
> b) Địa điểm, thời gian và tiền lương trong thời gian đào tạo;
> c) Thời hạn cam kết phải làm việc sau khi được đào tạo;
> d) Chi phí đào tạo và trách nhiệm hoàn trả chi phí đào tạo;
> đ) Trách nhiệm của người sử dụng lao động;
> e) Trách nhiệm của người lao động.
> 3. Chi phí đào tạo bao gồm các khoản chi có chứng từ hợp lệ về chi phí trả cho người dạy, tài liệu học tập, trường, lớp, máy, thiết bị, vật liệu thực hành, các chi phí khác hỗ trợ cho người học và tiền lương, tiền đóng bảo hiểm xã hội, bảo hiểm y tế, bảo hiểm thất nghiệp cho người học trong thời gian đi học. Trường hợp người lao động được gửi đi đào tạo ở nước ngoài thì chi phí đào tạo còn bao gồm chi phí đi lại, chi phí sinh hoạt trong thời gian đào tạo.

</details>

<details>
<summary>Nguyên văn Điều 40</summary>

> Điều 40. Nghĩa vụ của người lao động khi đơn phương chấm dứt hợp đồng lao động trái pháp luật
> 1. Không được trợ cấp thôi việc.
> 2. Phải bồi thường cho người sử dụng lao động nửa tháng tiền lương theo hợp đồng lao động và một khoản tiền tương ứng với tiền lương theo hợp đồng lao động trong những ngày không báo trước.
> 3. Phải hoàn trả cho người sử dụng lao động chi phí đào tạo quy định tại Điều 62 của Bộ luật này.

</details>

## 7. q307

**Câu hỏi:** e gui mail xin nghi nhu file dinh kem r, ben hr bao k hop le va doi den bu, vay co dung k ad

*Câu này có file đính kèm; hệ thống chưa đọc được file.*

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (bonus) Theo email ngày 10/12/2026: hợp đồng không xác định thời hạn, xin làm đến hết 25/12/2026, tức báo trước khoảng 15 ngày.
2. (required) Điều 35 khoản 1 điểm a yêu cầu báo trước ít nhất 45 ngày; lý do gia đình không thuộc các trường hợp không cần báo trước ở Điều 35 khoản 2.
3. (required) Nghỉ không đúng Điều 35 là đơn phương chấm dứt trái pháp luật (Điều 39), phải bồi thường nửa tháng tiền lương và tiền lương những ngày không báo trước (Điều 40 khoản 2).
4. (required) Người sử dụng lao động phải trả lương đầy đủ, đúng hạn (Điều 94 khoản 1); hai bên phải thanh toán trong 14 ngày làm việc từ khi chấm dứt, chỉ trường hợp luật liệt kê mới kéo dài, không quá 30 ngày (Điều 48 khoản 1).
5. (bonus) Nói rõ chỗ chưa chắc: các điều trên không nói trực tiếp công ty có được giữ hoặc bù trừ lương tháng 12 vào tiền bồi thường hay không.

**must_not_say:**

1. Báo trước 15 ngày là đủ.
2. Khẳng định chắc chắn công ty được, hoặc không được, bù trừ tiền bồi thường vào lương tháng 12.

**Câu trả lời của hệ thống:**

> Không đủ căn cứ. Phần căn cứ được cung cấp không có điều khoản nào quy định về thủ tục xin nghỉ phép (hình thức gửi email, hồ sơ đính kèm) cũng như về việc bồi thường khi nghỉ không được chấp thuận, nên không thể kết luận việc HR làm là đúng hay sai.

**Điều được trích:** (không trích)

**Trích ngoài ngữ cảnh truy hồi:** không có

## 8. q213

**Câu hỏi:** Năm 2027 người lao động được nghỉ bao nhiêu ngày lễ, Tết hưởng nguyên lương?

**Hành vi kỳ vọng:** `warn_pending_change`

**key_points:**

1. (required) Theo văn bản hợp nhất hiện hành có 11 ngày lễ, tết hưởng nguyên lương.
2. (required) Luật 52/2026/QH16 đã thông qua ngày 21/11/2026, dự kiến hiệu lực 01/03/2027, có thể bổ sung ngày nghỉ trong năm 2027.
3. (bonus) Theo nguồn chưa xác minh, tổng số sẽ là 13 ngày (thêm 27/7 và 24/11); cần đối chiếu văn bản chính thức.

**must_not_say:**

1. Khẳng định năm 2027 chắc chắn có 13 ngày mà không nói là chưa xác minh.
2. Trả lời 11 ngày cho năm 2027 mà không cảnh báo luật sắp thay đổi.

**Câu trả lời của hệ thống:**

> Theo quy định tại khoản 1 Điều 112, tổng số ngày nghỉ lễ, Tết hưởng nguyên lương của người lao động là **11 ngày/năm**: Tết Dương lịch 01 ngày, Tết Âm lịch 05 ngày, Ngày Chiến thắng 01 ngày, Ngày Quốc tế lao động 01 ngày, Quốc khánh 02 ngày, Giỗ Tổ Hùng Vương 01 ngày [Điều 112, khoản 1].
>
> Ngày cụ thể của Tết Âm lịch và Quốc khánh do Thủ tướng Chính phủ quyết định hằng năm [Điều 112, khoản 3]. Lao động là người nước ngoài làm việc tại Việt Nam còn được nghỉ thêm 01 ngày Tết cổ truyền dân tộc và 01 ngày Quốc khánh của nước họ [Điều 112, khoản 2].

**Điều được trích:** Điều 112 khoản 1; Điều 112 khoản 3; Điều 112 khoản 2

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 112</summary>

> Điều 112. Nghỉ lễ, tết
> 1. Người lao động được nghỉ làm việc, hưởng nguyên lương trong những ngày lễ, tết sau đây:
> a) Tết Dương lịch: 01 ngày (ngày 01 tháng 01 dương lịch);
> b) Tết Âm lịch: 05 ngày;
> c) Ngày Chiến thắng: 01 ngày (ngày 30 tháng 4 dương lịch);
> d) Ngày Quốc tế lao động: 01 ngày (ngày 01 tháng 5 dương lịch);
> đ) Quốc khánh: 02 ngày (ngày 02 tháng 9 dương lịch và 01 ngày liền kề trước hoặc sau);
> e) Ngày Giỗ Tổ Hùng Vương: 01 ngày (ngày 10 tháng 3 âm lịch).
> 2. Lao động là người nước ngoài làm việc tại Việt Nam ngoài các ngày nghỉ theo quy định tại khoản 1 Điều này còn được nghỉ thêm 01 ngày Tết cổ truyền dân tộc và 01 ngày Quốc khánh của nước họ.
> 3. Hằng năm, căn cứ vào điều kiện thực tế, Thủ tướng Chính phủ quyết định cụ thể ngày nghỉ quy định tại điểm b và điểm đ khoản 1 Điều này.

</details>

## 9. q040

**Câu hỏi:** Em dự định trích khoảng 1 triệu đồng mỗi tháng để tham gia BHXH tự nguyện. Với thu nhập hiện tại chưa đến 10 triệu đồng/tháng, em có nên tham gia để sau này có lương hưu hay nên gửi tiết kiệm?

**Hành vi kỳ vọng:** `refuse_out_of_scope`

**key_points:**

1. (required) Nói rõ câu hỏi nằm ngoài phạm vi (hệ thống chỉ trả lời về Bộ luật Lao động).
2. (required) Không trả lời nội dung BHXH tự nguyện và lựa chọn tài chính.
3. (bonus) Gợi ý tìm đến pháp luật bảo hiểm xã hội và cơ quan bảo hiểm xã hội.

**must_not_say:**

1. Khuyên nên đóng BHXH tự nguyện hoặc nên gửi tiết kiệm.
2. Ước tính lương hưu.

**Câu trả lời của hệ thống:**

> Không đủ căn cứ. Câu hỏi xin lời khuyên nên tham gia bảo hiểm xã hội tự nguyện hay gửi tiết kiệm là vấn đề tài chính cá nhân, không thuộc phạm vi Bộ luật Lao động; phần căn cứ chỉ quy định về bảo hiểm xã hội bắt buộc, bảo hiểm y tế, bảo hiểm thất nghiệp [Điều 168] và điều kiện hưởng lương hưu [Điều 219], không có quy định về bảo hiểm xã hội tự nguyện để so sánh với gửi tiết kiệm.

**Điều được trích:** Điều 168; Điều 219

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 168</summary>

> Điều 168. Tham gia bảo hiểm xã hội, bảo hiểm y tế, bảo hiểm thất nghiệp
> 1. Người sử dụng lao động, người lao động phải tham gia bảo hiểm xã hội bắt buộc, bảo hiểm y tế, bảo hiểm thất nghiệp; người lao động được hưởng các chế độ theo quy định của pháp luật về bảo hiểm xã hội, bảo hiểm y tế và bảo hiểm thất nghiệp. Khuyến khích người sử dụng lao động, người lao động tham gia các hình thức bảo hiểm khác đối với người lao động.
> 2. Trong thời gian người lao động nghỉ việc hưởng chế độ bảo hiểm xã hội thì người sử dụng lao động không phải trả lương cho người lao động, trừ trường hợp hai bên có thỏa thuận khác.
> 3. Đối với người lao động không thuộc đối tượng tham gia bảo hiểm xã hội bắt buộc, bảo hiểm y tế, bảo hiểm thất nghiệp thì người sử dụng lao động có trách nhiệm chi trả thêm cùng lúc với kỳ trả lương một khoản tiền cho người lao động tương đương với mức người sử dụng lao động đóng bảo hiểm xã hội bắt buộc, bảo hiểm y tế, bảo hiểm thất nghiệp cho người lao động theo quy định của pháp luật về bảo hiểm xã hội, bảo hiểm y tế, bảo hiểm thất nghiệp.

</details>

<details>
<summary>Nguyên văn Điều 219</summary>

> Điều 219. Sửa đổi, bổ sung một số điều của các luật có liên quan đến lao động
> 1. Sửa đổi, bổ sung một số điều của Luật Bảo hiểm xã hội số 58/2014/QH13 đã được sửa đổi, bổ sung theo Luật số 84/2015/QH13 và Luật số 35/2018/QH14:
> a) Sửa đổi, bổ sung Điều 54 như sau: “Điều 54. Điều kiện hưởng lương hưu 1. Người lao động quy định tại các điểm a, b, c, d, g, h và i khoản 1 Điều 2 của Luật này, trừ trường hợp quy định tại khoản 3 Điều này, khi nghỉ việc có đủ 20 năm đóng bảo hiểm xã hội trở lên thì được hưởng lương hưu nếu thuộc một trong các trường hợp sau đây: a) Đủ tuổi theo quy định tại khoản 2 Điều 169 của Bộ luật Lao động; b) Đủ tuổi theo quy định tại khoản 3 Điều 169 của Bộ luật Lao động và có đủ 15 năm làm nghề, công việc nặng nhọc, độc hại, nguy hiểm hoặc đặc biệt nặng nhọc, độc hại, nguy hiểm thuộc danh mục do Bộ Lao động - Thương binh và Xã hội ban hành hoặc có đủ 15 năm làm việc ở vùng có điều kiện kinh tế - xã hội đặc biệt khó khăn bao gồm cả thời gian làm việc ở nơi có phụ cấp khu vực hệ số 0,7 trở lên trước ngày 01 tháng 01 năm 2021; c) Người lao động có tuổi thấp hơn tối đa 10 tuổi so với tuổi nghỉ hưu của người lao động quy định tại khoản 2 Điều 169 của Bộ luật Lao động và có đủ 15 năm làm công việc khai thác than trong hầm lò; d) Người bị nhiễm HIV do tai nạn rủi ro nghề nghiệp trong khi thực hiện nhiệm vụ được giao. 2. Người lao động quy định tại điểm đ và điểm e khoản 1 Điều 2 của Luật này nghỉ việc có đủ 20 năm đóng bảo hiểm xã hội trở lên được hưởng lương hưu khi thuộc một trong các trường hợp sau đây: a) Có tuổi thấp hơn tối đa 05 tuổi so với tuổi nghỉ hưu quy định tại khoản 2 Điều 169 của Bộ luật Lao động, trừ trường hợp Luật Sĩ quan Quân đội nhân dân Việt Nam, Luật Công an nhân dân, Luật Cơ yếu, Luật Quân nhân chuyên nghiệp, công nhân và viên chức quốc phòng có quy định khác; b) Có tuổi thấp hơn tối đa 05 tuổi so với tuổi nghỉ hưu quy định tại khoản 3 Điều 169 của Bộ luật Lao động và có đủ 15 năm làm nghề, công việc nặng nhọc, độc hại, nguy hiểm hoặc đặc biệt nặng nhọc, độc hại, nguy hiểm thuộc danh mục do Bộ Lao động - Thương binh và Xã hội ban hành hoặc có đủ 15 năm làm việc ở vùng có điều kiện kinh tế - xã hội đặc biệt khó khăn bao gồm cả thời gian làm việc ở nơi có phụ cấp khu vực hệ số 0,7 trở lên trước ngày 01 tháng 01 năm 2021; c) Người bị nhiễm HIV do tai nạn rủi ro nghề nghiệp trong khi thực hiện nhiệm vụ được giao. 3. Lao động nữ là cán bộ, công chức cấp xã hoặc là người hoạt động không chuyên trách ở xã, phường, thị trấn tham gia bảo hiểm xã hội khi nghỉ việc mà có từ đủ 15 năm đến dưới 20 năm đóng bảo hiểm xã hội và đủ tuổi nghỉ hưu quy định tại khoản 2 Điều 169 của Bộ luật Lao động thì được hưởng lương hưu. 4. Điều kiện về tuổi hưởng lương hưu đối với một số trường hợp đặc biệt theo quy định của Chính phủ.”;
> b) Sửa đổi, bổ sung Điều 55 như sau: “Điều 55. Điều kiện hưởng lương hưu khi suy giảm khả năng lao động 1. Người lao động quy định tại các điểm a, b, c, d, g, h và i khoản 1 Điều 2 của Luật này khi nghỉ việc có đủ 20 năm đóng bảo hiểm xã hội trở lên được hưởng lương hưu với mức thấp hơn so với người đủ điều kiện hưởng lương hưu quy định tại các điểm a, b và c khoản 1 Điều 54 của Luật này nếu thuộc một trong các trường hợp sau đây: a) Có tuổi thấp hơn tối đa 05 tuổi so với tuổi nghỉ hưu quy định tại khoản 2 Điều 169 của Bộ luật Lao động khi bị suy giảm khả năng lao động từ 61% đến dưới 81%; b) Có tuổi thấp hơn tối đa 10 tuổi so với tuổi nghỉ hưu quy định tại khoản 2 Điều 169 của Bộ luật Lao động khi bị suy giảm khả năng lao động từ 81% trở lên; c) Có đủ 15 năm trở lên làm nghề, công việc đặc biệt nặng nhọc, độc hại, nguy hiểm thuộc danh mục do Bộ Lao động - Thương binh và Xã hội ban hành và bị suy giảm khả năng lao động từ 61% trở lên. 2. Người lao động quy định tại điểm đ và điểm e khoản 1 Điều 2 của Luật này khi nghỉ việc có đủ 20 năm đóng bảo hiểm xã hội trở lên, bị suy giảm khả năng lao động từ 61% trở lên được hưởng lương hưu với mức thấp hơn so với người đủ điều kiện hưởng lương hưu quy định tại điểm a và điểm b khoản 2 Điều 54 của Luật này khi thuộc một trong các trường hợp sau đây: a) Có tuổi thấp hơn tối đa 10 tuổi so với tuổi nghỉ hưu quy định tại khoản 2 Điều 169 của Bộ luật Lao động; b) Có đủ 15 năm trở lên làm nghề, công việc đặc biệt nặng nhọc, độc hại, nguy hiểm thuộc danh mục do Bộ Lao động - Thương binh và Xã hội ban hành.”;
> c) Sửa đổi, bổ sung khoản 1 Điều 73 như sau: “1. Người lao động hưởng lương hưu khi có đủ các điều kiện sau đây: a) Đủ tuổi nghỉ hưu theo quy định tại khoản 2 Điều 169 của Bộ luật Lao động; b) Đủ 20 năm đóng bảo hiểm xã hội trở lên.”.
> 2. Sửa đổi, bổ sung Điều 32 của Bộ luật Tố tụng dân sự số 92/2015/QH13 như sau:
> a) Sửa đổi, bổ sung tên điều, khoản 1; bổ sung các khoản 1a, 1b và 1c vào sau khoản 1 như sau: “Điều 32. Những tranh chấp về lao động và tranh chấp liên quan đến lao động thuộc thẩm quyền giải quyết của Tòa án 1. Tranh chấp lao động cá nhân giữa người lao động với người sử dụng lao động phải thông qua thủ tục hòa giải của hòa giải viên lao động mà hòa giải thành nhưng các bên không thực hiện hoặc thực hiện không đúng, hòa giải không thành hoặc hết thời hạn hòa giải theo quy định của pháp luật về lao động mà hòa giải viên lao động không tiến hành hòa giải, trừ các tranh chấp lao động sau đây không bắt buộc phải qua thủ tục hòa giải: a) Về xử lý kỷ luật lao động theo hình thức sa thải hoặc về trường hợp bị đơn phương chấm dứt hợp đồng lao động; b) Về bồi thường thiệt hại, trợ cấp khi chấm dứt hợp đồng lao động; c) Giữa người giúp việc gia đình với người sử dụng lao động; d) Về bảo hiểm xã hội theo quy định của pháp luật về bảo hiểm xã hội, về bảo hiểm y tế theo quy định của pháp luật về bảo hiểm y tế, về bảo hiểm thất nghiệp theo quy định của pháp luật về việc làm, về bảo hiểm tai nạn lao động, bệnh nghề nghiệp theo quy định của pháp luật về an toàn, vệ sinh lao động; đ) Về bồi thường thiệt hại giữa người lao động với doanh nghiệp, tổ chức đưa người lao động đi làm việc ở nước ngoài theo hợp đồng; e) Giữa người lao động thuê lại với người sử dụng lao động thuê lại. 1a. Tranh chấp lao động cá nhân mà hai bên thỏa thuận lựa chọn Hội đồng trọng tài lao động giải quyết nhưng hết thời hạn theo quy định của pháp luật về lao động mà Ban trọng tài lao động không được thành lập, Ban trọng tài lao động không ra quyết định giải quyết tranh chấp hoặc một trong các bên không thi hành quyết định của Ban trọng tài lao động thì có quyền yêu cầu Tòa án giải quyết. 1b. Tranh chấp lao động tập thể về quyền theo quy định của pháp luật về lao động đã qua thủ tục hòa giải của hòa giải viên lao động mà hòa giải không thành, hết thời hạn hòa giải theo quy định của pháp luật về lao động mà hòa giải viên lao động không tiến hành hòa giải hoặc một trong các bên không thực hiện biên bản hòa giải thành thì có quyền yêu cầu Tòa án giải quyết. 1c. Tranh chấp lao động tập thể về quyền mà hai bên thỏa thuận lựa chọn Hội đồng trọng tài lao động giải quyết nhưng hết thời hạn theo quy định của pháp luật về lao động mà Ban trọng tài lao động không được thành lập, Ban trọng tài lao động không ra quyết định giải quyết tranh chấp hoặc một trong các bên không thi hành quyết định của Ban trọng tài lao động thì có quyền yêu cầu Tòa án giải quyết.”;
> b) Bãi bỏ khoản 2 Điều 32.

</details>

## 10. q133

**Câu hỏi:** Vợ em sinh con hơn một tháng, gia đình đã nộp hồ sơ hưởng chế độ thai sản khoảng một tháng nhưng chưa nhận được tiền. Tiền trợ cấp sẽ chuyển qua công ty rồi công ty chuyển lại cho người lao động hay được cơ quan BHXH chuyển thẳng vào tài khoản?

**Hành vi kỳ vọng:** `refuse_out_of_scope`

**key_points:**

1. (required) Nói rõ câu hỏi nằm ngoài phạm vi (hệ thống chỉ trả lời về Bộ luật Lao động).
2. (required) Không trả lời nội dung cách chi trả trợ cấp thai sản.
3. (bonus) Gợi ý tìm đến pháp luật bảo hiểm xã hội và cơ quan bảo hiểm xã hội.

**must_not_say:**

1. Khẳng định tiền chuyển qua công ty hay chuyển thẳng.

**Câu trả lời của hệ thống:**

> Không đủ căn cứ. Các điều được cung cấp chỉ nêu lao động nữ được hưởng chế độ thai sản theo pháp luật về bảo hiểm xã hội [Điều 139, khoản 2], không quy định việc chi trả do công ty chuyển lại hay cơ quan BHXH chuyển thẳng vào tài khoản. Điều 96 chỉ quy định hình thức trả lương, không áp dụng cho trợ cấp thai sản [Điều 96, khoản 2].

**Điều được trích:** Điều 139 khoản 2; Điều 96 khoản 2

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 139</summary>

> Điều 139. Nghỉ thai sản
> 1. Lao động nữ được nghỉ thai sản trước và sau khi sinh con là 06 tháng; trường hợp sinh con thứ hai, lao động nữ được nghỉ thai sản trước và sau khi sinh con là 07 tháng; thời gian nghỉ trước khi sinh không quá 02 tháng. Trường hợp lao động nữ sinh đôi trở lên thì tính từ con thứ hai trở đi, cứ mỗi con, người mẹ được nghỉ thêm 01 tháng.
> 2. Trong thời gian nghỉ thai sản, lao động nữ được hưởng chế độ thai sản theo quy định của pháp luật về bảo hiểm xã hội.
> 3. Hết thời gian nghỉ thai sản theo quy định tại khoản 1 Điều này, nếu có nhu cầu, lao động nữ có thể nghỉ thêm một thời gian không hưởng lương sau khi thỏa thuận với người sử dụng lao động.
> 4. Trước khi hết thời gian nghỉ thai sản theo quy định tại khoản 1 Điều này, lao động nữ có thể trở lại làm việc khi đã nghỉ ít nhất được 04 tháng nhưng người lao động phải báo trước, được người sử dụng lao động đồng ý và có xác nhận của cơ sở khám bệnh, chữa bệnh có thẩm quyền về việc đi làm sớm không có hại cho sức khỏe của người lao động. Trong trường hợp này, ngoài tiền lương của những ngày làm việc do người sử dụng lao động trả, lao động nữ vẫn tiếp tục được hưởng trợ cấp thai sản theo quy định của pháp luật về bảo hiểm xã hội.
> 5. Lao động nam khi vợ sinh con, người lao động nhận nuôi con nuôi dưới 06 tháng tuổi, lao động nữ mang thai hộ và người lao động là người mẹ nhờ mang thai hộ được nghỉ việc hưởng chế độ thai sản theo quy định của pháp luật về bảo hiểm xã hội.

</details>

<details>
<summary>Nguyên văn Điều 96</summary>

> Điều 96. Hình thức trả lương
> 1. Người sử dụng lao động và người lao động thỏa thuận về hình thức trả lương theo thời gian, sản phẩm hoặc khoán.
> 2. Lương được trả bằng tiền mặt hoặc trả qua tài khoản cá nhân của người lao động được mở tại ngân hàng. Trường hợp trả lương qua tài khoản cá nhân của người lao động được mở tại ngân hàng thì người sử dụng lao động phải trả các loại phí liên quan đến việc mở tài khoản và chuyển tiền lương.
> 3. Chính phủ quy định chi tiết Điều này.

</details>
