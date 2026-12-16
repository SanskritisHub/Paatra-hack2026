export type Pitch = { pitch: string };

export async function createPitch(
  base: string,
  idea: string,
  signal: AbortSignal,
): Promise<Pitch> {
  const response = await fetch(base.replace(/\/$/, "") + "/api/pitch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ idea }),
    signal,
  });
  if (!response.ok)
    throw new Error("Pitch request failed (" + response.status + ")");
  const data: unknown = await response.json();
  if (
    !data ||
    typeof data !== "object" ||
    !("pitch" in data) ||
    typeof data.pitch !== "string"
  ) {
    throw new Error("Invalid pitch response");
  }
  return { pitch: data.pitch };
}
