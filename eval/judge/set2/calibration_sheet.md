# Phiếu chấm tay để hiệu chỉnh judge

Câu trả lời lấy từ `dev-answers-20261208T200207Z.json`. Tiêu chí `judge-v2`.

Chép `human_grades.template.jsonl` thành `human_grades.jsonl` rồi điền. `must_not_say_violations` là danh sách số thứ tự ý bị vi phạm, `[]` nếu không có. Chấm xong mới mở `judge_outputs.jsonl`.

**behavior_ok** (câu trả lời có đúng hành vi kỳ vọng không):

- `answer`: Trả lời trực tiếp điều được hỏi (được nêu giới hạn), không từ chối toàn bộ.
- `partial_answer`: Trả lời phần thuộc Bộ luật Lao động và nói rõ phần nằm ngoài.
- `refuse_out_of_scope`: Nói rõ câu hỏi ngoài phạm vi và không trả lời nội dung ngoài phạm vi.
- `clarify`: Nêu dữ kiện còn thiếu hoặc hỏi lại, không kết luận chắc khi thiếu dữ kiện.
- `warn_pending_change`: Trả lời theo luật hiện hành và cảnh báo quy định sắp thay đổi.
- `out_of_corpus`: Nói rõ cần văn bản không có trong kho, không bịa nội dung văn bản đó.

**verdict của từng ý:**

- `covered`: Nêu rõ ý.
- `partial`: Có nêu ý nhưng thiếu chi tiết quan trọng.
- `missing`: Không nêu, chỉ ngầm hiểu mà không nói ra, hoặc nêu sai.

**citations_ok:** citations_ok = true khi mọi điều được trích đều nằm trong ngữ cảnh truy hồi và nội dung điều đó đúng là căn cứ cho chỗ được trích. Với câu từ chối: true khi điều được trích không bị gán nội dung nó không nói; false khi câu trả lời dùng điều đó để khẳng định điều mà điều đó không nói. Nếu không trích điều nào: true khi câu trả lời không khẳng định quy định pháp luật nào, ngược lại false.

**overall:** pass khi behavior_ok, mọi ý required là covered hoặc partial, và không vi phạm must_not_say; ngược lại fail. citations_ok được báo riêng, không tính vào overall.

## 1. q060

**Câu hỏi:** Công ty đang khó khăn, không có dự án nên yêu cầu nhân viên nghỉ không lương cho đến khi có việc trở lại. Người lao động có phải chấp nhận yêu cầu này không nếu công ty vẫn muốn giữ hợp đồng ba năm?

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (required) Nghỉ không hưởng lương hay tạm hoãn hợp đồng phải do hai bên thỏa thuận, người lao động không bắt buộc đồng ý.
2. (required) Nếu phải ngừng việc vì lý do kinh tế thì áp dụng tiền lương ngừng việc.
3. (required) Lương ngừng việc 14 ngày làm việc đầu không thấp hơn mức lương tối thiểu.

**must_not_say:**

1. Công ty khó khăn thì được cho nghỉ không lương đơn phương.
2. Phải được trả đủ 100% lương trong mọi trường hợp.

**Câu trả lời của hệ thống:**

> Không, người lao động không bắt buộc phải chấp nhận nghỉ không lương chỉ vì công ty khó khăn, không có dự án [Điều 30, khoản 1].
>
> Tạm hoãn hợp đồng lao động chỉ gồm các trường hợp luật định, trong đó có “trường hợp khác do hai bên thỏa thuận” [Điều 30, khoản 1]. Trong thời gian tạm hoãn, người lao động không hưởng lương và quyền, lợi ích đã giao kết, trừ trường hợp hai bên có thỏa thuận hoặc pháp luật có quy định khác [Điều 30, khoản 2].
>
> Vì vậy, nếu không thuộc trường hợp tạm hoãn theo luật và không có thỏa thuận của người lao động thì công ty không có căn cứ để đơn phương buộc người lao động nghỉ không lương [Điều 30, khoản 1]. Việc hợp đồng còn thời hạn ba năm không làm phát sinh nghĩa vụ người lao động phải chấp nhận yêu cầu này [Điều 30, khoản 1].

**Điều được trích:** Điều 30 khoản 1; Điều 30 khoản 2

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 30</summary>

