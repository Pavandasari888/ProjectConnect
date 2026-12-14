/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          50: "#f0f4f9",
          100: "#dce5f1",
          200: "#b9cbe4",
          300: "#8aa8d2",
          400: "#5880bd",
          500: "#3762a4",
          600: "#264b87",
          700: "#1e3b6d",
          800: "#162d54",
          900: "#0f203d",
          950: "#091428",
        },
      },
    },
  },
  plugins: [],
};
