"use client";

import { useContext, useState } from "react";
import { Account, api, explain } from "@/lib/api";
import { Button } from "./ui/button";

type Credential = { token: string; expires_at: number };

export function McpToken() {
  const account = useContext(Account);
  const [credential, setCredential] = useState<Credential | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function generate() {
    setBusy(true);
    setError("");
    setCredential(null);
    try {
      setCredential(await api<Credential>("me/mcp-token", account, "POST"));
    } catch (e) {
      setError(explain(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <Button onClick={generate} disabled={busy}>
        {busy ? "Generating…" : "Generate MCP token"}
      </Button>
      {error && <p role="alert">{error}</p>}
      {credential && (
        <p>
          <label>
            MCP token
            <textarea readOnly rows={4} value={credential.token} onFocus={(e) => e.target.select()} />
          </label>
          Expires at {new Date(credential.expires_at * 1000).toLocaleTimeString()}.
        </p>
      )}
    </div>
  );
}
