import { createRoot } from "react-dom/client";
import { App, type Controls } from "@kit/app";
import "./styles.css";

const controls: Controls = {
  Field: ({ value, onChange, disabled }) => (
    <textarea
      aria-label="Project idea"
      rows={4}
      maxLength={300}
      placeholder="A mentor matching tool for new hires"
      disabled={disabled}
      value={value}
      onChange={(event) => onChange(event.target.value)}
    />
  ),
  Action: ({ label, onPress, disabled }) => (
    <button disabled={disabled} onClick={onPress}>
      {label}
    </button>
  ),
};
createRoot(document.getElementById("root")!).render(
  <App
    controls={controls}
    apiUrl={import.meta.env.VITE_API_URL || "http://localhost:8000"}
  />,
);