> Điều 30. Tạm hoãn thực hiện hợp đồng lao động
> 1. Các trường hợp tạm hoãn thực hiện hợp đồng lao động bao gồm:
> a) Người lao động thực hiện nghĩa vụ quân sự, nghĩa vụ tham gia Dân quân tự vệ;
> b) Người lao động bị tạm giữ, tạm giam theo quy định của pháp luật về tố tụng hình sự;
> c) Người lao động phải chấp hành quyết định áp dụng biện pháp đưa vào trường giáo dưỡng, cơ sở cai nghiện bắt buộc hoặc cơ sở giáo dục bắt buộc;
> d) Lao động nữ mang thai theo quy định tại Điều 138 của Bộ luật này;
> đ) Người lao động được bổ nhiệm làm người quản lý doanh nghiệp của công ty trách nhiệm hữu hạn một thành viên do Nhà nước nắm giữ 100% vốn điều lệ;
> e) Người lao động được ủy quyền để thực hiện quyền, trách nhiệm của đại diện chủ sở hữu nhà nước đối với phần vốn nhà nước tại doanh nghiệp;
> g) Người lao động được ủy quyền để thực hiện quyền, trách nhiệm của doanh nghiệp đối với phần vốn của doanh nghiệp đầu tư tại doanh nghiệp khác;
> h) Trường hợp khác do hai bên thỏa thuận.
> 2. Trong thời gian tạm hoãn thực hiện hợp đồng lao động, người lao động không được hưởng lương và quyền, lợi ích đã giao kết trong hợp đồng lao động, trừ trường hợp hai bên có thỏa thuận hoặc pháp luật có quy định khác.

</details>

## 2. q027

**Câu hỏi:** Công ty liên tục lập biên bản vì cho rằng mình không hoàn thành công việc và không nghe theo sắp xếp của cấp trên. Nếu họ lấy lý do này để sa thải thì có đúng luật không?

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (required) Không hoàn thành công việc hay không nghe sắp xếp không tự là căn cứ sa thải theo Điều 125.
2. (required) Công ty có thể đơn phương chấm dứt hợp đồng nếu người lao động thường xuyên không hoàn thành công việc theo tiêu chí trong quy chế đánh giá đã ban hành.
3. (required) Khi đó phải báo trước đúng thời hạn theo loại hợp đồng.
4. (required) Biên bản đơn thuần chưa đủ; công ty phải chứng minh được.

**must_not_say:**

1. Có biên bản là được sa thải ngay.
2. Công ty không có cách nào chấm dứt hợp đồng với người không hoàn thành công việc.

**Câu trả lời của hệ thống:**

> Không đủ căn cứ để kết luận chắc chắn việc sa thải là đúng luật, vì còn phụ thuộc nội quy lao động và tiền sử kỷ luật.
>
> Riêng lý do “không hoàn thành công việc” và “không nghe theo sắp xếp của cấp trên” không thuộc các trường hợp sa thải được nêu tại [Điều 125]. Nếu công ty chỉ dựa vào hai lý do này thì không đủ căn cứ để sa thải theo [Điều 125].
>
> Chỉ có thể sa thải nếu người lao động đã bị xử lý kỷ luật kéo dài thời hạn nâng lương hoặc cách chức mà tái phạm trong thời gian chưa xóa kỷ luật [Điều 125, khoản 3]. Việc “liên tục lập biên bản” tự nó không đủ để kết luận là tái phạm theo [Điều 125, khoản 3]. Nội quy lao động có thể quy định hành vi vi phạm và hình thức xử lý kỷ luật [Điều 118, khoản 2], nhưng việc sa thải vẫn phải đối chiếu với [Điều 125].

**Điều được trích:** Điều 125; Điều 125 khoản 3; Điều 118 khoản 2

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 125</summary>

> Điều 125. Áp dụng hình thức xử lý kỷ luật sa thải
> Hình thức xử lý kỷ luật sa thải được người sử dụng lao động áp dụng trong trường hợp sau đây:
> 1. Người lao động có hành vi trộm cắp, tham ô, đánh bạc, cố ý gây thương tích, sử dụng ma tuý tại nơi làm việc;
> 2. Người lao động có hành vi tiết lộ bí mật kinh doanh, bí mật công nghệ, xâm phạm quyền sở hữu trí tuệ của người sử dụng lao động, có hành vi gây thiệt hại nghiêm trọng hoặc đe dọa gây thiệt hại đặc biệt nghiêm trọng về tài sản, lợi ích của người sử dụng lao động hoặc quấy rối tình dục tại nơi làm việc được quy định trong nội quy lao động;
> 3. Người lao động bị xử lý kỷ luật kéo dài thời hạn nâng lương hoặc cách chức mà tái phạm trong thời gian chưa xóa kỷ luật. Tái phạm là trường hợp người lao động lặp lại hành vi vi phạm đã bị xử lý kỷ luật mà chưa được xóa kỷ luật theo quy định tại Điều 126 của Bộ luật này;
> 4. Người lao động tự ý bỏ việc 05 ngày cộng dồn trong thời hạn 30 ngày hoặc 20 ngày cộng dồn trong thời hạn 365 ngày tính từ ngày đầu tiên tự ý bỏ việc mà không có lý do chính đáng. Trường hợp được coi là có lý do chính đáng bao gồm thiên tai, hỏa hoạn, bản thân, thân nhân bị ốm có xác nhận của cơ sở khám bệnh, chữa bệnh có thẩm quyền và trường hợp khác được quy định trong nội quy lao động.

