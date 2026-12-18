import type { ReactNode } from "react";

/** Where the data notice links to by default: served by this app, so it needs no other site. */
export const DATA_POLICY_PATH = "/data-policy";

interface SectionProps {
  title: string;
  children: ReactNode;
}

function Section({ title, children }: SectionProps) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

const PROVIDER_LINK = "underline underline-offset-4";

/** The data policy, in plain Vietnamese. Keep it in step with docs/DATA-POLICY.md. */
export function DataPolicyPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-2xl flex-col gap-6 px-5 py-10 leading-relaxed">
      <header className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold">Chính sách dữ liệu</h1>
        <p className="text-muted-foreground">
          Đây là bản demo kỹ thuật, không phải tư vấn pháp lý. Đừng tải hợp đồng hoặc giấy tờ
          thật, và đừng nhập thông tin cá nhân thật.
        </p>
      </header>

      <Section title="Dữ liệu được gửi ra ngoài">
        <p>
          Câu hỏi và nội dung file của bạn được gửi tới các nhà cung cấp dưới đây để tạo câu trả
          lời. Thông tin về họ lấy từ chính sách của họ, đọc ngày 11/12/2026.
        </p>
        <ul className="list-disc space-y-2 pl-5">
          <li>
            <strong>DeepSeek</strong> (đọc ảnh, lập kế hoạch, viết câu trả lời, đặt tên hội
            thoại): dữ liệu được lưu và xử lý tại Trung Quốc, và được giữ chừng nào còn tài khoản,
            không có thời hạn cố định. Chính sách của họ có nêu mục đích huấn luyện model và không
            nói rõ dữ liệu gửi qua API có được dùng hay không, nên hãy coi như có thể.{" "}
            <a
              className={PROVIDER_LINK}
              href="https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html"
              target="_blank"
              rel="noreferrer"
            >
              Chính sách riêng tư
            </a>
            ,{" "}
            <a
              className={PROVIDER_LINK}
              href="https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html"
              target="_blank"
              rel="noreferrer"
            >
              điều khoản Open Platform
            </a>
            .
          </li>
          <li>
            <strong>Cloudflare Workers AI</strong> (embedding câu tìm kiếm): không dùng nội dung
            để huấn luyện, không giữ đầu vào và đầu ra sau khi xử lý; có thể giữ siêu dữ liệu.{" "}
            <a
              className={PROVIDER_LINK}
              href="https://developers.cloudflare.com/workers-ai/platform/data-usage/"
              target="_blank"
              rel="noreferrer"
            >
              Data usage
            </a>
            .
          </li>
        </ul>
      </Section>

      <Section title="Che thông tin cá nhân chỉ được một phần">
        <p>
          Email, số điện thoại và số giấy tờ có nhãn được che trước khi gửi. Tên người, địa chỉ và
          số không có nhãn vẫn lọt qua. Ảnh và PDF scan được gửi nguyên cho DeepSeek để đọc chữ,
          trước khi có chữ để che.
        </p>
      </Section>

      <Section title="Lưu trên máy chủ">
        <p>
          Hội thoại được giữ 7 ngày (khách) hoặc 30 ngày (đã đăng nhập) kể từ lần dùng cuối, và
          bạn xóa được. Nội dung file đính kèm bị xóa sau 24 giờ; nếu máy chủ lưu file ở
          Cloudflare R2, bucket còn một quy tắc xóa nốt sau tối đa 2 ngày.
        </p>
        <p>
          Tên, loại và dung lượng file được giữ cùng tin nhắn cho tới khi hội thoại bị xóa hoặc
          hết hạn (30 ngày kể từ lần dùng cuối với người đã đăng nhập). Tên file chỉ chủ hội
          thoại thấy, không ghi vào log và không gửi cho model. Đừng đặt tên người hoặc thông
          tin cá nhân vào tên file.
        </p>
        <p>
          Máy chủ sao lưu cơ sở dữ liệu hằng ngày; bản sao lưu giữ hội thoại tối đa 3 ngày sau
          khi bạn xóa hoặc hội thoại hết hạn. Riêng bản chụp tạo trước mỗi lần nâng cấp hệ thống
          được giữ riêng và chưa có thời hạn xóa.
        </p>
        <p>
          Bản ghi đồng ý với thông báo này (mã khách hoặc tài khoản, phiên bản thông báo, thời
          điểm) chưa có thời hạn xóa.
        </p>
      </Section>

      <p>
        <a className={PROVIDER_LINK} href="/">
          Quay lại trò chuyện
        </a>
      </p>
    </main>
  );
}
