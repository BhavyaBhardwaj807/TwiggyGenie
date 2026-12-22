"use client";
import Link from "next/link";
import Image from "next/image";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { useState, useSyncExternalStore } from "react";
import { api, diets, explain } from "@/lib/api";
import { Button } from "./ui/button";
import { Brand } from "./brand";
import { ArrowRight } from "lucide-react";
const credentials = z.object({
  email: z.email(),
  password: z.string().min(10).max(128),
  name: z.string().trim().max(80),
  city: z.string(),
  budget: z.number().positive().int().max(100000000),
  diet: z.string(),
});
export default function Auth({ signup = false }: { signup?: boolean }) {
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof credentials>>({
    resolver: zodResolver(credentials),
    defaultValues: { name: "", diet: "veg", budget: 500, city: "Bengaluru" },
  });
  const [error, set] = useState("");
  const expired = useSyncExternalStore(
    () => () => {},
    () => location.search.includes("expired"),
    () => false,
  );
  return (
    <main className="auth">
      <div>
        <Brand />
        <form
          onSubmit={handleSubmit(async (v) => {
            if (signup && !v.name) return set("Enter your name.");
            try {
              await api(
                signup ? "auth/register" : "auth/login",
                "",
                "POST",
                signup
                  ? { ...v, allergens: [] }
                  : { email: v.email, password: v.password },
              );
              new BroadcastChannel("twiggy-account").postMessage("reset");
              location.replace(signup ? "/onboarding" : "/chat");
            } catch (e) {
              set(explain(e));
            }
          })}
        >
          <small className="kicker">
            {signup ? "Step 1 of 2" : "Twiggy Genie"}
          </small>
          <h1>{signup ? "Meet your Genie." : "Welcome back."}</h1>
          <p>
            {signup
              ? "Set your basics, then add allergies and delivery details."
              : expired
                ? "Your session ended. Log in again to continue."
                : "Log in to pick up where you left off."}
          </p>
          {signup && (
            <label>
              Name
              <input autoComplete="name" required {...register("name")} />
            </label>
          )}
          <label>
            Email
            <input
              type="email"
              autoComplete="email"
              required
              {...register("email")}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              placeholder="At least 10 characters"
              autoComplete={signup ? "new-password" : "current-password"}
              minLength={10}
              required
              {...register("password")}
            />
          </label>
          {signup && (
            <>
              <label>
                City
                <select {...register("city")}>
                  {[
                    "Bengaluru",
                    "Mumbai",
                    "Delhi",
                    "Hyderabad",
                    "Chennai",
                    "Pune",
                  ].map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </label>
              <div className="formrow">
                <label>
                  Diet
                  <select {...register("diet")}>
                    {Object.entries(diets)
                      .filter(([k]) => k !== "egg")
                      .map(([k, v]) => (
                        <option value={k} key={k}>
                          {v}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Budget (₹)
                  <input
                    type="number"
                    min={1}
                    required
                    {...register("budget", { valueAsNumber: true })}
                  />
                </label>
              </div>
            </>
          )}
          {(error || Object.keys(errors).length > 0) && (
            <p role="alert">{error || "Check your details and try again."}</p>
          )}
          <Button disabled={isSubmitting}>
            {isSubmitting
              ? "Please wait…"
              : signup
                ? "Create account"
                : "Log in"}
            <ArrowRight />
          </Button>
          <p>
            {signup ? "Already registered?" : "New to Twiggy?"}{" "}
            <Link href={signup ? "/login" : "/register"}>
              {signup ? "Log in" : "Create an account"}
            </Link>
          </p>
        </form>
      </div>
      <aside>
        <Image
          src="/feast.png"
          alt="Illustrative biryani bowl"
          fill
          sizes="50vw"
        />
      </aside>
    </main>
  );
}
