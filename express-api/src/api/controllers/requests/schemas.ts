import { z } from "zod";
export const credentials = z.strictObject({
  username: z.string().regex(/^[a-z0-9_-]{3,48}$/),
  password: z.string().min(12).max(128),
});
export const project = z.strictObject({
  title: z.string().trim().min(1).max(100),
  description: z.string().max(2000).default(""),
});
export const pitch = z.strictObject({
  idea: z.string().max(300).trim().min(1),
});
export type Credentials = z.infer<typeof credentials>;
export type ProjectInput = z.infer<typeof project>;
