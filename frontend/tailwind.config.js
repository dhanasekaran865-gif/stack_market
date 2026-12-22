/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        obsidian: "#04070F",
        navy: {
          950: "#060B18",
          900: "#0B1224",
          800: "#111B33",
          700: "#1A2744",
        },
        electric: "#3B82F6",
        cyanx: "#06B6D4",
        violetx: "#8B5CF6",
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        mono: ["var(--font-jetbrains-mono)", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};
