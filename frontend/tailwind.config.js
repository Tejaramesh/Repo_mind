/** @type {import('tailwindcss').Config} */
// Colors read CSS variables (see src/index.css), so every theme shares one set of class names.
const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: token("canvas"),
        surface: token("surface"),
        subtle: token("subtle"),
        muted: token("muted"),
        line: { DEFAULT: token("line"), strong: token("line-strong") },
        ink: { DEFAULT: token("ink"), 2: token("ink-2"), 3: token("ink-3"), 4: token("ink-4") },
        "on-accent": token("on-accent"),
        accent: {
          DEFAULT: token("accent"),
          hover: token("accent-hover"),
          text: token("accent-text"),
          soft: token("accent-soft"),
        },
        success: { DEFAULT: token("success"), soft: token("success-soft"), line: token("success-line") },
        warning: { DEFAULT: token("warning"), soft: token("warning-soft"), line: token("warning-line") },
        danger: { DEFAULT: token("danger"), soft: token("danger-soft"), line: token("danger-line") },
      },
    },
  },
  plugins: [],
};
