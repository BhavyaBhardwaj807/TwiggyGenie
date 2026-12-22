import { now } from "@/lib/server";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { session, claims } from "@/lib/server";
import Shell from "@/components/shell";
export default async function Private({
  children,
}: {
  children: React.ReactNode;
}) {
  const jwt = (await cookies()).get(session)?.value;
  const user = claims(jwt ?? "");
  if (!user || user.exp * 1000 <= now()) redirect("/login");
  return (
    <Shell key={user.sub} user={user.sub}>
      {children}
    </Shell>
  );
}