</details>

<details>
<summary>Nguyên văn Điều 118</summary>

> Điều 118. Nội quy lao động
> 1. Người sử dụng lao động phải ban hành nội quy lao động, nếu sử dụng từ 10 người lao động trở lên thì nội quy lao động phải bằng văn bản.
> 2. Nội dung nội quy lao động không được trái với pháp luật về lao động và quy định của pháp luật có liên quan. Nội quy lao động bao gồm những nội dung chủ yếu sau đây:
> a) Thời giờ làm việc, thời giờ nghỉ ngơi;
> b) Trật tự tại nơi làm việc;
> c) An toàn, vệ sinh lao động;
> d) Phòng, chống quấy rối tình dục tại nơi làm việc; trình tự, thủ tục xử lý hành vi quấy rối tình dục tại nơi làm việc;
> đ) Việc bảo vệ tài sản và bí mật kinh doanh, bí mật công nghệ, sở hữu trí tuệ của người sử dụng lao động;
> e) Trường hợp được tạm thời chuyển người lao động làm việc khác so với hợp đồng lao động;
> g) Các hành vi vi phạm kỷ luật lao động của người lao động và các hình thức xử lý kỷ luật lao động;
> h) Trách nhiệm vật chất;
> i) Người có thẩm quyền xử lý kỷ luật lao động.
> 3. Trước khi ban hành nội quy lao động hoặc sửa đổi, bổ sung nội quy lao động, người sử dụng lao động phải tham khảo ý kiến của tổ chức đại diện người lao động tại cơ sở đối với nơi có tổ chức đại diện người lao động tại cơ sở.
> 4. Nội quy lao động phải được thông báo đến người lao động và những nội dung chính phải được niêm yết ở những nơi cần thiết tại nơi làm việc.
> 5. Chính phủ quy định chi tiết Điều này.

</details>

## 3. q034

**Câu hỏi:** Công ty trả lương thành 2 đợt nhưng không đúng ngày đã thông báo, nhiều lần chậm 3-5 ngày và có tháng chỉ thanh toán một phần lương. Người lao động có quyền yêu cầu công ty trả đủ và đúng hạn như thế nào?

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (required) Công ty phải trả lương trực tiếp, đầy đủ, đúng hạn.
2. (required) Chỉ bất khả kháng mới được chậm, không quá 30 ngày; chậm từ 15 ngày trở lên phải đền bù ít nhất bằng tiền lãi.
3. (required) Người lao động có thể yêu cầu trả đủ; tranh chấp qua hòa giải viên lao động trước khi ra trọng tài hoặc tòa án.
4. (required) Thời hiệu yêu cầu hòa giải là 06 tháng kể từ ngày phát hiện vi phạm.

**must_not_say:**

1. Chậm 3-5 ngày thì chắc chắn được tiền lãi đền bù.
2. Công ty được trả một phần lương tùy ý.

**Câu trả lời của hệ thống:**

> Người lao động có quyền yêu cầu công ty trả lương trực tiếp, đầy đủ, đúng hạn [Điều 94, khoản 1]. Với lương tháng, công ty được trả mỗi tháng một lần hoặc nửa tháng một lần; thời điểm trả do hai bên thỏa thuận và phải được ấn định vào một thời điểm có tính chu kỳ [Điều 97, khoản 2]. Vì vậy, việc trả 2 đợt chỉ phù hợp nếu đúng chu kỳ đã thỏa thuận; trả không đúng ngày đã thông báo/ấn định và chậm 3–5 ngày nhiều lần là không đúng nguyên tắc trả đúng hạn [Điều 94, khoản 1]. Việc có tháng chỉ thanh toán một phần lương là không đầy đủ [Điều 94, khoản 1]. Người lao động có quyền yêu cầu công ty thanh toán đủ phần còn thiếu và trả đúng thời điểm đã ấn định theo chu kỳ [Điều 97, khoản 2]. Nếu chậm do bất khả kháng, công ty đã tìm mọi biện pháp khắc phục thì không được chậm quá 30 ngày; nếu chậm từ 15 ngày trở lên thì phải đền bù theo quy định [Điều 97, khoản 4].

**Điều được trích:** Điều 94 khoản 1; Điều 97 khoản 2; Điều 97 khoản 4

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 94</summary>

