from journey import contexts


def memory(t):
    h = t.h
    path = "/api/me/preferences"
    cmd = t.x["command"]
    if cmd != "rank":
        t.send(cmd)
        t.new()
        data = h.get(path).raise_for_status().json()
        t.check(
            "natural memory",
            [v["value"] for v in data] == ([t.x["want"]] if t.x["want"] else []),
        )
        return
    prompt = "Show vegetarian food near me"
    before = t.send(prompt, "discover", {})["recommendations"]["items"]
    target = before[-1]["dish"]["id"]
    pref = h.post(path, json=dict(kind="dish", value=target)).raise_for_status().json()
    t.new()
    after = t.send(prompt, "discover", {})["recommendations"]["items"]
    t.r["rank"] = [len(before), 1 + [i["dish"]["id"] for i in after].index(target)]
    t.check("promotion", len(before) > 1 and after[0]["dish"]["id"] == target)
    t.check("context", target in contexts[t.last])
    path += "/" + pref["id"]
    updated = (
        h.put(path, json=dict(kind="dish", value="D0001")).raise_for_status().json()
    )
    t.check("edit", updated["value"] == "D0001")
    path = "/api/me/preferences/" + updated["id"]
    t.check(
        "delete",
        h.delete(path).is_success and h.get("/api/me/preferences").json() == [],
    )
