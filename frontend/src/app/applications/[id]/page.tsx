import { ApplicationDetailPanel } from "@/components/ApplicationDetailPanel";

export default async function ApplicationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const applicationId = Number(id);
  if (!Number.isSafeInteger(applicationId) || applicationId < 1) {
    return <p className="p-8 text-sm">Not found</p>;
  }
  return (
    <section className="mx-auto min-h-screen max-w-6xl px-6 py-8">
      <ApplicationDetailPanel applicationId={applicationId} />
    </section>
  );
}