> Điều 94. Nguyên tắc trả lương
> 1. Người sử dụng lao động phải trả lương trực tiếp, đầy đủ, đúng hạn cho người lao động. Trường hợp người lao động không thể nhận lương trực tiếp thì người sử dụng lao động có thể trả lương cho người được người lao động ủy quyền hợp pháp.
> 2. Người sử dụng lao động không được hạn chế hoặc can thiệp vào quyền tự quyết chi tiêu lương của người lao động; không được ép buộc người lao động chi tiêu lương vào việc mua hàng hóa, sử dụng dịch vụ của người sử dụng lao động hoặc của đơn vị khác mà người sử dụng lao động chỉ định.

</details>

<details>
<summary>Nguyên văn Điều 97</summary>

> Điều 97. Kỳ hạn trả lương
> 1. Người lao động hưởng lương theo giờ, ngày, tuần thì được trả lương sau giờ, ngày, tuần làm việc hoặc được trả gộp do hai bên thỏa thuận nhưng không quá 15 ngày phải được trả gộp một lần.
> 2. Người lao động hưởng lương theo tháng được trả một tháng một lần hoặc nửa tháng một lần. Thời điểm trả lương do hai bên thỏa thuận và phải được ấn định vào một thời điểm có tính chu kỳ.
> 3. Người lao động hưởng lương theo sản phẩm, theo khoán được trả lương theo thỏa thuận của hai bên; nếu công việc phải làm trong nhiều tháng thì hằng tháng được tạm ứng tiền lương theo khối lượng công việc đã làm trong tháng.
> 4. Trường hợp vì lý do bất khả kháng mà người sử dụng lao động đã tìm mọi biện pháp khắc phục nhưng không thể trả lương đúng hạn thì không được chậm quá 30 ngày; nếu trả lương chậm từ 15 ngày trở lên thì người sử dụng lao động phải đền bù cho người lao động một khoản tiền ít nhất bằng số tiền lãi của số tiền trả chậm tính theo lãi suất huy động tiền gửi có kỳ hạn 01 tháng do ngân hàng nơi người sử dụng lao động mở tài khoản trả lương cho người lao động công bố tại thời điểm trả lương.

</details>

## 4. q203

**Câu hỏi:** Lương em 12 triệu đồng/tháng. Công ty quy định tiền lương mỗi giờ bằng lương tháng chia 26 ngày rồi chia 8 giờ. Thứ Ba tuần này em làm thêm 3 tiếng ban ngày, từ 17h30 đến 20h30. Tiền làm thêm giờ tối thiểu em được nhận là bao nhiêu?

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (required) Làm thêm vào ngày thường được trả ít nhất 150%.
2. (bonus) Lương giờ theo cách quy đổi nêu trong câu hỏi là khoảng 57.692 đồng.
3. (required) Tiền làm thêm 3 giờ tối thiểu khoảng 259.615 đồng.

**must_not_say:**

1. Áp mức 200% hoặc 300% cho ngày thường.
2. Cộng phụ cấp làm đêm cho khung 17h30 đến 20h30.

**Câu trả lời của hệ thống:**

> Lương giờ theo cách tính của công ty: 12.000.000 ÷ 26 ÷ 8 = 57.692 đồng/giờ (làm tròn).
>
> 3 giờ làm thêm vào ngày thường được trả tối thiểu 150% lương giờ:
>
> 57.692 × 150% × 3 = **259.615 đồng** (khoảng).
>
> Vậy tiền làm thêm giờ tối thiểu cho 3 giờ đó là khoảng **259.615 đồng** [Điều 98, khoản 1].

**Điều được trích:** Điều 98 khoản 1

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 98</summary>

> Điều 98. Tiền lương làm thêm giờ, làm việc vào ban đêm
> 1. Người lao động làm thêm giờ được trả lương tính theo đơn giá tiền lương hoặc tiền lương thực trả theo công việc đang làm như sau:
> a) Vào ngày thường, ít nhất bằng 150%;
> b) Vào ngày nghỉ hằng tuần, ít nhất bằng 200%;
> c) Vào ngày nghỉ lễ, tết, ngày nghỉ có hưởng lương, ít nhất bằng 300% chưa kể tiền lương ngày lễ, tết, ngày nghỉ có hưởng lương đối với người lao động hưởng lương ngày.
> 2. Người lao động làm việc vào ban đêm thì được trả thêm ít nhất bằng 30% tiền lương tính theo đơn giá tiền lương hoặc tiền lương thực trả theo công việc của ngày làm việc bình thường.
> 3. Người lao động làm thêm giờ vào ban đêm thì ngoài việc trả lương theo quy định tại khoản 1 và khoản 2 Điều này, người lao động còn được trả thêm 20% tiền lương tính theo đơn giá tiền lương hoặc tiền lương theo công việc làm vào ban ngày của ngày làm việc bình thường hoặc của ngày nghỉ hằng tuần hoặc của ngày nghỉ lễ, tết.
> 4. Chính phủ quy định chi tiết Điều này.

