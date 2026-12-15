/** Requests for read-only scientific data served by this Studio origin. */
export async function getJSON(path, {signal} = {}) {
  const response = await fetch(path, {credentials:'same-origin', cache:'no-store', signal});
  if (response.ok) return response.json();
  const problem = await response.json().catch(() => null);
  throw new Error(typeof problem?.detail === 'string' ? problem.detail : 'HTTP ' + response.status);
}

export function formatNumber(value, digits = 0, missing = '—') {
  if (!Number.isFinite(value)) return missing;
  return value.toLocaleString('fr-FR', {minimumFractionDigits: digits, maximumFractionDigits: digits});
}
