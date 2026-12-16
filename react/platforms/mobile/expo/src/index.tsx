import { registerRootComponent } from "expo";
import { Platform, Pressable, ScrollView, Text, TextInput } from "react-native";
import { App, type Controls } from "@kit/app";

const controls: Controls = {
  Field: ({ value, onChange, disabled }) => (
    <TextInput
      accessibilityLabel="Project idea"
      multiline
      maxLength={300}
      editable={!disabled}
      onChangeText={onChange}
      value={value}
      placeholder="A mentor matching tool for new hires"
      placeholderTextColor="#53665c"
      style={{
        color: "#142c29",
        borderColor: "#bcc9bc",
        borderWidth: 1,
        borderRadius: 12,
        padding: 14,
        minHeight: 120,
        textAlignVertical: "top",
        fontSize: 16,
      }}
    />
  ),
  Action: ({ label, onPress, disabled }) => (
    <Pressable
      accessibilityRole="button"
      disabled={disabled}
      onPress={onPress}
      style={{
        backgroundColor: "#142c29",
        padding: 16,
        borderRadius: 28,
        opacity: disabled ? 0.55 : 1,
      }}
    >
      <Text style={{ color: "white", fontWeight: "bold" }}>{label}</Text>
    </Pressable>
  ),
};
const host = Platform.OS === "android" ? "10.0.2.2" : "localhost";
function Mobile() {
  return (
    <ScrollView
      keyboardShouldPersistTaps="handled"
      style={{ backgroundColor: "#f4f3ee" }}
      contentContainerStyle={{ paddingVertical: 70 }}
    >
      <App
        controls={controls}
        apiUrl={process.env.EXPO_PUBLIC_API_URL || "http://" + host + ":8000"}
      />
    </ScrollView>
  );
}
registerRootComponent(Mobile);
