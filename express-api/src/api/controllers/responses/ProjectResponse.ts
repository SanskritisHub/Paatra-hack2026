import type { Project } from "../../models/Project";
export function present({ id, title, description }: Project) {
  return { id, title, description };
}