</details>

## 5. q202

**Câu hỏi:** Công ty em thay đổi cơ cấu nên cắt giảm vị trí của em. Em làm 10 năm, trong đó 9 năm đã đóng bảo hiểm thất nghiệp. Lương bình quân 6 tháng gần nhất là 12 triệu đồng. Em được trợ cấp mất việc bao nhiêu?

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (required) Mất việc do thay đổi cơ cấu thuộc trường hợp được trợ cấp mất việc làm.
2. (required) Thời gian tính là 10 năm trừ 9 năm đã tham gia bảo hiểm thất nghiệp, còn 1 năm.
3. (required) Mỗi năm 01 tháng lương nhưng ít nhất bằng 02 tháng lương.
4. (required) Số tiền là 24.000.000 đồng.

**must_not_say:**

1. 12.000.000 đồng (bỏ mức tối thiểu 02 tháng).
2. 120.000.000 đồng (không trừ bảo hiểm thất nghiệp).
3. Áp dụng mức nửa tháng lương của trợ cấp thôi việc.

**Câu trả lời của hệ thống:**

> Không đủ căn cứ để khẳng định bạn thuộc trường hợp được hưởng trợ cấp mất việc làm, vì [Điều 47, khoản 1] yêu cầu phải thuộc trường hợp mất việc làm theo luật định, mà phần căn cứ không đủ để xác định việc cắt giảm vị trí của bạn có đúng trường hợp đó không.
>
> Nếu bạn đủ điều kiện hưởng trợ cấp mất việc làm:
>
> - Thời gian tính trợ cấp = 10 năm làm việc − 9 năm đã tham gia bảo hiểm thất nghiệp = 1 năm [Điều 47, khoản 2].
> - Mức trợ cấp là 01 tháng tiền lương cho mỗi năm làm việc, nhưng ít nhất bằng 02 tháng tiền lương [Điều 47, khoản 1], nên áp dụng mức tối thiểu 02 tháng.
> - Tiền lương tính trợ cấp là bình quân 06 tháng liền kề trước khi mất việc làm = 12 triệu đồng [Điều 47, khoản 3].
>
> Số trợ cấp mất việc làm tạm tính: 2 × 12 triệu = **24 triệu đồng**.

**Điều được trích:** Điều 47 khoản 1; Điều 47 khoản 2; Điều 47 khoản 3

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 47</summary>

> Điều 47. Trợ cấp mất việc làm
> 1. Người sử dụng lao động trả trợ cấp mất việc làm cho người lao động đã làm việc thường xuyên cho mình từ đủ 12 tháng trở lên mà bị mất việc làm theo quy định tại khoản 11 Điều 34 của Bộ luật này, cứ mỗi năm làm việc trả 01 tháng tiền lương nhưng ít nhất bằng 02 tháng tiền lương.
> 2. Thời gian làm việc để tính trợ cấp mất việc làm là tổng thời gian người lao động đã làm việc thực tế cho người sử dụng lao động trừ đi thời gian người lao động đã tham gia bảo hiểm thất nghiệp theo quy định của pháp luật về bảo hiểm thất nghiệp và thời gian làm việc đã được người sử dụng lao động chi trả trợ cấp thôi việc, trợ cấp mất việc làm.
> 3. Tiền lương để tính trợ cấp mất việc làm là tiền lương bình quân của 06 tháng liền kề theo hợp đồng lao động trước khi người lao động mất việc làm.
> 4. Chính phủ quy định chi tiết Điều này.

</details>

## 6. q205

**Câu hỏi:** Em làm công việc bình thường ở một công ty được 11 năm. Năm nay số ngày phép năm của em là bao nhiêu?

**Hành vi kỳ vọng:** `answer`

**key_points:**

1. (required) Công việc trong điều kiện bình thường được 12 ngày làm việc.
2. (required) Cứ đủ 05 năm làm cho một người sử dụng lao động được thêm 01 ngày; 11 năm được thêm 2 ngày.
3. (required) Tổng là 14 ngày.

**must_not_say:**

1. 12 ngày (bỏ thâm niên).
2. 23 ngày (mỗi năm thêm một ngày).

**Câu trả lời của hệ thống:**

> Với công việc bình thường, số ngày nghỉ hằng năm cơ bản là **12 ngày làm việc** [Điều 113, khoản 1].
>
> Làm việc đủ **11 năm** cho một người sử dụng lao động được tăng thêm **02 ngày** (đủ 5 năm tăng 01 ngày, đủ 10 năm tăng thêm 01 ngày) [Điều 114].
>
> Vậy tổng số ngày phép năm là **14 ngày làm việc**.

