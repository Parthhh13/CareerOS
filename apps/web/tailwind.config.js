/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#06080f",
          900: "#0a0e1a",
          850: "#0f1424",
          800: "#141b30",
          700: "#1d2742",
          600: "#2a3658",
        },
        neon: {
          cyan: "#22d3ee",
          violet: "#8b5cf6",
          green: "#34d399",
          amber: "#fbbf24",
          red: "#f87171",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "monospace"],
      },
    },
  },
  plugins: [],
};
