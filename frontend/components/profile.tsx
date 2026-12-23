"use client";
import { useContext, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  Account,
  api,
  diets,
  useCatalogue,
  useMe,
  useRefresh,
  explain,
  label,
} from "@/lib/api";
import type { Profile, Catalogue } from "@/lib/types";
import { Button } from "./ui/button";
const schema = z.object({
  name: z.string().trim().min(1).max(80),
  budget: z.number().int().positive().max(100000000),
  diet: z.string(),
  allergens: z.array(z.string()),
  city: z.string(),
  line: z.string().trim().min(1).max(400),
  lat: z.number().min(-90).max(90),
  lng: z.number().min(-180).max(180),
});
export default function Settings({ setup = false }: { setup?: boolean }) {
  const me = useMe(),
    cat = useCatalogue();
  return (
    <main className="page">
      <div className="content">
        <small className="kicker">{setup ? "Step 2 of 2" : "Account"}</small>
        <h1>{setup ? "Make it yours." : "Settings"}</h1>
        {cat.error ? (
          <p role="alert">{explain(cat.error)}</p>
        ) : me.data && cat.data ? (
          <Form p={me.data} cat={cat.data} setup={setup} />
        ) : (
          <p>Loading…</p>
        )}
      </div>
    </main>
  );
}
function Form({
  p,
  cat,
  setup,
}: {
  p: Profile;
  cat: Catalogue;
  setup: boolean;
}) {
  const owner = useContext(Account),
    router = useRouter(),
    refresh = useRefresh(),
    [message, set] = useState("");
  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: p.name ?? "",
      budget: p.budget,
      diet: p.diet,
      allergens: p.allergens,
      ...p.address,
      line: setup && p.address.line === "City centre" ? "" : p.address.line,
    },
  });
  return (
    <form
      className="settings"
      onSubmit={handleSubmit(async (data) => {
        const { name, diet, budget, allergens, ...addr } = data;
        set("");
        try {
          await api("me", owner, "PUT", { name, diet, budget, allergens });
          await api("me/address", owner, "PUT", addr);
          set("Changes saved.");
          if (setup) router.replace("/chat");
        } catch (e) {
          set(explain(e));
        } finally {
          await refresh("me", "cart", "me/preferences");
        }
      })}
    >
      <p>{p.email}</p>
      <div className="formrow">
        <label>
          Name
          <input required {...register("name")} />
        </label>
        <label>
          Default budget (₹)
          <input
            required
            type="number"
            min="1"
            {...register("budget", { valueAsNumber: true })}
          />
        </label>
      </div>
      <fieldset>
        <legend>Dietary preference</legend>
        <div className="choices">
          {Object.entries(diets)
            .filter(([k]) => k !== "egg")
            .map(([k, v]) => (
              <label key={k}>
                <input {...register("diet")} type="radio" value={k} />
                {v}
              </label>
            ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>Medical allergies</legend>
        <p>
          These exclude dishes with matching listed allergens. Cross-contact
          details aren’t available. Save ordinary dislikes in{" "}
          <Link href="/memory">Memory</Link>.
        </p>
        <div className="choices">
          {[
            "peanut",
            "tree_nut",
            "dairy",
            "egg",
            "soy",
            "gluten",
            "shellfish",
          ].map((k) => (
            <label key={k}>
              <input {...register("allergens")} type="checkbox" value={k} />
              {label(k)}
            </label>
          ))}
        </div>
      </fieldset>
      <h2>Delivery details</h2>
      <label>
        City
        <select
          {...register("city", {
            onChange: (e) => {
              const [lat, lng] = cat.cities[e.target.value];
              setValue("lat", lat);
              setValue("lng", lng);
            },
          })}
        >
          {Object.keys(cat.cities).map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>
      <label>
        Delivery address
        <input
          required
          placeholder="Apartment, street and neighbourhood"
          {...register("line")}
        />
      </label>
      <details>
        <summary>Delivery coordinates</summary>
        <p>
          Estimates use the city centre unless you supply precise coordinates.
        </p>
        <div className="formrow">
          {(["lat", "lng"] as const).map((k) => (
            <label key={k}>
              {k === "lat" ? "Latitude" : "Longitude"}
              <input
                type="number"
                step="any"
                {...register(k, { valueAsNumber: true })}
              />
            </label>
          ))}
        </div>
      </details>
      {Object.keys(errors).length > 0 && (
        <p role="alert">Check your name, budget and address details.</p>
      )}
      {message && <p role="status">{message}</p>}
      <Button disabled={isSubmitting}>
        {setup ? "Start chatting" : "Save changes"}
      </Button>
    </form>
  );
}
