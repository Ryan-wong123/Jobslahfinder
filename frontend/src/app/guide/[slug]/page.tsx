import { GuideTopicPanel } from "@/components/GuideTopicPanel";

export default async function GuideTopicPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return (
    <section className="mx-auto min-h-screen max-w-3xl px-6 py-8">
      <GuideTopicPanel slug={slug} />
    </section>
  );
}
