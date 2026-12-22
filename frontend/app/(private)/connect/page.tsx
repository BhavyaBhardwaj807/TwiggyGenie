import { mcp } from "@/lib/server";
export default function Connect() {
  return (
    <main className="page">
      <div className="content">
        <small className="kicker">Developer guide</small>
        <h1>Connect your AI assistant</h1>
        <p>
          Use Streamable HTTP with a bearer token on every request. The browser
          session cannot be exported. There’s no dedicated personal MCP
          credential issuer.
        </p>
        <pre>{mcp}</pre>
        <h2>1. Authenticate</h2>
        <p>
          From a trusted local client, POST your registered email and password
          as JSON to the commerce server’s /api/auth/login route. Keep the
          returned token in TWIGGY_TOKEN, outside project files. Log in again
          when it expires.
        </p>
        <h2>2. Connect</h2>
        <p>
          Start MCP Inspector, select Streamable HTTP, enter the endpoint above
          and set Authorization to Bearer followed by a space and your token.
          Initialize and list tools. For Cursor, launch with the environment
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