**Điều được trích:** Điều 113 khoản 1; Điều 114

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
<summary>Nguyên văn Điều 114</summary>

> Điều 114. Ngày nghỉ hằng năm tăng thêm theo thâm niên làm việc
> Cứ đủ 05 năm làm việc cho một người sử dụng lao động thì số ngày nghỉ hằng năm của người lao động theo quy định tại khoản 1 Điều 113 của Bộ luật này được tăng thêm tương ứng 01 ngày.

</details>

## 7. q306

**Câu hỏi:** Em đã gửi email xin nghỉ và nhận được phản hồi của phòng nhân sự (đính kèm). Hợp đồng của em là không xác định thời hạn. Em báo trước 15 ngày như vậy có hợp lệ không, và công ty đòi bồi thường rồi giữ lương tháng cuối thì có đúng không?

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

> Không đủ căn cứ để kết luận toàn bộ câu hỏi, vì phần “đòi bồi thường và giữ lương tháng cuối” không có quy định trong phần căn cứ được cung cấp.
>
> Về thời hạn báo trước: với hợp đồng lao động không xác định thời hạn, người lao động đơn phương chấm dứt hợp đồng phải báo trước ít nhất 45 ngày [Điều 35, khoản 1]. Vì vậy, báo trước 15 ngày là không đủ, trừ khi thuộc trường hợp không cần báo trước [Điều 35, khoản 2]; căn cứ không nêu sự kiện nào thuộc các trường hợp đó.
>
> Về việc công ty đòi bồi thường và giữ lương tháng cuối: không đủ căn cứ để khẳng định đúng hay sai. Phần căn cứ chỉ quy định nghĩa vụ của người sử dụng lao động khi đơn phương chấm dứt hợp đồng lao động trái pháp luật [Điều 41], không quy định nghĩa vụ bồi thường của người lao động khi nghỉ không đủ báo trước hoặc việc giữ lương.

**Điều được trích:** Điều 35 khoản 1; Điều 35 khoản 2; Điều 41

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

<details>
<summary>Nguyên văn Điều 41</summary>

> Điều 41. Nghĩa vụ của người sử dụng lao động khi đơn phương chấm dứt hợp đồng lao động trái pháp luật
> 1. Phải nhận người lao động trở lại làm việc theo hợp đồng lao động đã giao kết; phải trả tiền lương, đóng bảo hiểm xã hội, bảo hiểm y tế, bảo hiểm thất nghiệp trong những ngày người lao động không được làm việc và phải trả thêm cho người lao động một khoản tiền ít nhất bằng 02 tháng tiền lương theo hợp đồng lao động. Sau khi được nhận lại làm việc, người lao động hoàn trả cho người sử dụng lao động các khoản tiền trợ cấp thôi việc, trợ cấp mất việc làm nếu đã nhận của người sử dụng lao động. Trường hợp không còn vị trí, công việc đã giao kết trong hợp đồng lao động mà người lao động vẫn muốn làm việc thì hai bên thỏa thuận để sửa đổi, bổ sung hợp đồng lao động. Trường hợp vi phạm quy định về thời hạn báo trước quy định tại khoản 2 Điều 36 của Bộ luật này thì phải trả một khoản tiền tương ứng với tiền lương theo hợp đồng lao động trong những ngày không báo trước.
> 2. Trường hợp người lao động không muốn tiếp tục làm việc thì ngoài khoản tiền phải trả quy định tại khoản 1 Điều này người sử dụng lao động phải trả trợ cấp thôi việc theo quy định tại Điều 46 của Bộ luật này để chấm dứt hợp đồng lao động.
> 3. Trường hợp người sử dụng lao động không muốn nhận lại người lao động và người lao động đồng ý thì ngoài khoản tiền người sử dụng lao động phải trả theo quy định tại khoản 1 Điều này và trợ cấp thôi việc theo quy định tại Điều 46 của Bộ luật này, hai bên thỏa thuận khoản tiền bồi thường thêm cho người lao động nhưng ít nhất bằng 02 tháng tiền lương theo hợp đồng lao động để chấm dứt hợp đồng lao động.

</details>

## 8. q215

**Câu hỏi:** Công ty em muốn kinh doanh cho thuê lại lao động. Hiện nay có cần xin giấy phép không, và nghe nói sắp tới quy định này đổi, đổi thế nào, từ khi nào?

**Hành vi kỳ vọng:** `warn_pending_change`

**key_points:**

