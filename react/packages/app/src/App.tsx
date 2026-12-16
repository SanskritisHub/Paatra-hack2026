import { TamaguiProvider, config } from "@kit/ui";
import { PitchScreen, type Controls } from "./features/pitch/PitchScreen";

export function App(props: { apiUrl: string; controls: Controls }) {
  return (
    <TamaguiProvider config={config} defaultTheme="light">
      <PitchScreen {...props} />
    </TamaguiProvider>
  );
}
