# Pitch Lab • Vite + Expo + Tamagui

An npm workspace starter inspired by the [Vite Expo Tamagui monorepo](https://github.com/verylovestars/vite-expo-tamagui-monorepo-starter).
One TypeScript screen powers the website and native apps. Platform adapters supply
accessible HTML controls and native TextInput and Pressable controls.

## Start a team

1. Install Node 24 LTS with npm. Extract the entire repository. Run all commands
   from the root, keeping the packages and platforms folders together.
2. Start one hackathon backend on port 8000. Python, Express and Next.js all
   support the public pitch demo. Visit http://localhost:8000/api/health.
3. Run `npm ci` once, then `npm run web`. Open http://localhost:5173.
4. In another terminal run `npm run mobile`. Press a for Android Studio or
   i for the iOS simulator on macOS. Use a compatible Expo Go (SDK 58)
   or Expo development build. On a phone, follow the network steps below.
5. Enter a project idea and select Create pitch. Both clients POST
   `{"idea":"Match mentors with new hires"}` to /api/pitch and display the
   returned pitch property. This public demo uses a template. Paid AI jobs and
   protected project endpoints require separate login flows in your application.

## API settings

| Platform | Default | Override file |
| --- | --- | --- |
| Vite | http://localhost:8000 | platforms/web/vite/.env |
| iOS simulator | http://localhost:8000 | platforms/mobile/expo/.env |
| Android emulator | http://10.0.2.2:8000 | platforms/mobile/expo/.env |

Copy the corresponding .env.example to .env and restart the development server.
VITE_API_URL and EXPO_PUBLIC_API_URL are public base URLs without /api.
Never include secrets. For a physical device use an HTTPS development API or
the laptop's LAN IP on trusted Wi-Fi. The API must listen on a reachable interface.
The backend Compose examples bind only to localhost by default. Check the health
endpoint in the phone browser before scanning the Expo QR code. Corporate networks
may isolate devices. Use an emulator if needed. For browser CORS allow the exact
web origin on the API. Use HTTPS for deployment.

## Where to make changes

- packages/ui/src/tamagui.config.ts defines theme colors, spacing and radii.
  primitives.ts defines shared styled components using @tamagui/core.
- packages/app/src/App.tsx owns TamaguiProvider. Add shared screens beside
  features/pitch. Keep screen state and submission handling in feature hooks.
- packages/api/src/index.ts owns HTTP and response validation. Tests use mocked
  requests so CI needs no backend.
- platforms/web/vite/src/main.tsx mounts React DOM and implements browser controls.
- platforms/mobile/expo/src/index.tsx registers Expo and implements native controls.

Install new dependencies with npm install PACKAGE -w @kit/ui (or @kit/app,
@kit/api, @kit/web, @kit/mobile). Keep React on the same version across workspaces.
Change the Expo name and slug per team before publishing.

## Verification and release

Run npm run check for strict TypeScript checks, npm test for API client tests,
and npm run build for platforms/web/vite/dist. Set public URLs before building.
npm run android and npm run ios each export a Metro bundle into the mobile dist
folder. Copy each export before running the next if retaining both. These are
JavaScript assets. Signed store binaries need platform identifiers, signing
credentials and a native build process such as EAS Build.