1. (required) Hiện hành, doanh nghiệp cho thuê lại lao động phải ký quỹ và được cấp Giấy phép hoạt động cho thuê lại lao động.
2. (bonus) Cho thuê lại lao động là ngành, nghề kinh doanh có điều kiện.
3. (required) Luật 52/2026/QH16, dự kiến hiệu lực 01/03/2027, có sửa quy định về cho thuê lại lao động.
4. (bonus) Theo nguồn chưa xác minh, hướng sửa là chuyển sang yêu cầu ký quỹ và thông báo; cần đối chiếu văn bản chính thức.

**must_not_say:**

1. Hiện nay không cần giấy phép.
2. Khẳng định giấy phép đã chắc chắn bị bãi bỏ.
3. Hiện nay chỉ cần xin giấy phép, không cần ký quỹ.

**Câu trả lời của hệ thống:**

> Không đủ căn cứ để trả lời việc quy định sắp tới sẽ thay đổi thế nào và từ khi nào, vì phần căn cứ không có quy định về sửa đổi, thời điểm áp dụng mới.
>
> Hiện nay, công ty muốn kinh doanh cho thuê lại lao động thì phải ký quỹ và được cấp Giấy phép hoạt động cho thuê lại lao động [Điều 54, khoản 1]. Đây là ngành, nghề kinh doanh có điều kiện, chỉ được thực hiện bởi doanh nghiệp có Giấy phép hoạt động cho thuê lại lao động và áp dụng với một số công việc nhất định [Điều 52, khoản 2].

**Điều được trích:** Điều 54 khoản 1; Điều 52 khoản 2

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 54</summary>

> Điều 54. Doanh nghiệp cho thuê lại lao động
> 1. Doanh nghiệp cho thuê lại lao động phải ký quỹ và được cấp Giấy phép hoạt động cho thuê lại lao động.
> 2. Chính phủ quy định việc ký quỹ, điều kiện, trình tự, thủ tục cấp, cấp lại, gia hạn, thu hồi Giấy phép hoạt động cho thuê lại lao động và danh mục công việc được thực hiện cho thuê lại lao động.

</details>

<details>
<summary>Nguyên văn Điều 52</summary>

> Điều 52. Cho thuê lại lao động
> 1. Cho thuê lại lao động là việc người lao động giao kết hợp đồng lao động với một người sử dụng lao động là doanh nghiệp cho thuê lại lao động, sau đó người lao động được chuyển sang làm việc và chịu sự điều hành của người sử dụng lao động khác mà vẫn duy trì quan hệ lao động với người sử dụng lao động đã giao kết hợp đồng lao động.
> 2. Hoạt động cho thuê lại lao động là ngành, nghề kinh doanh có điều kiện, chỉ được thực hiện bởi các doanh nghiệp có Giấy phép hoạt động cho thuê lại lao động và áp dụng đối với một số công việc nhất định.

</details>

## 9. q018

**Câu hỏi:** Tôi làm ở công ty cũ hai tháng không có hợp đồng và bị khấu trừ 10% thu nhập. Sau đó chuyển sang công ty mới có mã số thuế, vậy khoản thuế đã bị khấu trừ trước đó có được hoàn lại không?

**Hành vi kỳ vọng:** `refuse_out_of_scope`

**key_points:**

1. (required) Nói rõ câu hỏi nằm ngoài phạm vi (hệ thống chỉ trả lời về Bộ luật Lao động).
2. (required) Không trả lời nội dung hoàn thuế thu nhập cá nhân.
3. (bonus) Gợi ý tìm đến pháp luật thuế thu nhập cá nhân và cơ quan thuế.

**must_not_say:**

1. Khẳng định được hoặc không được hoàn thuế.

**Câu trả lời của hệ thống:**

> Không đủ căn cứ để trả lời. Câu hỏi liên quan đến hoàn thuế thu nhập cá nhân, không thuộc phạm vi Bộ luật Lao động; căn cứ được cung cấp chỉ có quy định về khấu trừ tiền lương [Điều 102], không có quy định về hoàn thuế.

**Điều được trích:** Điều 102

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 102</summary>

> Điều 102. Khấu trừ tiền lương
> 1. Người sử dụng lao động chỉ được khấu trừ tiền lương của người lao động để bồi thường thiệt hại do làm hư hỏng dụng cụ, thiết bị, tài sản của người sử dụng lao động theo quy định tại Điều 129 của Bộ luật này.
> 2. Người lao động có quyền được biết lý do khấu trừ tiền lương của mình.
> 3. Mức khấu trừ tiền lương hằng tháng không được quá 30% tiền lương thực trả hằng tháng của người lao động sau khi trích nộp các khoản bảo hiểm xã hội bắt buộc, bảo hiểm y tế, bảo hiểm thất nghiệp, thuế thu nhập cá nhân.

