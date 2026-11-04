export async function api(path, options = {}) {
  const r = await fetch(path, options);
  const d = await r.json();
  if (!r.ok) throw Error(d.error || "Request failed");
  return d;
}
