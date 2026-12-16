import { createPitch } from "@kit/api";
import { useState } from "react";

export function usePitch(base: string) {
  const [idea, setIdea] = useState("");
  const [result, setResult] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit() {
    if (!idea.trim() || busy) return;
    setBusy(true);
    setResult("");
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 30000);
    try {
      const data = await createPitch(base, idea, controller.signal);
      setResult(data.pitch);
    } catch {
      setResult(
        "Could not create a pitch. Check the server logs and API address " +
          base,
      );
    } finally {
      clearTimeout(timer);
      setBusy(false);
    }
  }
  return { idea, setIdea, result, busy, submit };
}
