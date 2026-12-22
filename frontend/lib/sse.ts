import { z } from "zod";
const event = z.object({
  conversation_id: z.string(),
  correlation_id: z.string(),
  timestamp: z.number(),
  type: z.string(),
  data: z.record(z.string(), z.unknown()),
});
export type ChatEvent = z.infer<typeof event>;
export async function readEvents(
  stream: ReadableStream<Uint8Array>,
  key: string,
  mid: string,
  accept: (e: ChatEvent) => void,
) {
  const reader = stream.getReader(),
    decoder = new TextDecoder("utf-8", { fatal: true }),
    seen = new Set<string>();
  let buffer = "",
    correlation = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop()!;
      if (buffer.length > 500000) throw Error("BAD_STREAM");
      for (const block of parts) {
        const lines = block.split(/\r?\n/),
          id = lines
            .find((l) => l.startsWith("id:"))
            ?.slice(3)
            .trim();
        if (id && seen.has(id)) continue;
        const data = lines
          .filter((l) => l.startsWith("data:"))
          .map((l) => l.slice(5).trimStart())
          .join("\n");
        if (!data) continue;
        let e: ChatEvent;
        try {
          e = event.parse(JSON.parse(data));
        } catch {
          throw Error("BAD_STREAM");
        }
        if (
          e.conversation_id !== key ||
          (correlation && e.correlation_id !== correlation) ||
          (!correlation &&
            (e.type !== "message_start" || e.data.message_id !== mid))
        )
          throw Error("BAD_STREAM");
        correlation = e.correlation_id;
        if (id) seen.add(id);
        accept(e);
        if (e.type === "done") return;
      }
      if (done) throw Error("INTERRUPTED");
    }
  } finally {
    reader.releaseLock();
  }
}
