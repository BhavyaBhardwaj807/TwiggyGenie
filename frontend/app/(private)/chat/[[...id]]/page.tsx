import Chat from "@/components/chat";
import { notFound } from "next/navigation";
export default async function Page({
  params,
}: {
  params: Promise<{ id?: string[] }>;
}) {
  const { id } = await params;
  if (id && (id.length !== 1 || !/^[a-f0-9]{32}$/.test(id[0]))) notFound();
  return <Chat key={id?.[0] ?? "new"} id={id?.[0]} />;
}
