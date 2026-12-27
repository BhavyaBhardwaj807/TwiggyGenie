import { mcp } from "@/lib/server";
import { McpToken } from "@/components/mcp-token";
export default function Connect() {
  return (
    <main className="page">
      <div className="content">
        <small className="kicker">Developer guide</small>
        <h1>Connect AI</h1>
        <p>
          Connect an external assistant to your Twiggy Genie account using MCP.
        </p>
        <pre>{mcp}</pre>
        <h2>1. Generate a token</h2>
        <p>
          Your token grants access to your MCP tools for 15 minutes. Copy it
          into a trusted client and keep it private.
        </p>
        <McpToken />
        <h2>2. Connect</h2>
        <p>
          Start MCP Inspector, select Streamable HTTP, enter the endpoint above
          and set Authorization to Bearer followed by a space and your token.
          Use Inspector’s proxy connection and list tools. Call view_cart
          with no arguments to verify access. For Cursor, launch with the environment
          variable set and use this example in .cursor/mcp.json. Cursor
          compatibility has not been verified.
        </p>
        <pre>
          {JSON.stringify(
            {
              mcpServers: {
                twiggy: {
                  url: mcp,
                  headers: { Authorization: "Bearer ${env:TWIGGY_TOKEN}" },
                },
              },
            },
            null,
            2,
          )}
        </pre>
        <h2>3. Review before ordering</h2>
        <p>
          Only use clients you trust. Require explicit approval before
          placement. Above ₹2,000, obtain a second independent approval before
          exchanging the preview handle. Never treat a preview alone as consent.
        </p>
        <h3>Available tools</h3>
        <div className="toolList">
          {"search_restaurants get_menu add_to_cart view_cart update_cart_item remove_from_cart replace_cart_item clear_cart preview_order approve_order place_order track_order cancel_order"
            .split(" ")
            .map((k) => (
              <code key={k}>{k}</code>
            ))}
        </div>
      </div>
    </main>
  );
}
