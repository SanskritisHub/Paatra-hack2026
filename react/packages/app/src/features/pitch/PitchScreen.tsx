import type { ComponentType } from "react";
import { Heading, Label, Panel, Text, View } from "@kit/ui";
import { usePitch } from "./usePitch";

export type Controls = {
  Field: ComponentType<{
    value: string;
    onChange: (s: string) => void;
    disabled: boolean;
  }>;
  Action: ComponentType<{
    label: string;
    disabled: boolean;
    onPress: () => void;
  }>;
};

export function PitchScreen({
  apiUrl,
  controls: { Field, Action },
}: {
  apiUrl: string;
  controls: Controls;
}) {
  const { idea, setIdea, busy, result, submit } = usePitch(apiUrl);
  return (
    <View
      width="100%"
      maxWidth={640}
      alignSelf="center"
      padding="$md"
      gap="$lg"
    >
      <View flexDirection="row" alignItems="center" gap="$sm">
        <View
          width={16}
          height={16}
          borderRadius={8}
          backgroundColor="#438130"
        />
        <Label>HACKATHON / TEAM WORKSPACE</Label>
      </View>
      <View gap="$sm">
        <Heading>Pitch Lab</Heading>
        <Text fontSize={17} color="#485f57">
          Turn a project idea into a short demo pitch.
        </Text>
      </View>
      <Panel>
        <Text fontSize={19} fontWeight="700" color="$ink">
          What will your team build?
        </Text>
        <Field value={idea} onChange={setIdea} disabled={busy} />
        <View
          flexDirection="row"
          alignItems="center"
          justifyContent="space-between"
          flexWrap="wrap"
          gap="$sm"
        >
          <Text color="#485f57">{idea.length} / 300</Text>
          <Action
            label={busy ? "Creating…" : "Create pitch →"}
            disabled={busy || !idea.trim()}
            onPress={submit}
          />
        </View>
      </Panel>
      {result ? (
        <View
          backgroundColor="$accent"
          padding="$lg"
          borderRadius="$lg"
          gap="$sm"
        >
          <Label>RESULT</Label>
          <Text color="$ink" fontSize={18} lineHeight={26}>
            {result}
          </Text>
        </View>
      ) : null}
    </View>
  );
}
