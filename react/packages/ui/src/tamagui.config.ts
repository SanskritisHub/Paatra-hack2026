import { createTamagui, createTokens } from "@tamagui/core";

const sizes = { sm: 8, md: 16, lg: 24, xl: 40 };
const color = {
  ink: "#142c29",
  paper: "#f4f3ee",
  accent: "#b9ef6b",
  white: "#ffffff",
};
export const config = createTamagui({
  tokens: createTokens({
    color,
    size: sizes,
    space: sizes,
    radius: sizes,
    zIndex: { base: 0, modal: 10 },
  }),
  themes: {
    light: { background: color.paper, color: color.ink, accent: color.accent },
  },
});

type KitConfig = typeof config;
declare module "@tamagui/core" {
  interface TamaguiCustomConfig extends KitConfig {}
}
