// Review policy served by the backend (/api/v1/capabilities); defaults match the backend defaults.
export let priorityCode = '91';
export let timeZone = 'UTC';

export async function loadPolicy(): Promise<void> {
  try {
    const response = await fetch('/api/v1/capabilities', {credentials: 'same-origin'});
    if (!response.ok) return;
    const data = await response.json();
    if (typeof data.priority_code === 'string' && data.priority_code) priorityCode = data.priority_code;
    if (typeof data.timezone === 'string' && data.timezone) timeZone = data.timezone;
  } catch {
    // Keep the default; the API reports its own errors elsewhere.
  }
}