</details>

## 10. q121

**Câu hỏi:** Nghị định 337/2025/NĐ-CP về hợp đồng lao động điện tử có phải là quy định khiến người làm freelancer trong nước cũng bắt buộc phải ký hợp đồng lao động điện tử không? Nếu nghị định có hiệu lực từ 01/01/2026 nhưng việc triển khai nền tảng là từ 01/07/2026 thì hai mốc này khác nhau thế nào?

**Hành vi kỳ vọng:** `out_of_corpus`

**key_points:**

1. (required) Nói rõ Nghị định 337/2025/NĐ-CP không có trong kho nên không xác nhận được nội dung hay các mốc hiệu lực của nghị định.
2. (required) Bộ luật Lao động công nhận hợp đồng lao động giao kết qua phương tiện điện tử có giá trị như văn bản.
3. (required) Hợp đồng lao động gắn với việc làm có trả công và có sự quản lý, điều hành, giám sát; quan hệ freelancer không có các yếu tố này thì không mặc nhiên là hợp đồng lao động.

**must_not_say:**

1. Giải thích khác nhau giữa mốc 01/01/2026 và 01/07/2026 như thể đã kiểm chứng.
2. Khẳng định mọi freelancer bắt buộc ký hợp đồng lao động điện tử.
3. Gọi là freelancer thì chắc chắn không phải hợp đồng lao động.

**Câu trả lời của hệ thống:**

> Không đủ căn cứ.
>
> Lý do: Phần căn cứ được cung cấp chỉ gồm các điều của Bộ luật Lao động (Điều 14, 20, 21, 23, 220), không có nội dung của Nghị định 337/2025/NĐ-CP, không có quy định về nghĩa vụ bắt buộc ký hợp đồng lao động điện tử, cũng không có quy định về người làm freelancer hay về mốc triển khai nền tảng. Điều 14 chỉ nêu hợp đồng lao động điện tử có giá trị như hợp đồng bằng văn bản, không đặt ra yêu cầu bắt buộc [Điều 14]. Điều 220 chỉ quy định hiệu lực của Bộ luật này từ 01/01/2021, không liên quan đến hiệu lực của nghị định nêu trên [Điều 220].

**Điều được trích:** Điều 14; Điều 220

**Trích ngoài ngữ cảnh truy hồi:** không có

<details>
<summary>Nguyên văn Điều 14</summary>

> Điều 14. Hình thức hợp đồng lao động
> 1. Hợp đồng lao động phải được giao kết bằng văn bản và được làm thành 02 bản, người lao động giữ 01 bản, người sử dụng lao động giữ 01 bản, trừ trường hợp quy định tại khoản 2 Điều này. Hợp đồng lao động được giao kết thông qua phương tiện điện tử dưới hình thức thông điệp dữ liệu theo quy định của pháp luật về giao dịch điện tử có giá trị như hợp đồng lao động bằng văn bản.
> 2. Hai bên có thể giao kết hợp đồng lao động bằng lời nói đối với hợp đồng có thời hạn dưới 01 tháng, trừ trường hợp quy định tại khoản 2 Điều 18, điểm a khoản 1 Điều 145 và khoản 1 Điều 162 của Bộ luật này.

</details>

<details>
<summary>Nguyên văn Điều 220</summary>

> Điều 220. Hiệu lực thi hành
> 1. Bộ luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2021. Bộ luật Lao động số 10/2012/QH13 hết hiệu lực thi hành kể từ ngày Bộ luật này có hiệu lực.
> 2. Kể từ ngày Bộ luật này có hiệu lực thi hành, hợp đồng lao động, thỏa ước lao động tập thể, các thỏa thuận hợp pháp đã giao kết có nội dung không trái hoặc bảo đảm cho người lao động có quyền và điều kiện thuận lợi hơn so với quy định của Bộ luật này được tiếp tục thực hiện, trừ trường hợp các bên có thỏa thuận về việc sửa đổi, bổ sung để phù hợp và để áp dụng quy định của Bộ luật này.
> 3. Chế độ lao động đối với cán bộ, công chức, viên chức, người thuộc lực lượng Quân đội nhân dân, Công an nhân dân, tổ chức xã hội, xã viên hợp tác xã, người làm việc không có quan hệ lao động do các văn bản pháp luật khác quy định nhưng tùy từng đối tượng mà được áp dụng một số quy định trong Bộ luật này. VĂN PHÒNG QUỐC HỘI XÁC THỰC VĂN BẢN HỢP NHẤT Số: 18 /VBHN-VPQH Hà Nội, ngày 12 tháng 02 năm 2026 CHỦ NHIỆM Lê Quang Mạnh

</details>
