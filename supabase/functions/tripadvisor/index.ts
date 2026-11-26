// Proxy TripAdvisor Content API — garde la clé côté serveur et règle le CORS.
// Déploiement :
//   supabase secrets set TRIPADVISOR_KEY=ta_cle
//   supabase functions deploy tripadvisor --no-verify-jwt
// Puis dans l'appli → Réglages → URL du proxy : https://<projet>.supabase.co/functions/v1/tripadvisor

const KEY = Deno.env.get("TRIPADVISOR_KEY") ?? "";
const ALLOWED_ORIGINS = (Deno.env.get("ALLOWED_ORIGINS") ?? "*").split(",").map((s) => s.trim());

function cors(origin: string | null) {
  const allow = ALLOWED_ORIGINS.includes("*") ? "*" : (origin && ALLOWED_ORIGINS.includes(origin) ? origin : ALLOWED_ORIGINS[0]);
  return {
    "Access-Control-Allow-Origin": allow,
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    "Access-Control-Allow-Headers": "authorization, apikey, accept, content-type, x-client-info",
    "Vary": "Origin",
  };
}

Deno.serve(async (req) => {
  const h = cors(req.headers.get("origin"));
  if (req.method === "OPTIONS") return new Response("ok", { headers: h });

  const url = new URL(req.url);
  const path = url.searchParams.get("path") ?? "";
  // Seuls les endpoints de lecture /location/... sont autorisés
  if (!/^\/location\/(search|nearby_search|\d+\/(details|photos|reviews))$/.test(path)) {
    return new Response(JSON.stringify({ error: "path non autorisé" }), { status: 400, headers: { ...h, "content-type": "application/json" } });
  }

  const target = new URL("https://api.content.tripadvisor.com/api/v1" + path);
  url.searchParams.forEach((v, k) => { if (k !== "path" && k !== "key") target.searchParams.set(k, v); });
  target.searchParams.set("key", KEY);

  const r = await fetch(target, { headers: { accept: "application/json", referer: Deno.env.get("TRIPADVISOR_REFERER") ?? "" } });
  return new Response(await r.text(), {
    status: r.status,
    headers: { ...h, "content-type": "application/json", "cache-control": "public, max-age=3600" },
  });
});
