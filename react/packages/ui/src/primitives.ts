import { styled, View, Text } from "@tamagui/core";

export const Panel = styled(View, {
  backgroundColor: "$white",
  borderRadius: "$lg",
  padding: "$lg",
  gap: "$md",
});
export const Heading = styled(Text, {
  color: "$ink",
  fontSize: 48,
  fontWeight: "800",
  letterSpacing: -2,
});
export const Label = styled(Text, {
  color: "$ink",
  fontSize: 13,
  fontWeight: "700",
  letterSpacing: 1,
});
