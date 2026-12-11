import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // Read VITE_* values from the repository root .env, where the project keeps its settings.
  envDir: "..",
  server: { port: 5173, strictPort: true },
  test: {
    environment: "jsdom",
  },
});
